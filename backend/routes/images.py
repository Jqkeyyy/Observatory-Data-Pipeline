"""The picture archive: browsing images, editing their details, tags, and observing nights.

    Anyone:      GET   /api/images                  newest first, 50 at a time, with search filters (see list_images)
                 GET   /api/images/<id>
                 GET   /api/images/<id>/thumbnail   960x540 preview for grid cards
                 GET   /api/images/<id>/original    full-size picture, pulled out of the night's zip
                 GET   /api/tags
                 GET   /api/sessions                each observing night and how many images it has
    Admins:      PATCH /api/images/<id>             edit image details, including titles and tags
                 DELETE /api/images/<id>            removes it from the archive
"""

import io
import mimetypes
import zipfile
from datetime import date
from pathlib import Path

from flask import Blueprint, abort, jsonify, request, send_file, send_from_directory
from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.orm import joinedload

from auth import admin_required, contributor_required, is_admin
from db.models import Image, ObservingSession, PENDING_REVIEW_TAG, Target
from db.session import SessionLocal
from storage import THUMBNAILS_DIR, lock_session_archive, session_zip

images_bp = Blueprint("images", __name__)

PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
MAX_BULK_IMAGE_COUNT = 200
EDITABLE_FIELDS = {"title", "target", "exposure_s", "sharpness", "tags"}


def image_json(img):
    preview_path = THUMBNAILS_DIR / Path(img.preview_path).name if img.preview_path else None
    has_preview = preview_path is not None and preview_path.is_file()
    return {
        "id": img.id,
        # use "url" as <img src>; falls back to the full picture if the preview is missing
        "url": f"/api/images/{img.id}/thumbnail" if has_preview else f"/api/images/{img.id}/original",
        "original_url": f"/api/images/{img.id}/original",
        "target": img.target.name if img.target else None,
        "night_of": img.session.night_of.isoformat(),
        "captured_at": img.captured_at.isoformat(),
        "width": img.width,
        "height": img.height,
        "exposure_s": img.exposure_s,
        "sharpness": img.sharpness,
        "title": img.title,
        "tags": img.tags,
    }


def visible_image(db, image_id):
    img = db.get(Image, image_id) or abort(404)
    if PENDING_REVIEW_TAG in (img.tags or []) and not is_admin():
        abort(404)
    return img


def whole_number_arg(name, default, low, high):
    """?name= as a whole number between low and high, or a 400 explaining what's wrong."""
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        abort(400, f"{name} must be a whole number")
    if not low <= value <= high:
        abort(400, f"{name} must be between {low} and {high}")
    return value


def date_arg(name):
    """?name= as a date like 2026-10-12, None if it's missing, or a 400 if it's not a date."""
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        abort(400, f"{name} must look like 2026-10-12")


def bulk_image_ids(data):
    image_ids = data.get("image_ids")
    if (
        not isinstance(image_ids, list)
        or not image_ids
        or len(image_ids) > MAX_BULK_IMAGE_COUNT
        or any(isinstance(image_id, bool) or not isinstance(image_id, int) or image_id < 1 for image_id in image_ids)
    ):
        abort(400, f"image_ids must contain between 1 and {MAX_BULK_IMAGE_COUNT} positive image IDs")
    if len(set(image_ids)) != len(image_ids):
        abort(400, "image_ids must not contain duplicates")
    return image_ids


@images_bp.get("/api/images")
@images_bp.get("/api/images/thumbnails")
def list_images():
    """Images newest first, one page at a time, so it works no matter how many pictures a night has.
    Filters (all optional, and they combine):
              ?target=Moon
              ?night=2026-10-12                            one observing night
              ?night_from=2026-10-01&night_to=2026-10-31   a range of nights (either end can be left out)
              ?tag=clouds&tag=moon                         images that have every tag listed
              ?q=jupiter                                   keyword: matches the title, target, a tag, or the night's date
    Paging:   ?limit=50 (up to 200)  ?offset=50 skips the first 50.
              "Load more" asks for offset = how many images you already have.
    The X-Total-Count header says how many images match the filters in all,
    so there are more to load while you have fewer than that."""
    filters = []
    if not is_admin():
        filters.append(~Image.tags.contains([PENDING_REVIEW_TAG]))
    if target := request.args.get("target"):
        filters.append(Image.target.has(Target.name.ilike(target)))
    if night := date_arg("night"):
        filters.append(Image.session.has(ObservingSession.night_of == night))
    night_from, night_to = date_arg("night_from"), date_arg("night_to")
    if night_from and night_to and night_from > night_to:
        abort(400, "night_from must be on or before night_to")
    if night_from:
        filters.append(Image.session.has(ObservingSession.night_of >= night_from))
    if night_to:
        filters.append(Image.session.has(ObservingSession.night_of <= night_to))
    if tags := sorted({t.strip().lower() for t in request.args.getlist("tag") if t.strip()}):
        filters.append(Image.tags.contains(tags))
    if q := (request.args.get("q") or "").strip():
        # autoescape: a % or _ in the keyword is matched as itself, not as a wildcard
        filters.append(or_(
            Image.title.icontains(q, autoescape=True),
            Image.target.has(Target.name.icontains(q, autoescape=True)),
            func.array_to_string(Image.tags, " ", type_=Text).icontains(q, autoescape=True),
            Image.session.has(cast(ObservingSession.night_of, Text).icontains(q, autoescape=True)),
        ))

    limit = whole_number_arg("limit", PAGE_SIZE, 1, MAX_PAGE_SIZE)
    offset = whole_number_arg("offset", 0, 0, 10**9)

    page = (
        select(Image)
        .where(*filters)
        .options(joinedload(Image.session), joinedload(Image.target))  # one query, not one per image
        .order_by(Image.captured_at.desc(), Image.id.desc())  # id breaks ties, so pages never overlap
        .limit(limit)
        .offset(offset)
    )
    with SessionLocal() as db:
        total = db.scalar(select(func.count(Image.id)).where(*filters))
        response = jsonify([image_json(img) for img in db.scalars(page)])
    response.headers["X-Total-Count"] = str(total)
    return response


@images_bp.get("/api/images/<int:image_id>")
def get_image(image_id):
    with SessionLocal() as db:
        img = visible_image(db, image_id)
        return jsonify(image_json(img))


@images_bp.get("/api/images/<int:image_id>/thumbnail")
def get_image_thumbnail(image_id):
    with SessionLocal() as db:
        img = visible_image(db, image_id)
        if not img.preview_path:
            abort(404)
        preview = THUMBNAILS_DIR / Path(img.preview_path).name
        if not preview.is_file():
            abort(404)
        return send_from_directory(THUMBNAILS_DIR, preview.name)


@images_bp.get("/api/images/<int:image_id>/original")
@images_bp.get("/api/images/<int:image_id>/file")  # older name, still used by the tests
def get_image_original(image_id):
    """The full-size picture, pulled out of its night's zip only when someone opens it."""
    with SessionLocal() as db:
        img = visible_image(db, image_id)
        lock_session_archive(db, img.session_id, shared=True)
        zip_path = session_zip(img.session_id)
        name = Path(img.file_path).name

        try:
            with zipfile.ZipFile(zip_path) as zf:
                data = zf.read(name)
        except (FileNotFoundError, KeyError):  # no zip for that night, or the picture isn't in it
            abort(404)

    return send_file(
        io.BytesIO(data),
        mimetype=mimetypes.guess_type(name)[0] or "application/octet-stream",
        download_name=name,
    )


@images_bp.route("/api/images/<int:image_id>", methods=["PATCH", "PUT"])
@contributor_required
def update_image(image_id):
    """Change an image's details. Send only what you want to change, e.g. {"tags": ["moon", "clouds"]}.
    Students may edit details and add tags; tag removal is admin-only.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        abort(400, "send a JSON object with the fields to change")
    if unknown := sorted(data.keys() - EDITABLE_FIELDS):
        return jsonify({"error": f"can't edit: {', '.join(unknown)}", "editable": sorted(EDITABLE_FIELDS)}), 400
    if "title" in data and data["title"] is not None and not isinstance(data["title"], str):
        abort(400, "title must be a string or null")
    for field in ("exposure_s", "sharpness"):
        value = data.get(field)
        if field in data and value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            abort(400, f"{field} must be a number or null")
    if "tags" in data:
        tags = data["tags"]
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            abort(400, 'tags must be a list like ["clouds", "blurry"]')
        tags = sorted({t.strip().lower() for t in tags if t.strip()})
        if not is_admin() and PENDING_REVIEW_TAG in tags:
            abort(400, f"{PENDING_REVIEW_TAG!r} is reserved for admin review")

    with SessionLocal() as db:
        img = visible_image(db, image_id)
        if "title" in data:
            title = data["title"]
            img.title = (title.strip() or None) if isinstance(title, str) else None
        if "target" in data:
            name = data["target"]
            if name is None:
                img.target = None
            elif not isinstance(name, str):
                abort(400, 'target must be a name like "Moon" or null')
            else:
                target = db.scalar(select(Target).where(func.lower(Target.name) == name.strip().lower()))
                if target is None:
                    abort(400, f"no target named {name!r}")
                img.target = target
        for field in ("exposure_s", "sharpness"):
            if field in data:
                setattr(img, field, data[field])
        if "tags" in data:
            if not is_admin() and (removed := sorted(set(img.tags or []) - set(tags))):
                return jsonify({"error": f"only admins can remove tags ({', '.join(removed)})"}), 403
            img.tags = tags
        db.commit()
        return jsonify(image_json(img))


@images_bp.patch("/api/images/bulk")
@contributor_required
def bulk_add_image_tags():
    """Add tags to several published images at once (students and admins)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {"image_ids", "add_tags"}:
        abort(400, 'send exactly {"image_ids": [...], "add_tags": [...]}')
    image_ids = bulk_image_ids(data)
    requested_tags = data["add_tags"]
    if not isinstance(requested_tags, list) or not all(isinstance(tag, str) for tag in requested_tags):
        abort(400, "add_tags must be a list of strings")
    add_tags = sorted({tag.strip().lower() for tag in requested_tags if tag.strip()})
    if not add_tags:
        abort(400, "add_tags must contain at least one non-empty tag")
    if not is_admin() and PENDING_REVIEW_TAG in add_tags:
        abort(400, f"{PENDING_REVIEW_TAG!r} is reserved for admin review")

    with SessionLocal() as db:
        images = list(db.scalars(select(Image).where(Image.id.in_(image_ids))))
        if len(images) != len(image_ids):
            abort(404, "one or more images were not found")
        if not is_admin() and any(PENDING_REVIEW_TAG in (img.tags or []) for img in images):
            abort(404)
        for img in images:
            existing_tags = {tag.strip().lower() for tag in (img.tags or []) if tag.strip()}
            img.tags = sorted(existing_tags | set(add_tags))
        db.commit()

    return jsonify({"updated_ids": image_ids, "added_tags": add_tags})


@images_bp.post("/api/images/bulk/approve")
@admin_required
def bulk_approve_images():
    """Publish a batch of images submitted for admin review."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {"image_ids"}:
        abort(400, 'send exactly {"image_ids": [...]}')
    image_ids = bulk_image_ids(data)

    with SessionLocal() as db:
        images = list(db.scalars(select(Image).where(Image.id.in_(image_ids))))
        if len(images) != len(image_ids):
            abort(404, "one or more images were not found")
        if any(PENDING_REVIEW_TAG not in (img.tags or []) for img in images):
            abort(400, "all selected images must be pending review")
        for img in images:
            img.tags = [tag for tag in (img.tags or []) if tag != PENDING_REVIEW_TAG]
        db.commit()

    return jsonify({"approved_ids": image_ids})


@images_bp.delete("/api/images/bulk")
@admin_required
def bulk_delete_images():
    """Take several images out of the archive at once (admins only)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {"image_ids"}:
        abort(400, 'send exactly {"image_ids": [...]}')
    image_ids = bulk_image_ids(data)

    with SessionLocal() as db:
        images = list(db.scalars(select(Image).where(Image.id.in_(image_ids))))
        if len(images) != len(image_ids):
            abort(404, "one or more images were not found")
        thumbnail_paths = {img.preview_path for img in images if img.preview_path}
        for img in images:
            db.delete(img)
        db.flush()
        unused_thumbnails = [
            thumb for thumb in thumbnail_paths
            if not db.scalar(select(Image.id).where(Image.preview_path == thumb).limit(1))
        ]
        db.commit()

    for thumb in unused_thumbnails:
        (THUMBNAILS_DIR / Path(thumb).name).unlink(missing_ok=True)
    return jsonify({"deleted_ids": image_ids})


@images_bp.delete("/api/images/<int:image_id>")
@admin_required
def delete_image(image_id):
    """Take an image out of the archive (admins only): deletes its database row and its thumbnail.
    The full-size picture stays inside its night's zip, but nothing can reach it once the row is gone."""
    with SessionLocal() as db:
        img = db.get(Image, image_id) or abort(404)
        thumb = img.preview_path
        db.delete(img)
        db.flush()
        # Only delete the thumbnail file if no other image uses it
        shared = thumb and db.scalar(select(Image.id).where(Image.preview_path == thumb).limit(1))
        db.commit()

    if thumb and not shared:
        (THUMBNAILS_DIR / Path(thumb).name).unlink(missing_ok=True)
    return "", 204


@images_bp.get("/api/tags")
def list_tags():
    """Every tag in use with how many images have it, most used first."""
    tag = func.unnest(Image.tags).label("tag")
    query = select(tag, func.count()).select_from(Image).group_by("tag").order_by(func.count().desc(), "tag")
    if not is_admin():
        query = query.where(~Image.tags.contains([PENDING_REVIEW_TAG]))
    with SessionLocal() as db:
        return jsonify([{"tag": t, "count": c} for t, c in db.execute(query)])


@images_bp.get("/api/sessions")
def list_observing_nights():
    """Each observing night with how many images it has, newest first."""
    query = (
        select(
            ObservingSession.night_of,
            func.count(Image.id).filter(~Image.tags.contains([PENDING_REVIEW_TAG])),
        )
        .outerjoin(ObservingSession.images)
        .group_by(ObservingSession.id)
        .order_by(ObservingSession.night_of.desc())
    )
    with SessionLocal() as db:
        return jsonify([{"night_of": n.isoformat(), "image_count": c} for n, c in db.execute(query)])
