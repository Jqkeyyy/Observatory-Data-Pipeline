"""
Capture jobs (what the Pi should capture) and the routes the Observatory Pi calls:
polling for work, reporting status, and uploading the finished pictures.

    Signed in:   GET    /api/sessions/jobs?status=pending
    Admins:      POST   /api/sessions/jobs
                 DELETE /api/sessions/jobs/<id>
                 POST   /api/sessions/jobs/admin-upload
    Pi only:     GET    /api/sessions/jobs/next-pending   (needs the PI_API_KEY, see auth.pi_required)
                 POST   /api/sessions/jobs/<id>/ack
                 POST   /api/sessions/jobs/upload
"""

import io
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, abort, g, jsonify, request, send_file
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from sqlalchemy import func, or_, select, text
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from auth import admin_required, contributor_required, is_admin, pi_required
from db.models import Image, ObservingSession, PENDING_REVIEW_TAG, SessionJob
from db.session import SessionLocal
from rate_limit import limiter
from storage import DATA_DIR, THUMBNAILS_DIR, TZ, lock_session_archive, night_of, save_thumbnail, session_zip

sessions_bp = Blueprint("sessions", __name__, url_prefix="/api/sessions/jobs")

DEVICE_ID = "observatory_pi_1"  # only one Pi for now
MIN_INTERVAL_S = 30  # Dr. Nine: no more than ~2 pictures a minute (the database enforces this too)
DEFAULT_INTERVAL_S = 60  # used when the admin doesn't pick an interval
STATUSES = ("pending", "running", "completed", "error")
ACTIVE_STATUSES = ("pending", "running")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
JPEG_EXTENSIONS = (".jpg", ".jpeg")
MIN_PREVIEW_PIXELS = 960 * 540
MAX_UPLOAD_IMAGES = 100
MAX_UPLOAD_BYTES = 2_500_000_000
MAX_IMAGE_BYTES = 256 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
FRAME_NAME = re.compile(r"frame_(\d{9,})_")  # the Pi names pictures frame_<unix time>_<n>.jpg


def parse_time(value):
    """ISO 8601 -> datetime. Times without a timezone are observatory time."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=TZ)


def clock(dt):
    """'Thu Nov 12, 9:00 PM' in observatory time."""
    local = dt.astimezone(TZ)
    return f"{local:%a %b} {local.day}, {local:%I:%M %p}".replace(" 0", " ")


def job_window(job):
    """(start, end) of a job. A job with no scheduled time starts when the Pi picks it up."""
    start = job.scheduled_for or job.started_at or job.created_at
    return start, start + timedelta(seconds=job.duration_seconds)


@sessions_bp.post("")
@admin_required
def create_session_job():
    """Create a capture job (admins only), refusing ones that overlap another job.
    {"duration_seconds": 3600, "scheduled_for": "2026-11-24T21:00:00-06:00" (or leave it out to start now),
     "interval_seconds": 60 (optional, defaults to DEFAULT_INTERVAL_S)}"""
    data = request.get_json(silent=True) or request.form

    try:
        duration = int(data.get("duration_seconds", 0))
        interval = data.get("interval_seconds")
        interval = DEFAULT_INTERVAL_S if interval in (None, "") else int(interval)
    except (ValueError, TypeError):
        return jsonify({"error": "duration_seconds and interval_seconds must be integers"}), 400

    if duration <= 0:
        return jsonify({"error": "Duration must be greater than 0."}), 400
    if interval < MIN_INTERVAL_S:
        return jsonify({"error": f"Interval must be at least {MIN_INTERVAL_S} seconds (2 pictures a minute at most)."}), 400

    now = datetime.now(timezone.utc)
    scheduled_for = None
    scheduled_raw = data.get("scheduled_for") or data.get("scheduled_at")
    if scheduled_raw:
        try:
            scheduled_for = parse_time(scheduled_raw)
        except (ValueError, TypeError, AttributeError):
            return jsonify({"error": "Invalid datetime format for scheduled_for. Use ISO 8601."}), 400
        if scheduled_for < now - timedelta(minutes=1):
            return jsonify({"error": "Scheduled time is in the past."}), 400

    new_start = scheduled_for or now
    new_end = new_start + timedelta(seconds=duration)

    with SessionLocal() as db:
        # Only one request can check-and-insert at a time, so two people clicking at once
        # can't both pass the overlap check. Postgres releases the lock at commit/rollback.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('session_job'))"))

        active_jobs = db.scalars(
            select(SessionJob).where(
                SessionJob.device_id == DEVICE_ID,
                SessionJob.status.in_(ACTIVE_STATUSES),
            )
        ).all()
        for job in active_jobs:
            start, end = job_window(job)
            if new_start < end and new_end > start:  # (StartA < EndB) and (EndA > StartB)
                return jsonify({
                    "error": f"That overlaps job #{job.id} ({clock(start)} to {clock(end)}).",
                    "conflict": job.to_dict(),
                }), 409

        new_job = SessionJob(
            device_id=DEVICE_ID,
            duration_seconds=duration,
            interval_seconds=interval,
            scheduled_for=scheduled_for,
            status="pending",
        )
        db.add(new_job)
        db.commit()
        db.refresh(new_job)
        return jsonify(new_job.to_dict()), 201


@sessions_bp.get("")
@contributor_required
def get_session_jobs():
    """Every capture job, newest first. Optional: ?status=pending"""
    status_filter = (request.args.get("status") or "").lower()
    if status_filter and status_filter not in STATUSES:
        return jsonify({"error": f"status must be one of: {', '.join(STATUSES)}"}), 400

    with SessionLocal() as db:
        query = select(SessionJob).order_by(SessionJob.created_at.desc())

        if status_filter:
            query = query.where(SessionJob.status == status_filter)

        jobs = db.scalars(query).all()
        return jsonify([job.to_dict() for job in jobs]), 200


@sessions_bp.get("/upcoming")
def get_upcoming_sessions():
    """Public schedule preview with only the next five upcoming observation times."""
    now_utc = datetime.now(timezone.utc)
    with SessionLocal() as db:
        jobs = db.scalars(
            select(SessionJob)
            .where(
                SessionJob.device_id == DEVICE_ID,
                SessionJob.status == "pending",
                SessionJob.scheduled_for > now_utc,
            )
            .order_by(SessionJob.scheduled_for.asc())
            .limit(5)
        ).all()
        upcoming = [
            {
                "scheduled_for": job.scheduled_for.isoformat(),
                "duration_seconds": job.duration_seconds,
            }
            for job in jobs
        ]
    return jsonify(upcoming), 200


@sessions_bp.get("/archives")
@contributor_required
def get_session_archives():
    """List every stored observing-session archive, including archives without a capture job."""
    archive_dir = session_zip(0).parent
    archive_ids = set()
    for path in archive_dir.glob("session_*.zip"):
        match = re.fullmatch(r"session_(\d+)\.zip", path.name)
        if match and path.is_file() and not path.is_symlink():
            archive_ids.add(int(match.group(1)))

    if not archive_ids:
        return jsonify([]), 200

    with SessionLocal() as db:
        image_count = func.count(Image.id)
        if not is_admin():
            image_count = image_count.filter(~Image.tags.contains([PENDING_REVIEW_TAG]))
        session_rows = db.execute(
            select(
                ObservingSession.id,
                ObservingSession.night_of,
                ObservingSession.started_at,
                ObservingSession.ended_at,
                image_count,
            )
            .outerjoin(Image, Image.session_id == ObservingSession.id)
            .where(ObservingSession.id.in_(archive_ids))
            .group_by(ObservingSession.id)
        ).all()
        job_query = (
            select(Image.session_id, Image.meta["job_id"].as_integer())
            .where(
                Image.session_id.in_(archive_ids),
                Image.meta["job_id"].as_integer().is_not(None),
            )
            .distinct()
        )
        if not is_admin():
            job_query = job_query.where(~Image.tags.contains([PENDING_REVIEW_TAG]))
        job_rows = db.execute(job_query).all()

    sessions = {
        row.id: {
            "id": row.id,
            "night_of": row.night_of.isoformat(),
            "started_at": row.started_at.isoformat() if row.started_at else None,
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
            "image_count": row[4],
            "job_ids": [],
        }
        for row in session_rows
    }
    sessions = {
        session_id: session
        for session_id, session in sessions.items()
        if session["image_count"] > 0
    }
    for session_id, job_id in job_rows:
        if session_id in sessions:
            sessions[session_id]["job_ids"].append(job_id)

    archives = [sessions[session_id] for session_id in archive_ids if session_id in sessions]
    archives.sort(key=lambda archive: (archive["night_of"] or "", archive["id"]), reverse=True)
    return jsonify(archives), 200


def send_session_archive(session_id):
    archive = session_zip(session_id)
    admin = is_admin()
    snapshot = tempfile.TemporaryFile(dir=DATA_DIR)
    handed_off = False
    try:
        with SessionLocal() as db:
            lock_session_archive(db, session_id, shared=True)
            if not archive.is_file() or archive.is_symlink():
                abort(404)
            image_rows = db.execute(
                select(Image.file_path, Image.tags).where(Image.session_id == session_id)
            ).all()
            visible_names = {
                Path(file_path).name
                for file_path, tags in image_rows
                if admin or PENDING_REVIEW_TAG not in (tags or [])
            }
            if not visible_names:
                abort(404)

            with zipfile.ZipFile(archive) as source:
                archive_infos = [info for info in source.infolist() if not info.is_dir()]
                archive_names = {Path(info.filename).name for info in archive_infos}
                if archive_names == visible_names and len(archive_infos) == len(visible_names):
                    with archive.open("rb") as original:
                        shutil.copyfileobj(original, snapshot)
                else:
                    with zipfile.ZipFile(snapshot, "w", compression=zipfile.ZIP_DEFLATED) as filtered:
                        for info in archive_infos:
                            if Path(info.filename).name not in visible_names:
                                continue
                            with source.open(info) as original, filtered.open(info.filename, "w") as copied:
                                shutil.copyfileobj(original, copied)

        size = snapshot.tell()
        snapshot.seek(0)
        response = send_file(
            snapshot,
            mimetype="application/zip",
            as_attachment=True,
            download_name=archive.name,
        )
        response.content_length = size
        response.direct_passthrough = False
        response.call_on_close(snapshot.close)
        handed_off = True
        return response
    finally:
        if not handed_off:
            snapshot.close()


@sessions_bp.get("/archives/<int:session_id>/download")
@contributor_required
def download_session_archive(session_id):
    """Download a stored archive; student downloads omit submissions awaiting review."""
    return send_session_archive(session_id)


@sessions_bp.get("/<int:job_id>/download")
@contributor_required
def download_session_job(job_id):
    """Download the observing-night archive containing pictures from this capture job."""
    with SessionLocal() as db:
        if db.get(SessionJob, job_id) is None:
            abort(404)
        session_query = select(Image.session_id).where(Image.meta["job_id"].as_integer() == job_id)
        if not is_admin():
            session_query = session_query.where(~Image.tags.contains([PENDING_REVIEW_TAG]))
        session_ids = db.scalars(session_query.distinct()).all()

    if not session_ids:
        return jsonify({"error": "No uploaded pictures were found for this session."}), 404
    if len(session_ids) != 1:
        return jsonify({"error": "This capture spans multiple observing sessions."}), 409

    return send_session_archive(session_ids[0])


@sessions_bp.get("/next-pending")
@pi_required
def get_next_pending_job():
    """Polled by the Raspberry Pi. Returns a ready job, or the time of the next upcoming job."""
    now_utc = datetime.now(timezone.utc)

    with SessionLocal() as db:
        ready_query = (
            select(SessionJob)
            .where(
                SessionJob.device_id == DEVICE_ID,
                SessionJob.status == "pending",
                or_(
                    SessionJob.scheduled_for.is_(None),
                    SessionJob.scheduled_for <= now_utc,
                ),
            )
            .order_by(func.coalesce(SessionJob.scheduled_for, SessionJob.created_at).asc())
            .limit(1)
        )
        job = db.scalars(ready_query).first()
        if job:
            return jsonify(job.to_dict()), 200

        future_query = (
            select(SessionJob)
            .where(
                SessionJob.device_id == DEVICE_ID,
                SessionJob.status == "pending",
                SessionJob.scheduled_for > now_utc,
            )
            .order_by(SessionJob.scheduled_for.asc())
            .limit(1)
        )
        future_job = db.scalars(future_query).first()

        if future_job:
            # give pi timestamp for next job
            return jsonify({
                "status": "idle",
                "next_scheduled_for": future_job.scheduled_for.isoformat(),
            }), 200

        return jsonify({"status": "idle"}), 200


@sessions_bp.post("/<int:job_id>/ack")
@pi_required
def acknowledge_job(job_id):
    """The Pi calls this to update status: 'running', 'completed', or 'error'."""
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")

    if new_status not in ("running", "completed", "error"):
        return jsonify({"error": "status must be 'running', 'completed', or 'error'"}), 400

    with SessionLocal() as db:
        job = db.get(SessionJob, job_id) or abort(404)
        job.status = new_status

        if new_status == "running":
            job.started_at = func.now()
        elif new_status in ("completed", "error"):
            job.completed_at = func.now()

        db.commit()
        return jsonify(job.to_dict()), 200


@sessions_bp.delete("/<int:job_id>")
@admin_required
def delete_session_job(job_id):
    """Delete a specific session job by its ID."""
    with SessionLocal() as db:
        job = db.get(SessionJob, job_id) or abort(404)
        db.delete(job)
        db.commit()
        return jsonify({"status": "success", "message": f"Job {job_id} deleted successfully"}), 200


def captured_time(info):
    """When a picture was taken: from the Pi's file name, else the time stored in the zip."""
    if match := FRAME_NAME.match(Path(info.filename).name):
        return datetime.fromtimestamp(int(match.group(1)), tz=timezone.utc)
    return datetime(*info.date_time, tzinfo=TZ)


def pixel_size(data):
    try:
        with PILImage.open(io.BytesIO(data)) as img:
            return img.size
    except (UnidentifiedImageError, OSError):
        return None, None


def validate_uploaded_image(name, data, allowed_extensions=IMAGE_EXTENSIONS):
    jpeg_only = allowed_extensions == JPEG_EXTENSIONS
    allowed_formats = ("JPEG",) if jpeg_only else ("JPEG", "PNG")
    format_message = "a JPG/JPEG image" if jpeg_only else "a JPEG or PNG image"
    if Path(name).suffix.lower() not in allowed_extensions:
        abort(400, f"{name} must be {format_message}")
    try:
        with PILImage.open(io.BytesIO(data)) as image:
            if image.format not in allowed_formats:
                abort(400, f"{name} must be {format_message}")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                abort(413, f"{name} exceeds the 100-megapixel image limit")
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        abort(400, f"{name} is not a readable image")


def image_capture_time(stream):
    try:
        stream.seek(0)
        with PILImage.open(stream) as image:
            exif = image.getexif()
            # Cameras store "date taken" in the Exif sub-block (0x8769), not the main block,
            # and the main block's 306 is the last-edited time, so check the sub-block first.
            details = exif.get_ifd(0x8769)

            def tag(number):
                return details.get(number) or exif.get(number)

            raw_time = tag(36867) or tag(36868) or tag(306)
            raw_offset = tag(36881) or tag(36882) or tag(36880)
    except (UnidentifiedImageError, OSError, ValueError):
        return None
    finally:
        stream.seek(0)

    if not raw_time:
        return None
    try:
        captured = datetime.strptime(str(raw_time).strip(), "%Y:%m:%d %H:%M:%S")
        offset = datetime.strptime(str(raw_offset), "%z").tzinfo if raw_offset else TZ
    except ValueError:
        return None
    return captured.replace(tzinfo=offset)


def pictures_from_archive(source, allowed_extensions=IMAGE_EXTENSIONS, *, use_exif=False):
    pictures = []
    for info in source.infolist():
        if info.is_dir() or Path(info.filename).suffix.lower() not in allowed_extensions:
            continue
        name = secure_filename(Path(info.filename).name)
        if not name:
            abort(400, "The archive contains an image with an invalid filename")
        captured = None
        if use_exif:
            with source.open(info) as stream:
                captured = image_capture_time(stream)
        pictures.append((name, captured or captured_time(info), lambda info=info: source.read(info)))
    return sorted(pictures, key=lambda picture: picture[1])


def validate_contributor_archive(source):
    images = [
        info for info in source.infolist()
        if not info.is_dir() and Path(info.filename).suffix.lower() in JPEG_EXTENSIONS
    ]
    if len(images) > MAX_UPLOAD_IMAGES:
        abort(413, "A single upload may contain at most 100 images")
    if any(info.file_size > MAX_IMAGE_BYTES for info in images):
        abort(413, "An image exceeds the 256 MiB size limit")
    if sum(info.file_size for info in images) > MAX_UPLOAD_BYTES:
        abort(413, "Expanded images exceed the 2.5 GB upload limit")


def store_night_pictures(
    pictures, *, source_name, job_id=None, thumbnails=None, validate=False, initial_tags=None
):
    pictures = sorted(pictures, key=lambda picture: picture[1])
    first, last = pictures[0][1], pictures[-1][1]
    night = night_of(first)
    thumbnails = thumbnails or {}

    with SessionLocal() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('session_upload'))"))

        observing_session = db.scalar(select(ObservingSession).where(ObservingSession.night_of == night))
        if not observing_session:
            observing_session = ObservingSession(night_of=night)
            db.add(observing_session)
            db.flush()
        lock_session_archive(db, observing_session.id, shared=False)
        observing_session.started_at = min(filter(None, [observing_session.started_at, first]))
        observing_session.ended_at = max(filter(None, [observing_session.ended_at, last]))

        archive = session_zip(observing_session.id)
        added = 0
        low_resolution_images = []
        with zipfile.ZipFile(archive, "a", zipfile.ZIP_DEFLATED) as night_zip:
            in_zip = set(night_zip.namelist())
            for original_name, captured, read_data in pictures:
                name = secure_filename(Path(original_name).name)
                if not name:
                    abort(400, "An image has an invalid filename")

                data = read_data()
                if validate:
                    validate_uploaded_image(name, data)
                stem, suffix = Path(name).stem, Path(name).suffix
                suffix_number = 2
                while True:
                    file_path = f"sessions/{archive.name}/{name}"
                    existing = db.scalar(select(Image.id).where(Image.file_path == file_path))
                    if not existing and name not in in_zip:
                        break
                    if existing and name in in_zip and night_zip.read(name) == data:
                        break
                    name = f"{stem}-{suffix_number}{suffix}"
                    suffix_number += 1
                if existing and name in in_zip:
                    continue
                width, height = pixel_size(data)
                if width and height and width * height < MIN_PREVIEW_PIXELS:
                    low_resolution_images.append(name)
                preview_path = thumbnails.get(original_name)
                if not preview_path:
                    thumb_name = name
                    if source_name in ("admin-upload", "student-upload"):
                        thumb_name = (
                            f"session_{observing_session.id}_{Path(name).stem}_"
                            f"{Path(name).suffix.lstrip('.')}.jpg"
                        )
                    preview_path = save_thumbnail(thumb_name, data)
                if validate and not preview_path:
                    abort(400, f"Could not generate a thumbnail for {name}")

                night_zip.writestr(name, data)
                in_zip.add(name)
                metadata = {"source": source_name}
                if job_id is not None:
                    metadata["job_id"] = job_id
                db.add(Image(
                    session_id=observing_session.id,
                    file_path=file_path,
                    preview_path=preview_path,
                    captured_at=captured,
                    width=width,
                    height=height,
                    file_size_bytes=len(data),
                    meta=metadata,
                    tags=list(initial_tags or []),
                ))
                added += 1

        db.commit()
        return {
            "session_id": observing_session.id,
            "night_of": night,
            "images_added": added,
            "low_resolution_images": low_resolution_images,
        }


def store_pictures_by_night(pictures, *, source_name, initial_tags=None):
    groups = {}
    for picture in pictures:
        groups.setdefault(night_of(picture[1]), []).append(picture)
    return [
        store_night_pictures(
            group,
            source_name=source_name,
            validate=True,
            initial_tags=initial_tags,
        )
        for _, group in sorted(groups.items())
    ]


@sessions_bp.post("/upload")
@pi_required
def upload_observing_session():
    """
    Receives one finished job from the Observatory Pi:
        form field "job_id", file "archive" (zip of full-size pictures),
        files "thumbnails" (960x540 previews named thumb_<picture name>).
    The pictures join that night's ObservingSession, stored in data/sessions/session_<id>.zip,
    and the thumbnails go to data/thumbnails.
    """
    try:
        job_id = int(request.form.get("job_id") or request.form.get("session_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "job_id is required and must be an integer"}), 400

    archive = request.files.get("archive")
    if not archive:
        return jsonify({"error": "No session zip file provided (send it as 'archive')"}), 400

    with tempfile.TemporaryDirectory(dir=DATA_DIR) as tmp:
        upload_path = Path(tmp) / "upload.zip"
        archive.save(upload_path)
        try:
            source = zipfile.ZipFile(upload_path)
        except zipfile.BadZipFile:
            return jsonify({"error": "archive is not a zip file"}), 400

        with source:
            pictures = pictures_from_archive(source)
            if not pictures:
                return jsonify({"error": "The zip has no pictures in it"}), 400

            # Never trust names from the request: secure_filename strips folders and "..",
            # so nothing can be written outside data/.
            thumbnails = {}
            for thumb in request.files.getlist("thumbnails"):
                thumb_name = secure_filename(thumb.filename or "")
                if thumb_name.startswith("thumb_"):
                    thumb.save(THUMBNAILS_DIR / thumb_name)
                    thumbnails[thumb_name.removeprefix("thumb_")] = thumb_name

            result = store_night_pictures(
                pictures,
                source_name="pi",
                job_id=job_id,
                thumbnails=thumbnails,
            )

    return jsonify({
        "status": "success",
        "session_id": result["session_id"],
        "night_of": result["night_of"].isoformat(),
        "images_added": result["images_added"],
        "message": f"Job {job_id}: {result['images_added']} pictures added to the {result['night_of'].isoformat()} session.",
    }), 201


@sessions_bp.post("/admin-upload")
@limiter.limit("5 per hour", override_defaults=False)
@contributor_required
def upload_admin_images():
    """Students submit JPGs for review; admins may upload published JPGs directly."""
    review_required = g.user.role == "student"
    source_name = "student-upload" if review_required else "admin-upload"
    initial_tags = [PENDING_REVIEW_TAG] if review_required else []
    archive = request.files.get("archive")
    image_files = [file for file in request.files.getlist("images") if file.filename]
    if len(image_files) > MAX_UPLOAD_IMAGES:
        return jsonify({"error": "A single upload may contain at most 100 images"}), 413
    if archive and image_files:
        return jsonify({"error": "Upload either one ZIP archive or individual images, not both."}), 400

    if archive and archive.filename:
        if Path(archive.filename).suffix.lower() != ".zip":
            return jsonify({"error": "The uploaded archive must be a ZIP file."}), 400
        with tempfile.TemporaryDirectory(dir=DATA_DIR) as tmp:
            upload_path = Path(tmp) / "admin-upload.zip"
            archive.save(upload_path)
            try:
                source = zipfile.ZipFile(upload_path)
            except zipfile.BadZipFile:
                return jsonify({"error": "The uploaded file is not a valid ZIP archive."}), 400
            with source:
                contains_png = any(
                    not info.is_dir() and Path(info.filename).suffix.lower() == ".png"
                    for info in source.infolist()
                )
                if contains_png:
                    return jsonify({"error": "ZIP archives may only contain JPG/JPEG images."}), 400
                try:
                    validate_contributor_archive(source)
                    pictures = pictures_from_archive(source, JPEG_EXTENSIONS, use_exif=True)
                    for name, _, read_data in pictures:
                        validate_uploaded_image(name, read_data(), JPEG_EXTENSIONS)
                except (zipfile.BadZipFile, RuntimeError, EOFError):
                    return jsonify({"error": "The ZIP archive is damaged or unreadable."}), 400
                except HTTPException as error:
                    return jsonify({"error": error.description}), error.code
                if not pictures:
                    return jsonify({"error": "The ZIP archive contains no JPG/JPEG images."}), 400
                sessions = store_pictures_by_night(
                    pictures,
                    source_name=source_name,
                    initial_tags=initial_tags,
                )
    elif image_files:
        fallback_raw = request.form.get("fallback_captured_at", "").strip()
        try:
            fallback_time = parse_time(fallback_raw) if fallback_raw else None
        except (ValueError, TypeError, AttributeError):
            return jsonify({"error": "Enter a valid fallback date and time."}), 400

        pictures = []
        for file in image_files:
            name = secure_filename(file.filename or "")
            if not name:
                return jsonify({"error": "An uploaded image has an invalid filename."}), 400
            if Path(name).suffix.lower() not in JPEG_EXTENSIONS:
                return jsonify({"error": f"{name} must be a JPG/JPEG image."}), 400
            file.stream.seek(0, os.SEEK_END)
            size = file.stream.tell()
            file.stream.seek(0)
            if size > MAX_IMAGE_BYTES:
                return jsonify({"error": f"{name} exceeds the 256 MiB size limit"}), 413
            try:
                validate_uploaded_image(name, file.stream.read(), JPEG_EXTENSIONS)
            except HTTPException as error:
                return jsonify({"error": error.description}), error.code
            captured = image_capture_time(file.stream) or fallback_time
            if captured is None:
                return jsonify({
                    "error": "At least one image has no EXIF capture time. Enter a fallback date and time, then retry."
                }), 400
            file.stream.seek(0)
            pictures.append((name, captured, lambda file=file: file.stream.read()))
        sessions = store_pictures_by_night(
            pictures,
            source_name=source_name,
            initial_tags=initial_tags,
        )
    else:
        return jsonify({"error": "Choose one ZIP archive or at least one JPG/JPEG image."}), 400

    total_added = sum(session["images_added"] for session in sessions)
    session_count = len(sessions)
    low_resolution_images = [
        name
        for session in sessions
        for name in session["low_resolution_images"]
    ]
    message = (
        f"Submitted {total_added} image{'' if total_added == 1 else 's'} for admin review."
        if review_required
        else (
            f"Uploaded {total_added} image{'' if total_added == 1 else 's'} "
            f"across {session_count} observing session{'' if session_count == 1 else 's'}."
        )
    )
    return jsonify({
        "status": "success",
        "images_added": total_added,
        "review_required": review_required,
        "low_resolution_images": low_resolution_images,
        "sessions": [
            {
                "session_id": session["session_id"],
                "night_of": session["night_of"].isoformat(),
                "images_added": session["images_added"],
            }
            for session in sessions
        ],
        "message": message,
    }), 201
