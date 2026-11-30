"""A whole night at the fastest allowed interval uploads in one go (12 hours at 30 seconds = 1,440 pictures).
The Pi sends one preview file per picture, which used to hit Flask's 1,000-file limit."""

import io
import zipfile
from datetime import datetime, timezone

from PIL import Image as PILImage

from db.models import Image, ObservingSession, SessionJob
from db.session import SessionLocal
from storage import THUMBNAILS_DIR, session_zip

PI_KEY = "test-pi-key"


def test_twelve_hours_at_30_seconds_uploads(client, monkeypatch):
    monkeypatch.setenv("PI_API_KEY", PI_KEY)
    with SessionLocal() as db:
        job = SessionJob(device_id="observatory_pi_1", duration_seconds=12 * 3600, interval_seconds=30, status="running")
        db.add(job)
        db.commit()
        job_id = job.id

    picture = io.BytesIO()
    PILImage.new("RGB", (16, 9)).save(picture, "JPEG")
    picture = picture.getvalue()
    start = int(datetime(2199, 6, 1, 1, 0, tzinfo=timezone.utc).timestamp())  # far future, so no real night clashes
    names = [f"frame_{start + 30 * n}_{n + 1:03d}.jpg" for n in range(1440)]
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        for name in names:
            zf.writestr(name, picture)
    archive.seek(0)

    response = client.post(
        "/api/sessions/jobs/upload",
        data={
            "job_id": str(job_id),
            "archive": (archive, "job.zip"),
            "thumbnails": [(io.BytesIO(picture), f"thumb_{name}") for name in names],
        },
        headers={"Authorization": f"Bearer {PI_KEY}"},
        content_type="multipart/form-data",
    )
    body = response.get_json()
    try:
        assert response.status_code == 201, body
        assert body["images_added"] == 1440
    finally:
        with SessionLocal() as db:
            if session_id := body.get("session_id"):
                for img in db.query(Image).filter_by(session_id=session_id):
                    db.delete(img)
                db.delete(db.get(ObservingSession, session_id))
                session_zip(session_id).unlink(missing_ok=True)
            db.delete(db.get(SessionJob, job_id))
            db.commit()
        for name in names:
            (THUMBNAILS_DIR / f"thumb_{name}").unlink(missing_ok=True)
