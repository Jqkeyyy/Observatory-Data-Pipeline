"""The picture archive: browsing images, editing their details, tags, and observing nights.

    Anyone:      GET   /api/images                  newest first, 50 at a time (see list_images)
                 GET   /api/images/<id>
                 GET   /api/images/<id>/thumbnail   960x540 preview for grid cards
                 GET   /api/images/<id>/original    full-size picture, pulled out of the night's zip
                 GET   /api/tags
                 GET   /api/sessions                each observing night and how many images it has
    Signed in:   PATCH /api/images/<id>             students can add tags; admins can change anything
"""

import io
import mimetypes
import zipfile
from datetime import date
from pathlib import Path

from flask import Blueprint, abort, jsonify, request, send_file, send_from_directory
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from auth import admin_required, is_admin, login_required
from db.models import Image, ObservingSession, Target
from db.session import SessionLocal
from storage import DATA_DIR, THUMBNAILS_DIR, session_zip

images_bp = Blueprint("images", __name__)

PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
EDITABLE_FIELDS = {"target", "exposure_s", "sharpness", "tags"}
ADMIN_ONLY_FIELDS = {"target", "exposure_s", "sharpness"}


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
        "tags": img.tags,
    }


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


@images_bp.get("/api/images")
@images_bp.get("/api/images/thumbnails")
def list_images():
    """Images newest first, one page at a time, so it works no matter how many pictures a night has.
    Filters:  ?target=Moon  ?night=2026-10-12  ?tag=clouds
    Paging:   ?limit=50 (up to 200)  ?offset=50 skips the first 50.
              "Load more" asks for offset = how many images you already have.
    The X-Total-Count header says how many images match the filters in all,
    so there are more to load while you have fewer than that."""
    filters = []
    if target := request.args.get("target"):
        filters.append(Image.target.has(Target.name.ilike(target)))
    if night := request.args.get("night"):
        try:
            filters.append(Image.session.has(ObservingSession.night_of == date.fromisoformat(night)))
        except ValueError:
            abort(400, "night must look like 2026-10-12")
    if tag := request.args.get("tag"):
        filters.append(Image.tags.contains([tag.strip().lower()]))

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
        img = db.get(Image, image_id) or abort(404)
        return jsonify(image_json(img))


@images_bp.get("/api/images/<int:image_id>/thumbnail")
def get_image_thumbnail(image_id):
    with SessionLocal() as db:
        img = db.get(Image, image_id) or abort(404)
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
        img = db.get(Image, image_id) or abort(404)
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
@login_required
def update_image(image_id):
    """Change an image's details. Send only what you want to change, e.g. {"tags": ["moon", "clouds"]}
    tags: the full list the image should have.  Anyone signed in can add tags; only admins can remove them.
    target (an existing target name, or null), exposure_s / sharpness (a number or null): admins only.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        abort(400, "send a JSON object with the fields to change")
    if unknown := sorted(data.keys() - EDITABLE_FIELDS):
        return jsonify({"error": f"can't edit: {', '.join(unknown)}", "editable": sorted(EDITABLE_FIELDS)}), 400
    admin = is_admin()
    if not admin and (admin_fields := sorted(data.keys() & ADMIN_ONLY_FIELDS)):
        return jsonify({"error": f"only admins can change {', '.join(admin_fields)}"}), 403
    for field in ("exposure_s", "sharpness"):
        value = data.get(field)
        if field in data and value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            abort(400, f"{field} must be a number or null")
    if "tags" in data:
        tags = data["tags"]
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            abort(400, 'tags must be a list like ["clouds", "blurry"]')
        tags = sorted({t.strip().lower() for t in tags if t.strip()})

    with SessionLocal() as db:
        img = db.get(Image, image_id) or abort(404)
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
            if not admin and (removed := sorted(set(img.tags) - set(tags))):
                return jsonify({"error": f"only admins can remove tags ({', '.join(removed)})"}), 403
            img.tags = tags
        db.commit()
        return jsonify(image_json(img))

@images_bp.delete("/api/images/<int:image_id>")
@admin_required
def delete_image(image_id):
    """Delete an image record, its relative image file, thumbnail, and zip entry (admins only)."""
    with SessionLocal() as db:
        img = db.get(Image, image_id) or abort(404)
        rel_file_path = Path(img.file_path) if img.file_path else None
        preview_name = Path(img.preview_path).name if img.preview_path else None
        zip_path = session_zip(img.session_id)
        entry_name = rel_file_path.name if rel_file_path else None
        db.delete(img)
        db.commit()

    if rel_file_path and not rel_file_path.is_absolute():
        base_root = DATA_DIR.resolve()
        image_file = (base_root / rel_file_path).resolve()
        try:
            if base_root in image_file.parents and image_file.is_file():
                image_file.unlink()
        except OSError:
            pass

    if preview_name:
        thumb_dir = THUMBNAILS_DIR.resolve()
        preview_file = (THUMBNAILS_DIR / preview_name).resolve()
        try:
            if preview_file.parent == thumb_dir and preview_file.is_file():
                preview_file.unlink()
        except OSError:
            pass

    if entry_name and zip_path.is_file():
        temp_zip = zip_path.parent / f".{zip_path.name}.tmp"
        try:
            with zipfile.ZipFile(zip_path, "r") as zin, zipfile.ZipFile(
                temp_zip, "w", zipfile.ZIP_DEFLATED
            ) as zout:
                for item in zin.infolist():
                    if item.filename != entry_name:
                        zout.writestr(item, zin.read(item.filename))
            temp_zip.replace(zip_path)
        except Exception:
            temp_zip.unlink(missing_ok=True)
            raise

    return "", 204

@images_bp.get("/api/tags")
def list_tags():    # 3. Remove entry from the night's session zip
    """Every tag in use with how many images have it, most used first."""
    tag = func.unnest(Image.tags).label("tag")
    query = select(tag, func.count()).select_from(Image).group_by("tag").order_by(func.count().desc(), "tag")
    with SessionLocal() as db:
        return jsonify([{"tag": t, "count": c} for t, c in db.execute(query)])


@images_bp.get("/api/sessions")
def list_observing_nights():
    """Each observing night with how many images it has, newest first."""
    query = (
        select(ObservingSession.night_of, func.count(Image.id))
        .outerjoin(ObservingSession.images)
        .group_by(ObservingSession.id)
        .order_by(ObservingSession.night_of.desc())
    )
    with SessionLocal() as db:
        return jsonify([{"night_of": n.isoformat(), "image_count": c} for n, c in db.execute(query)])

