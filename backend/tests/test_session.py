
import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image as PILImage
from flask import g

from db.models import Image, ObservingSession, PENDING_REVIEW_TAG, SessionJob, User
from db.session import SessionLocal
from routes import images, sessions
import storage


URL = "/api/sessions/jobs"
PI = {"Authorization": "Bearer test-pi-key"}




@pytest.fixture(autouse=True)
def pi_key(monkeypatch):
    monkeypatch.setenv("PI_API_KEY", "test-pi-key")


@pytest.fixture
def users():
    with SessionLocal() as db:
        user = User(
            email=f"user-{uuid4().hex}@test.edu",
            name="User",
            role="user",
        )

        student = User(
            email=f"student-{uuid4().hex}@test.edu",
            name="Student",
            role="student"
        )

        admin = User(
            email=f"admin-{uuid4().hex}@test.edu",
            name="Admin",
            role="admin"
        )

        db.add_all([user, student, admin])
        db.commit()

        ids = {
            "user": user.id,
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


def test_upcoming_sessions_are_public_and_limited_to_five(client, device):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        jobs = [
            SessionJob(
                device_id=device,
                duration_seconds=120,
                interval_seconds=60,
                scheduled_for=now + timedelta(days=day),
                status="pending",
            )
            for day in range(1, 8)
        ]
        jobs.extend([
            SessionJob(
                device_id=device,
                duration_seconds=120,
                interval_seconds=60,
                scheduled_for=None,
                status="pending",
            ),
            SessionJob(
                device_id=device,
                duration_seconds=120,
                interval_seconds=60,
                scheduled_for=now - timedelta(days=1),
                status="pending",
            ),
            SessionJob(
                device_id=device,
                duration_seconds=120,
                interval_seconds=60,
                scheduled_for=now + timedelta(days=8),
                status="completed",
            ),
        ])
        db.add_all(jobs)
        db.commit()
        expected = [
            job.scheduled_for.isoformat()
            for job in db.query(SessionJob)
            .filter(
                SessionJob.device_id == device,
                SessionJob.status == "pending",
                SessionJob.scheduled_for > now,
            )
            .order_by(SessionJob.scheduled_for.asc())
            .limit(5)
        ]

    response = client.get(f"{URL}/upcoming")

    assert response.status_code == 200
    sessions = response.get_json()
    assert [session["scheduled_for"] for session in sessions] == expected
    assert all(set(session) == {"scheduled_for", "duration_seconds"} for session in sessions)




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


@pytest.fixture
def contributor_without_database(client, monkeypatch, tmp_path):
    def current_user():
        g.user = SimpleNamespace(role="student")
        return g.user

    monkeypatch.setattr("auth.current_user", current_user)
    monkeypatch.setattr(sessions, "DATA_DIR", tmp_path)
    sign_in(client, uuid4().int)
    return client


def small_jpeg():
    picture = io.BytesIO()
    PILImage.new("RGB", (16, 9)).save(picture, "JPEG")
    return picture.getvalue()


def zip_of_images(count):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for index in range(count):
            zf.writestr(f"picture_{index}.jpg", small_jpeg())
    archive.seek(0)
    return archive


def test_contributor_zip_image_count_boundary(contributor_without_database, monkeypatch):
    client = contributor_without_database
    stored = []

    def store(pictures, **_kwargs):
        stored.append(len(pictures))
        return [{
            "session_id": 1,
            "night_of": datetime(2026, 1, 1).date(),
            "images_added": len(pictures),
            "low_resolution_images": [],
        }]

    monkeypatch.setattr(sessions, "store_pictures_by_night", store)
    accepted = client.post(
        f"{URL}/admin-upload",
        data={"archive": (zip_of_images(100), "images.zip")},
    )
    rejected = client.post(
        f"{URL}/admin-upload",
        data={"archive": (zip_of_images(101), "images.zip")},
    )
    assert accepted.status_code == 201
    assert rejected.status_code == 413
    assert stored == [100]


def test_contributor_individual_image_count_boundary(contributor_without_database, monkeypatch):
    client = contributor_without_database
    stored = []

    def store(pictures, **_kwargs):
        stored.append(len(pictures))
        return [{
            "session_id": 1,
            "night_of": datetime(2026, 1, 1).date(),
            "images_added": len(pictures),
            "low_resolution_images": [],
        }]

    monkeypatch.setattr(sessions, "store_pictures_by_night", store)

    def upload(count):
        return client.post(f"{URL}/admin-upload", data={
            "fallback_captured_at": "2026-01-01T04:00:00",
            "images": [(io.BytesIO(small_jpeg()), f"picture_{i}.jpg") for i in range(count)],
        })

    assert upload(100).status_code == 201
    assert upload(101).status_code == 413
    assert stored == [100]


def test_contributor_upload_rejects_expanded_zip_and_oversized_images(
    contributor_without_database, monkeypatch
):
    client = contributor_without_database
    monkeypatch.setattr(sessions, "MAX_UPLOAD_BYTES", len(small_jpeg()))
    response = client.post(
        f"{URL}/admin-upload",
        data={"archive": (zip_of_images(2), "images.zip")},
    )
    assert response.status_code == 413
    assert "Expanded" in response.get_json()["error"]

    monkeypatch.setattr(sessions, "MAX_IMAGE_BYTES", len(small_jpeg()) - 1)
    response = client.post(
        f"{URL}/admin-upload",
        data={"archive": (zip_of_images(1), "images.zip")},
    )
    assert response.status_code == 413
    assert "image" in response.get_json()["error"].lower()


def test_contributor_upload_rejects_excessive_pixels(contributor_without_database, monkeypatch):
    monkeypatch.setattr(sessions, "MAX_IMAGE_PIXELS", 100)
    response = contributor_without_database.post(
        f"{URL}/admin-upload",
        data={"archive": (zip_of_images(1), "images.zip")},
    )
    assert response.status_code == 413
    assert "megapixel" in response.get_json()["error"]


def test_contributor_upload_request_size_and_rate_limits(contributor_without_database, monkeypatch):
    monkeypatch.setattr("server.MAX_UPLOAD_BYTES", 100)
    response = contributor_without_database.post(
        f"{URL}/admin-upload",
        data={"archive": (zip_of_images(1), "images.zip")},
    )
    assert response.status_code == 413
    for _ in range(4):
        assert contributor_without_database.post(f"{URL}/admin-upload").status_code == 400
    assert contributor_without_database.post(f"{URL}/admin-upload").status_code == 429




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


def test_admin_upload_requires_admin(client, users):
    endpoint = f"{URL}/admin-upload"
    assert client.post(endpoint).status_code == 401

    sign_in(client, users["user"])
    assert client.post(endpoint).status_code == 403

    sign_in(client, users["student"])
    response = client.post(endpoint)
    assert response.status_code == 400
    assert "Choose one ZIP archive" in response.get_json()["error"]


def test_admin_can_upload_zip_and_generate_thumbnail(client, users, upload_storage, capture_time):
    sign_in(client, users["admin"])
    response = client.post(
        f"{URL}/admin-upload",
        data={"archive": (make_archive(capture_time), "images.zip")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert body["images_added"] == 1
    assert body["review_required"] is False
    assert body["low_resolution_images"] == [
        "frame_" + str(int(capture_time.timestamp())) + "_001.jpg"
    ]
    assert body["sessions"][0]["night_of"] == storage.night_of(capture_time).isoformat()

    session_dir, thumbnail_dir = upload_storage
    with SessionLocal() as db:
        image = db.query(Image).filter_by(session_id=body["sessions"][0]["session_id"]).one()
        assert image.meta["source"] == "admin-upload"
        assert image.preview_path and (thumbnail_dir / image.preview_path).exists()
        with zipfile.ZipFile(session_dir / f"session_{image.session_id}.zip") as archive:
            assert image.file_path.split("/")[-1] in archive.namelist()


def test_student_uploads_wait_for_admin_approval(client, users, upload_storage, capture_time):
    sign_in(client, users["student"])
    response = client.post(
        f"{URL}/admin-upload",
        data={"archive": (make_archive(capture_time), "student-images.zip")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert body["review_required"] is True
    assert "admin review" in body["message"]
    assert body["images_added"] == 1
    session_id = body["sessions"][0]["session_id"]

    with SessionLocal() as db:
        image = db.query(Image).filter_by(session_id=session_id).one()
        assert image.meta["source"] == "student-upload"
        assert image.tags == [PENDING_REVIEW_TAG]
        image_id = image.id

    public_results = client.get(f"/api/images?tag={PENDING_REVIEW_TAG}")
    assert public_results.status_code == 200
    assert public_results.get_json() == []

    sign_in(client, users["admin"])
    admin_results = client.get(f"/api/images?tag={PENDING_REVIEW_TAG}")
    assert admin_results.status_code == 200
    assert [image["id"] for image in admin_results.get_json()] == [image_id]


@pytest.mark.parametrize("source", ["student-upload", "admin-upload"])
def test_upload_thumbnail_names_are_unique_per_night_and_filename(monkeypatch, upload_storage, source):
    class FakeDatabase:
        def __init__(self):
            self.images = []
            self.session = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, *args):
            pass

        def scalar(self, *args):
            return None

        def add(self, obj):
            if isinstance(obj, ObservingSession):
                self.session = obj
            else:
                self.images.append(obj)

        def flush(self):
            self.session.id = len(databases) + 1

        def commit(self):
            databases.append(self)

    databases = []
    monkeypatch.setattr(sessions, "SessionLocal", FakeDatabase)
    _, thumbnail_dir = upload_storage
    taken = datetime(2200, 1, 1, 4, tzinfo=timezone.utc)

    def picture(name, color, when):
        data = io.BytesIO()
        PILImage.new("RGB", (32, 18), color).save(data, "JPEG")
        return name, when, lambda: data.getvalue()

    sessions.store_night_pictures([picture("IMG.0001.jpg", "red", taken)], source_name=source)
    original = databases[0].images[0].preview_path
    before = (thumbnail_dir / original).read_bytes()
    later = taken + timedelta(days=1)
    sessions.store_night_pictures(
        [picture("IMG.0001.jpg", "blue", later), picture("IMG.0002.jpg", "green", later)],
        source_name=source,
    )
    later_paths = [image.preview_path for image in databases[1].images]
    assert len({original, *later_paths}) == 3
    assert (thumbnail_dir / original).read_bytes() == before


def test_student_thumbnails_do_not_overwrite_published_images(
    client, users, upload_storage, capture_time, monkeypatch
):
    _, thumbnail_dir = upload_storage
    monkeypatch.setattr(images, "THUMBNAILS_DIR", thumbnail_dir)
    next_time = capture_time + timedelta(days=1)
    next_night = storage.night_of(next_time)
    with SessionLocal() as db:
        assert db.query(ObservingSession).filter_by(night_of=next_night).first() is None

    def upload(taken, pictures):
        files = []
        for filename, color in pictures:
            data = io.BytesIO()
            PILImage.new("RGB", (32, 18), color).save(data, "JPEG")
            data.seek(0)
            files.append((data, filename))
        return client.post(
            f"{URL}/admin-upload",
            data={"images": files, "fallback_captured_at": taken.isoformat()},
            content_type="multipart/form-data",
        )

    try:
        sign_in(client, users["student"])
        first = upload(capture_time, [("IMG.0001.jpg", "red")])
        assert first.status_code == 201, first.get_json()
        with SessionLocal() as db:
            image = db.query(Image).filter_by(session_id=first.get_json()["sessions"][0]["session_id"]).one()
            image.tags = []
            image_id = image.id
            db.commit()

        with client.session_transaction() as session:
            session.clear()
        before = client.get(f"/api/images/{image_id}/thumbnail")
        assert before.status_code == 200

        sign_in(client, users["student"])
        second = upload(next_time, [("IMG.0001.jpg", "blue"), ("IMG.0002.jpg", "green")])
        assert second.status_code == 201, second.get_json()
        with SessionLocal() as db:
            pending = db.query(Image).filter_by(session_id=second.get_json()["sessions"][0]["session_id"]).all()
            assert len(pending) == 2
            assert all(PENDING_REVIEW_TAG in image.tags for image in pending)
            assert len({image.preview_path for image in pending}) == 2
            pending_id = pending[0].id

        with client.session_transaction() as session:
            session.clear()
        assert client.get(f"/api/images/{pending_id}/thumbnail").status_code == 404
        assert client.get(f"/api/images/{image_id}/thumbnail").data == before.data
    finally:
        with SessionLocal() as db:
            session = db.query(ObservingSession).filter_by(night_of=next_night).first()
            if session:
                db.query(Image).filter_by(session_id=session.id).delete()
                db.delete(session)
                db.commit()


def test_admin_upload_rejects_non_jpeg_images(client, users, capture_time):
    sign_in(client, users["admin"])
    png_data = io.BytesIO()
    PILImage.new("RGB", (32, 18)).save(png_data, "PNG")

    response = client.post(
        f"{URL}/admin-upload",
        data={
            "images": (io.BytesIO(png_data.getvalue()), "image.png"),
            "fallback_captured_at": capture_time.isoformat(),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "JPG/JPEG" in response.get_json()["error"]

    disguised_png = client.post(
        f"{URL}/admin-upload",
        data={
            "images": (io.BytesIO(png_data.getvalue()), "image.jpg"),
            "fallback_captured_at": capture_time.isoformat(),
        },
        content_type="multipart/form-data",
    )
    assert disguised_png.status_code == 400
    assert "JPG/JPEG" in disguised_png.get_json()["error"]


def test_admin_zip_rejects_png_images(client, users, capture_time):
    sign_in(client, users["admin"])
    png_data = io.BytesIO()
    PILImage.new("RGB", (32, 18)).save(png_data, "PNG")
    archive_data = io.BytesIO()
    with zipfile.ZipFile(archive_data, "w") as archive:
        archive.writestr("image.png", png_data.getvalue())

    response = client.post(
        f"{URL}/admin-upload",
        data={"archive": (io.BytesIO(archive_data.getvalue()), "images.zip")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "only contain JPG/JPEG" in response.get_json()["error"]


def test_admin_image_upload_requires_fallback_without_exif(client, users, upload_storage, capture_time):
    sign_in(client, users["admin"])
    image_data = io.BytesIO()
    PILImage.new("RGB", (32, 18)).save(image_data, "JPEG")

    missing_fallback = client.post(
        f"{URL}/admin-upload",
        data={"images": (io.BytesIO(image_data.getvalue()), "individual.jpg")},
        content_type="multipart/form-data",
    )
    assert missing_fallback.status_code == 400
    assert "fallback date and time" in missing_fallback.get_json()["error"]

    response = client.post(
        f"{URL}/admin-upload",
        data={
            "images": (io.BytesIO(image_data.getvalue()), "individual.jpg"),
            "fallback_captured_at": capture_time.isoformat(),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["images_added"] == 1
    assert response.get_json()["low_resolution_images"] == ["individual.jpg"]


def test_admin_image_upload_uses_exif_capture_time(client, users, upload_storage, capture_time):
    sign_in(client, users["admin"])
    image_data = io.BytesIO()
    exif = PILImage.Exif()
    exif[36867] = capture_time.astimezone(storage.TZ).strftime("%Y:%m:%d %H:%M:%S")
    PILImage.new("RGB", (32, 18)).save(image_data, "JPEG", exif=exif)

    response = client.post(
        f"{URL}/admin-upload",
        data={"images": (io.BytesIO(image_data.getvalue()), "exif-image.jpg")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 201, response.get_json()
    assert response.get_json()["images_added"] == 1
    assert response.get_json()["sessions"][0]["night_of"] == storage.night_of(capture_time).isoformat()


def test_contributor_zip_uses_exif_and_falls_back_to_zip_date():
    image = io.BytesIO()
    exif = PILImage.Exif()
    exif[36867] = "2023:01:02 22:30:00"
    exif[36881] = "+05:30"
    PILImage.new("RGB", (16, 9)).save(image, "JPEG", exif=exif)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(zipfile.ZipInfo("exif.jpg", (2020, 1, 2, 12, 0, 0)), image.getvalue())
        zf.writestr(zipfile.ZipInfo("no-exif.jpg", (2020, 1, 2, 12, 0, 0)), small_jpeg())
        zf.writestr("frame_1700000000_001.jpg", image.getvalue())
    archive.seek(0)
    with zipfile.ZipFile(archive) as zf:
        pictures = {name: captured for name, captured, _ in sessions.pictures_from_archive(
            zf, sessions.JPEG_EXTENSIONS, use_exif=True
        )}
        pi_pictures = {name: captured for name, captured, _ in sessions.pictures_from_archive(zf)}
    assert pictures["exif.jpg"] == datetime.fromisoformat("2023-01-02T22:30:00+05:30")
    assert pictures["no-exif.jpg"] == datetime(2020, 1, 2, 12, tzinfo=storage.TZ)
    assert pi_pictures["frame_1700000000_001.jpg"] == datetime.fromtimestamp(1700000000, timezone.utc)


def test_contributor_zip_upload_files_image_under_exif_night(client, users, upload_storage, capture_time):
    sign_in(client, users["student"])
    image = io.BytesIO()
    exif = PILImage.Exif()
    exif[36867] = capture_time.astimezone(storage.TZ).strftime("%Y:%m:%d %H:%M:%S")
    PILImage.new("RGB", (16, 9)).save(image, "JPEG", exif=exif)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(zipfile.ZipInfo("exif.jpg", (2020, 1, 2, 12, 0, 0)), image.getvalue())
    archive.seek(0)

    response = client.post(f"{URL}/admin-upload", data={"archive": (archive, "images.zip")})
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["sessions"][0]["night_of"] == storage.night_of(capture_time).isoformat()


def test_different_images_with_same_name_are_preserved_and_retries_deduplicated(
    client, users, upload_storage, capture_time
):
    sign_in(client, users["student"])

    def upload(color):
        image = io.BytesIO()
        PILImage.new("RGB", (32, 18), color).save(image, "JPEG")
        response = client.post(f"{URL}/admin-upload", data={
            "images": (io.BytesIO(image.getvalue()), "same.jpg"),
            "fallback_captured_at": capture_time.isoformat(),
        })
        assert response.status_code == 201, response.get_json()
        return response.get_json(), image.getvalue()

    first, red = upload("red")
    second, blue = upload("blue")
    retry, _ = upload("blue")
    assert [first["images_added"], second["images_added"], retry["images_added"]] == [1, 1, 0]

    def upload_batch():
        return client.post(f"{URL}/admin-upload", data={
            "images": [(io.BytesIO(red), "batch.jpg"), (io.BytesIO(blue), "batch.jpg")],
            "fallback_captured_at": capture_time.isoformat(),
        })

    batch = upload_batch()
    batch_retry = upload_batch()
    assert batch.status_code == batch_retry.status_code == 201
    assert [batch.get_json()["images_added"], batch_retry.get_json()["images_added"]] == [2, 0]
    archive_path = storage.session_zip(first["sessions"][0]["session_id"])
    with zipfile.ZipFile(archive_path) as archive:
        assert archive.read("same.jpg") == red
        assert archive.read("same-2.jpg") == blue
        assert archive.read("batch.jpg") == red
        assert archive.read("batch-2.jpg") == blue
        assert len(archive.namelist()) == 4


def test_archive_download_filters_deleted_and_pending_and_closes_snapshot(
    client, users, upload_storage, capture_time, monkeypatch
):
    archive = io.BytesIO()
    names = [f"frame_{int(capture_time.timestamp())}_{i:03}.jpg" for i in range(3)]
    with zipfile.ZipFile(archive, "w") as zf:
        for name in names:
            zf.writestr(name, small_jpeg())
    archive.seek(0)
    upload = client.post(
        f"{URL}/upload",
        data={"job_id": "1", "archive": (archive, "images.zip")},
        headers=PI,
    )
    assert upload.status_code == 201
    session_id = upload.get_json()["session_id"]
    with SessionLocal() as db:
        stored = {image.file_path.rsplit("/", 1)[-1]: image for image in
                  db.query(Image).filter_by(session_id=session_id).all()}
        stored[names[1]].tags = [PENDING_REVIEW_TAG]
        remaining_ids = [stored[names[0]].id, stored[names[1]].id]
        deleted_id = stored[names[2]].id
        db.commit()
    monkeypatch.setattr(images, "THUMBNAILS_DIR", upload_storage[1])
    sign_in(client, users["admin"])
    assert client.delete(f"/api/images/{deleted_id}").status_code == 204

    temporary_file = sessions.tempfile.TemporaryFile
    snapshots = []

    def tracked_snapshot(*args, **kwargs):
        file = temporary_file(*args, **kwargs)
        snapshots.append(file)
        return file

    monkeypatch.setattr(sessions.tempfile, "TemporaryFile", tracked_snapshot)
    for role, expected in (("admin", {names[0], names[1]}), ("student", {names[0]})):
        sign_in(client, users[role])
        response = client.get(f"{URL}/archives/{session_id}/download")
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.data)) as downloaded:
            assert set(downloaded.namelist()) == expected
        response.close()
        assert snapshots[-1].closed

    sign_in(client, users["admin"])
    assert client.delete("/api/images/bulk", json={"image_ids": remaining_ids}).status_code == 200
    assert all(item["id"] != session_id for item in client.get(f"{URL}/archives").get_json())
    assert client.get(f"{URL}/archives/{session_id}/download").status_code == 404
    assert snapshots[-1].closed


def test_archive_and_original_reads_wait_for_upload(
    client, users, upload_storage, capture_time, monkeypatch
):
    upload = client.post(
        f"{URL}/upload",
        data={"job_id": "1", "archive": (make_archive(capture_time), "images.zip")},
        headers=PI,
    )
    assert upload.status_code == 201
    session_id = upload.get_json()["session_id"]
    with SessionLocal() as db:
        image_id = db.query(Image).filter_by(session_id=session_id).one().id

    writing = Event()
    release = Event()
    archive_reading = Event()
    image_reading = Event()
    lock_archive = sessions.lock_session_archive

    def archive_lock(db, session_id, *, shared):
        if shared:
            archive_reading.set()
        return lock_archive(db, session_id, shared=shared)

    def image_lock(db, session_id, *, shared):
        image_reading.set()
        return lock_archive(db, session_id, shared=shared)

    monkeypatch.setattr(sessions, "lock_session_archive", archive_lock)
    monkeypatch.setattr(images, "lock_session_archive", image_lock)

    def picture_data():
        writing.set()
        assert release.wait(10)
        return small_jpeg()

    def download(path):
        with client.application.test_client() as other_client:
            sign_in(other_client, users["admin"])
            response = other_client.get(path)
            data = response.data
            response.close()
            return response.status_code, data

    with ThreadPoolExecutor(max_workers=3) as executor:
        writer = executor.submit(
            sessions.store_night_pictures,
            [("new.jpg", capture_time, picture_data)],
            source_name="admin-upload",
        )
        try:
            assert writing.wait(5)
            archive_reader = executor.submit(download, f"{URL}/archives/{session_id}/download")
            image_reader = executor.submit(download, f"/api/images/{image_id}/original")
            assert archive_reading.wait(5)
            assert image_reading.wait(5)
            with pytest.raises(TimeoutError):
                archive_reader.result(timeout=0.2)
            with pytest.raises(TimeoutError):
                image_reader.result(timeout=0.2)
        finally:
            release.set()
        assert writer.result(timeout=10)["images_added"] == 1
        status, archive_data = archive_reader.result(timeout=10)
        assert status == 200
        with zipfile.ZipFile(io.BytesIO(archive_data)) as downloaded:
            assert "new.jpg" in downloaded.namelist()
        assert image_reader.result(timeout=10)[0] == 200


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


def test_student_can_download_session_archive(client, job, users, upload_storage, capture_time):
    upload = client.post(
        f"{URL}/upload",
        data={
            "job_id": str(job["id"]),
            "archive": (make_archive(capture_time), "images.zip"),
        },
        headers=PI,
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201

    with SessionLocal() as db:
        db.get(SessionJob, job["id"]).status = "completed"
        db.commit()

    sign_in(client, users["student"])

    response = client.get(f"{URL}/{job['id']}/download")

    assert response.status_code == 200
    assert response.mimetype == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
        assert archive.namelist()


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


def test_exif_date_taken_beats_last_edited_date(client, users, upload_storage, capture_time):
    """Cameras put "date taken" in the Exif sub-block; the main block's DateTime is the last edit."""
    sign_in(client, users["admin"])
    exif = PILImage.Exif()
    exif[306] = (capture_time + timedelta(days=3)).astimezone(storage.TZ).strftime("%Y:%m:%d %H:%M:%S")
    exif.get_ifd(0x8769)[36867] = capture_time.astimezone(storage.TZ).strftime("%Y:%m:%d %H:%M:%S")
    image = io.BytesIO()
    PILImage.new("RGB", (16, 9)).save(image, "JPEG", exif=exif)

    response = client.post(f"{URL}/admin-upload", data={"images": (io.BytesIO(image.getvalue()), "edited.jpg")})
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["sessions"][0]["night_of"] == storage.night_of(capture_time).isoformat()
