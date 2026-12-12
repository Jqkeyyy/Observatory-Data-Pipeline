"""
Capture jobs (what the Pi should capture) and the routes the Observatory Pi calls:
polling for work, reporting status, and uploading the finished pictures.

    Signed in:   GET    /api/sessions/jobs?status=pending
    Admins:      POST   /api/sessions/jobs
                 DELETE /api/sessions/jobs/<id>
    Pi only:     GET    /api/sessions/jobs/next-pending   (needs the PI_API_KEY, see auth.pi_required)
                 POST   /api/sessions/jobs/<id>/ack
                 POST   /api/sessions/jobs/upload
"""

import io
import re
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, abort, jsonify, request, send_file
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from sqlalchemy import func, or_, select, text
from werkzeug.utils import secure_filename

from auth import admin_required, login_required, pi_required
from db.models import Image, ObservingSession, SessionJob
from db.session import SessionLocal
from storage import DATA_DIR, THUMBNAILS_DIR, TZ, night_of, save_thumbnail, session_zip

sessions_bp = Blueprint("sessions", __name__, url_prefix="/api/sessions/jobs")

DEVICE_ID = "observatory_pi_1"  # only one Pi for now
MIN_INTERVAL_S = 30  # Dr. Nine: no more than ~2 pictures a minute (the database enforces this too)
DEFAULT_INTERVAL_S = 60  # used when the admin doesn't pick an interval
STATUSES = ("pending", "running", "completed", "error")
ACTIVE_STATUSES = ("pending", "running")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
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
@login_required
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


@sessions_bp.get("/archives")
@admin_required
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
        session_rows = db.execute(
            select(
                ObservingSession.id,
                ObservingSession.night_of,
                ObservingSession.started_at,
                ObservingSession.ended_at,
                func.count(Image.id),
            )
            .outerjoin(Image, Image.session_id == ObservingSession.id)
            .where(ObservingSession.id.in_(archive_ids))
            .group_by(ObservingSession.id)
        ).all()
        job_rows = db.execute(
            select(Image.session_id, Image.meta["job_id"].as_integer())
            .where(
                Image.session_id.in_(archive_ids),
                Image.meta["job_id"].as_integer().is_not(None),
            )
            .distinct()
        ).all()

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
    for session_id, job_id in job_rows:
        if session_id in sessions:
            sessions[session_id]["job_ids"].append(job_id)

    archives = [
        sessions.get(session_id, {
            "id": session_id,
            "night_of": None,
            "started_at": None,
            "ended_at": None,
            "image_count": 0,
            "job_ids": [],
        })
        for session_id in archive_ids
    ]
    archives.sort(key=lambda archive: (archive["night_of"] or "", archive["id"]), reverse=True)
    return jsonify(archives), 200


@sessions_bp.get("/archives/<int:session_id>/download")
@admin_required
def download_session_archive(session_id):
    """Download a stored observing-session archive."""
    archive = session_zip(session_id)
    if not archive.is_file() or archive.is_symlink():
        abort(404)
    return send_file(
        archive,
        mimetype="application/zip",
        as_attachment=True,
        download_name=archive.name,
    )


@sessions_bp.get("/<int:job_id>/download")
@admin_required
def download_session_job(job_id):
    """Download the observing-night archive containing pictures from this capture job."""
    with SessionLocal() as db:
        if db.get(SessionJob, job_id) is None:
            abort(404)
        session_ids = db.scalars(
            select(Image.session_id)
            .where(Image.meta["job_id"].as_integer() == job_id)
            .distinct()
        ).all()

    if not session_ids:
        return jsonify({"error": "No uploaded pictures were found for this session."}), 404
    if len(session_ids) != 1:
        return jsonify({"error": "This capture spans multiple observing sessions."}), 409

    archive = session_zip(session_ids[0])
    if not archive.is_file():
        return jsonify({"error": "The session archive is not available."}), 404

    return send_file(
        archive,
        mimetype="application/zip",
        as_attachment=True,
        download_name=archive.name,
    )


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
            pictures = [
                info for info in source.infolist()
                if not info.is_dir() and info.filename.lower().endswith(IMAGE_EXTENSIONS)
            ]
            if not pictures:
                return jsonify({"error": "The zip has no pictures in it"}), 400
            pictures.sort(key=captured_time)

            # Never trust names from the request: secure_filename strips folders and "..",
            # so nothing can be written outside data/.
            thumbnails = {}
            for thumb in request.files.getlist("thumbnails"):
                thumb_name = secure_filename(thumb.filename or "")
                if thumb_name.startswith("thumb_"):
                    thumb.save(THUMBNAILS_DIR / thumb_name)
                    thumbnails[thumb_name.removeprefix("thumb_")] = thumb_name

            with SessionLocal() as db:
                # One upload at a time, so two never write to the same zip at once
                db.execute(text("SELECT pg_advisory_xact_lock(hashtext('session_upload'))"))

                first, last = captured_time(pictures[0]), captured_time(pictures[-1])
                night = night_of(first)
                observing_session = db.scalar(select(ObservingSession).where(ObservingSession.night_of == night))
                if not observing_session:
                    observing_session = ObservingSession(night_of=night)
                    db.add(observing_session)
                    db.flush()
                observing_session.started_at = min(filter(None, [observing_session.started_at, first]))
                observing_session.ended_at = max(filter(None, [observing_session.ended_at, last]))

                zip_path = session_zip(observing_session.id)
                added = 0
                with zipfile.ZipFile(zip_path, "a", zipfile.ZIP_DEFLATED) as night_zip:
                    in_zip = set(night_zip.namelist())
                    for info in pictures:
                        name = secure_filename(Path(info.filename).name)
                        file_path = f"sessions/{zip_path.name}/{name}"
                        if db.scalar(select(Image.id).where(Image.file_path == file_path)):
                            continue  # already uploaded (the Pi retried)

                        data = source.read(info)
                        if name not in in_zip:
                            night_zip.writestr(name, data)
                            in_zip.add(name)

                        width, height = pixel_size(data)
                        db.add(Image(
                            session_id=observing_session.id,
                            file_path=file_path,
                            preview_path=thumbnails.get(name) or save_thumbnail(name, data),  # Pi didn't send one
                            captured_at=captured_time(info),
                            width=width,
                            height=height,
                            file_size_bytes=len(data),
                            meta={"source": "pi", "job_id": job_id},
                        ))
                        added += 1

                db.commit()
                session_id = observing_session.id

    return jsonify({
        "status": "success",
        "session_id": session_id,
        "night_of": night.isoformat(),
        "images_added": added,
        "message": f"Job {job_id}: {added} pictures added to the {night.isoformat()} session.",
    }), 201
