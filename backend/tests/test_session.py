
import io
import zipfile
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from PIL import Image as PILImage

from db.models import Image, ObservingSession, SessionJob, User
from db.session import SessionLocal
from routes import sessions
import storage


URL = "/api/sessions/jobs"
PI = {"Authorization": "Bearer test-pi-key"}




@pytest.fixture(autouse=True)
def pi_key(monkeypatch):
    monkeypatch.setenv("PI_API_KEY", "test-pi-key")


@pytest.fixture
def users():
    with SessionLocal() as db:
        student = User(
            email=f"student-{uuid4().hex}@test.edu",
            name="Student",
            role="user"
        )

        admin = User(
            email=f"admin-{uuid4().hex}@test.edu",
            name="Admin",
            role="admin"
        )

        db.add_all([student, admin])
        db.commit()

        ids = {
            "student": student.id,
            "admin": admin.id
        }

    yield ids

    with SessionLocal() as db:
        for user_id in ids.values():
            user = db.get(User, user_id)

            if user:
                db.delete(user)

        db.commit()


def sign_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


@pytest.fixture
def device(monkeypatch):
    device_id = f"test_{uuid4().hex[:12]}"
    monkeypatch.setattr(sessions, "DEVICE_ID", device_id)

    yield device_id

    with SessionLocal() as db:
        db.query(SessionJob).filter_by(
            device_id=device_id
        ).delete()

        db.commit()


def job_payload(**extra):
    when = datetime.now(timezone.utc) + timedelta(days=365)

    return {
        "duration_seconds": 120,
        "scheduled_for": when.isoformat(),
        **extra
    }


@pytest.fixture
def job(client, users, device):
    sign_in(client, users["admin"])

    response = client.post(URL, json=job_payload())

    assert response.status_code == 201

    return response.get_json()




def test_create_job(client, users, device):
    sign_in(client, users["admin"])

    response = client.post(URL, json=job_payload())

    assert response.status_code == 201

    body = response.get_json()

    assert body["status"] == "pending"
    assert body["duration_seconds"] == 120
    assert body["interval_seconds"] == 60

    with SessionLocal() as db:
        saved_job = db.get(SessionJob, body["id"])
        assert saved_job is not None
        assert saved_job.status == "pending"


@pytest.mark.parametrize("duration", [0, -60])
def test_invalid_duration(client, users, duration):
    sign_in(client, users["admin"])

    response = client.post(
        URL,
        json=job_payload(duration_seconds=duration)
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_noninteger_duration(client, users):
    sign_in(client, users["admin"])

    response = client.post(
        URL,
        json=job_payload(duration_seconds="invalid")
    )

    assert response.status_code == 400


def test_noninteger_interval(client, users):
    sign_in(client, users["admin"])

    response = client.post(
        URL,
        json=job_payload(interval_seconds="invalid")
    )

    assert response.status_code == 400


def test_student_cannot_create_job(client, users):
    sign_in(client, users["student"])

    response = client.post(
        URL,
        json=job_payload(interval_seconds=30)
    )

    assert response.status_code == 403


def test_interval_below_minimum(client, users):
    sign_in(client, users["admin"])

    response = client.post(
        URL,
        json=job_payload(interval_seconds=10)
    )

    assert response.status_code == 400


def test_invalid_scheduled_time(client, users):
    sign_in(client, users["admin"])

    response = client.post(
        URL,
        json=job_payload(scheduled_for="invalid")
    )

    assert response.status_code == 400


def test_scheduled_time_in_past(client, users):
    sign_in(client, users["admin"])

    past = datetime.now(timezone.utc) - timedelta(days=1)

    response = client.post(
        URL,
        json=job_payload(scheduled_for=past.isoformat())
    )

    assert response.status_code == 400


def test_overlapping_jobs(client, users, device):
    sign_in(client, users["admin"])

    payload = job_payload()

    first = client.post(URL, json=payload)
    assert first.status_code == 201

    second = client.post(URL, json=payload)

    assert second.status_code == 409
    assert second.get_json()["conflict"]["id"] == (
        first.get_json()["id"]
    )




def test_get_jobs(client, job):
    response = client.get(URL)

    assert response.status_code == 200
    assert response.is_json

    assert any(
        item["id"] == job["id"]
        for item in response.get_json()
    )


def test_filter_jobs(client, job):
    response = client.get(f"{URL}?status=pending")

    assert response.status_code == 200

    jobs = response.get_json()

    assert any(item["id"] == job["id"] for item in jobs)
    assert all(item["status"] == "pending" for item in jobs)


def test_invalid_status_filter(client, users):
    sign_in(client, users["admin"])

    response = client.get(f"{URL}?status=invalid")

    assert response.status_code == 400




def test_next_pending_job(client, users, device):
    sign_in(client, users["admin"])

    created = client.post(
        URL,
        json={"duration_seconds": 120}
    )

    assert created.status_code == 201

    response = client.get(
        f"{URL}/next-pending",
        headers=PI
    )

    assert response.status_code == 200
    assert response.get_json()["id"] == (
        created.get_json()["id"]
    )


def test_future_pending_job(client, job):
    response = client.get(
        f"{URL}/next-pending",
        headers=PI
    )

    assert response.status_code == 200

    body = response.get_json()

    assert body["status"] == "idle"
    assert "next_scheduled_for" in body


def test_no_pending_jobs(client, device):
    response = client.get(
        f"{URL}/next-pending",
        headers=PI
    )

    assert response.status_code == 200
    assert response.get_json() == {"status": "idle"}




@pytest.mark.parametrize(
    "status",
    ["running", "completed", "error"]
)
def test_acknowledge_job(client, job, status):
    response = client.post(
        f"{URL}/{job['id']}/ack",
        json={"status": status},
        headers=PI
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == status

    with SessionLocal() as db:
        saved_job = db.get(SessionJob, job["id"])

        assert saved_job.status == status

        if status == "running":
            assert saved_job.started_at is not None
        else:
            assert saved_job.completed_at is not None


def test_invalid_acknowledgement(client, job):
    response = client.post(
        f"{URL}/{job['id']}/ack",
        json={"status": "invalid"},
        headers=PI
    )

    assert response.status_code == 400


def test_acknowledge_missing_job(client):
    response = client.post(
        f"{URL}/999999999/ack",
        json={"status": "running"},
        headers=PI
    )

    assert response.status_code == 404




def test_delete_job(client, job):
    response = client.delete(f"{URL}/{job['id']}")

    assert response.status_code == 200
    assert response.get_json()["status"] == "success"

    with SessionLocal() as db:
        assert db.get(SessionJob, job["id"]) is None


def test_delete_missing_job(client, users):
    sign_in(client, users["admin"])

    response = client.delete(f"{URL}/999999999")

    assert response.status_code == 404




@pytest.fixture
def upload_storage(tmp_path, monkeypatch):
    session_dir = tmp_path / "sessions"
    thumbnail_dir = tmp_path / "thumbnails"

    session_dir.mkdir()
    thumbnail_dir.mkdir()

    monkeypatch.setattr(sessions, "DATA_DIR", tmp_path)
    monkeypatch.setattr(
        sessions, "THUMBNAILS_DIR", thumbnail_dir
    )
    monkeypatch.setattr(
        storage, "SESSIONS_DIR", session_dir
    )
    monkeypatch.setattr(
        storage, "THUMBNAILS_DIR", thumbnail_dir
    )

    return session_dir, thumbnail_dir


@pytest.fixture
def capture_time():
    taken = datetime(2200, 1, 1, 4, tzinfo=timezone.utc)

    taken += timedelta(days=uuid4().int % 30000)

    night = storage.night_of(taken)

    with SessionLocal() as db:
        assert db.query(ObservingSession).filter_by(
            night_of=night
        ).first() is None

    yield taken

    with SessionLocal() as db:
        session = db.query(ObservingSession).filter_by(
            night_of=night
        ).first()

        if session:
            db.query(Image).filter_by(
                session_id=session.id
            ).delete()

            db.delete(session)
            db.commit()


def make_archive(taken):
    picture = io.BytesIO()

    PILImage.new("RGB", (32, 18)).save(
        picture, "JPEG"
    )

    archive = io.BytesIO()

    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(
            f"frame_{int(taken.timestamp())}_001.jpg",
            picture.getvalue()
        )

    archive.seek(0)

    return archive




def test_upload_images(
    client, job, upload_storage, capture_time
):
    response = client.post(
        f"{URL}/upload",
        data={
            "job_id": str(job["id"]),
            "archive": (
                make_archive(capture_time),
                "images.zip"
            )
        },
        headers=PI,
        content_type="multipart/form-data"
    )

    assert response.status_code == 201

    body = response.get_json()

    assert body["status"] == "success"
    assert body["images_added"] == 1

    session_dir, thumbnail_dir = upload_storage

    with SessionLocal() as db:
        image = db.query(Image).filter_by(
            session_id=body["session_id"]
        ).one()

        assert image.width == 32
        assert image.height == 18
        assert image.file_size_bytes > 0

        assert (thumbnail_dir / image.preview_path).exists()

        zip_path = (
            session_dir / f"session_{body['session_id']}.zip"
        )

        assert zip_path.exists()

        with zipfile.ZipFile(zip_path) as zf:
            assert image.file_path.split("/")[-1] in zf.namelist()


def test_admin_can_download_session_archive(client, job, upload_storage, capture_time):
    response = client.post(
        f"{URL}/upload",
        data={
            "job_id": str(job["id"]),
            "archive": (make_archive(capture_time), "images.zip"),
        },
        headers=PI,
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    session_id = response.get_json()["session_id"]

    with SessionLocal() as db:
        db.get(SessionJob, job["id"]).status = "completed"
        db.commit()

    archives = client.get(f"{URL}/archives")
    assert archives.status_code == 200
    archive_record = archives.get_json()[0]
    assert archive_record["id"] == session_id
    assert archive_record["night_of"] == storage.night_of(capture_time).isoformat()
    assert archive_record["image_count"] == 1
    assert archive_record["job_ids"] == [job["id"]]

    archive_download = client.get(f"{URL}/archives/{session_id}/download")
    assert archive_download.status_code == 200
    assert archive_download.mimetype == "application/zip"

    download = client.get(f"{URL}/{job['id']}/download")

    assert download.status_code == 200
    assert download.mimetype == "application/zip"
    assert download.headers["Content-Disposition"] == f'attachment; filename=session_{session_id}.zip'
    with zipfile.ZipFile(io.BytesIO(download.data)) as archive:
        assert archive.namelist()


def test_student_cannot_download_session_archive(client, job, users):
    sign_in(client, users["student"])

    response = client.get(f"{URL}/{job['id']}/download")

    assert response.status_code == 403


def test_download_missing_session_archive_returns_not_found(client, job):
    response = client.get(f"{URL}/{job['id']}/download")

    assert response.status_code == 404


def test_duplicate_upload(
    client, job, upload_storage, capture_time
):
    for expected in [1, 0]:
        response = client.post(
            f"{URL}/upload",
            data={
                "job_id": str(job["id"]),
                "archive": (
                    make_archive(capture_time),
                    "images.zip"
                )
            },
            headers=PI,
            content_type="multipart/form-data"
        )

        assert response.status_code == 201
        assert response.get_json()["images_added"] == expected


def test_upload_missing_job_id(client):
    response = client.post(
        f"{URL}/upload",
        headers=PI
    )

    assert response.status_code == 400


def test_upload_missing_archive(client, job):
    response = client.post(
        f"{URL}/upload",
        data={"job_id": str(job["id"])},
        headers=PI
    )

    assert response.status_code == 400


def test_upload_invalid_zip(client, job, upload_storage):
    response = client.post(
        f"{URL}/upload",
        data={
            "job_id": str(job["id"]),
            "archive": (
                io.BytesIO(b"invalid zip"),
                "invalid.zip"
            )
        },
        headers=PI,
        content_type="multipart/form-data"
    )

    assert response.status_code == 400


def test_upload_empty_zip(client, job, upload_storage):
    archive = io.BytesIO()

    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("readme.txt", "No pictures")

    archive.seek(0)

    response = client.post(
        f"{URL}/upload",
        data={
            "job_id": str(job["id"]),
            "archive": (archive, "empty.zip")
        },
        headers=PI,
        content_type="multipart/form-data"
    )

    assert response.status_code == 400
