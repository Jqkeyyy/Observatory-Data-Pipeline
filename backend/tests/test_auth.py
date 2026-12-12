"""Who's allowed to call which route: anyone, signed-in students, admins, or only the Pi (PI_API_KEY)."""

import io
import zipfile
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from PIL import Image as PILImage

from db.models import Image, ObservingSession, SessionJob, Target, User
from db.session import SessionLocal
from storage import THUMBNAILS_DIR, session_zip

PI_KEY = "test-pi-key"
PI = {"Authorization": f"Bearer {PI_KEY}"}


@pytest.fixture(autouse=True)
def pi_key(monkeypatch):
    monkeypatch.setenv("PI_API_KEY", PI_KEY)


def sign_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def far_future_night():
    return date(2200, 1, 1) + timedelta(days=uuid4().int % 30000)


@pytest.fixture
def users():
    """A student and an admin."""
    with SessionLocal() as db:
        student = User(email=f"student-{uuid4().hex}@test.edu", name="Student", role="user")
        admin = User(email=f"admin-{uuid4().hex}@test.edu", name="Admin", role="admin")
        db.add_all([student, admin])
        db.commit()
        ids = {"student": student.id, "admin": admin.id}
    yield ids
    with SessionLocal() as db:
        for user_id in ids.values():
            if user := db.get(User, user_id):
                db.delete(user)
        db.commit()


@pytest.fixture
def cleanup_jobs():
    job_ids = []
    yield job_ids
    with SessionLocal() as db:
        for job_id in job_ids:
            if job := db.get(SessionJob, job_id):
                db.delete(job)
        db.commit()


def job_payload(**extra):
    when = datetime.combine(far_future_night(), datetime.min.time(), timezone.utc)
    return {"duration_seconds": 60, "scheduled_for": when.isoformat(), **extra}


# ---------- the Pi's routes ----------

@pytest.mark.parametrize("method, path", [
    ("get", "/api/sessions/jobs/next-pending"),
    ("post", "/api/sessions/jobs/999999999/ack"),
    ("post", "/api/sessions/jobs/upload"),
])
def test_pi_routes_need_the_key(client, method, path):
    assert getattr(client, method)(path).status_code == 401
    wrong = {"Authorization": "Bearer not-the-key"}
    assert getattr(client, method)(path, headers=wrong).status_code == 401


def test_pi_routes_off_without_a_key_on_the_server(client, monkeypatch):
    monkeypatch.delenv("PI_API_KEY")
    assert client.get("/api/sessions/jobs/next-pending", headers=PI).status_code == 503


def test_signed_in_admin_still_isnt_the_pi(client, users):
    sign_in(client, users["admin"])
    assert client.get("/api/sessions/jobs/next-pending").status_code == 401


def test_pi_with_key_can_poll_ack_and_upload(client, users, cleanup_jobs):
    sign_in(client, users["admin"])
    job = client.post("/api/sessions/jobs", json=job_payload()).get_json()
    cleanup_jobs.append(job["id"])

    assert client.get("/api/sessions/jobs/next-pending", headers=PI).status_code == 200
    ack = client.post(f"/api/sessions/jobs/{job['id']}/ack", json={"status": "running"}, headers=PI)
    assert ack.status_code == 200 and ack.get_json()["status"] == "running"

    # A zip with one tiny picture, named the way the Pi names them
    night = far_future_night()
    taken = int(datetime(night.year, night.month, night.day, 4, tzinfo=timezone.utc).timestamp())
    picture = io.BytesIO()
    PILImage.new("RGB", (32, 18)).save(picture, "JPEG")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"frame_{taken}_001.jpg", picture.getvalue())
    archive.seek(0)

    upload = client.post(
        "/api/sessions/jobs/upload",
        data={"job_id": str(job["id"]), "archive": (archive, "job.zip")},
        headers=PI,
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201, upload.get_json()
    body = upload.get_json()
    assert body["images_added"] == 1

    with SessionLocal() as db:
        img = db.query(Image).filter_by(session_id=body["session_id"]).one()
        thumb = THUMBNAILS_DIR / img.preview_path
        assert thumb.exists()
        db.delete(img)
        db.delete(db.get(ObservingSession, body["session_id"]))
        db.commit()
    thumb.unlink()
    session_zip(body["session_id"]).unlink()


# ---------- capture jobs ----------

def test_job_list_needs_sign_in(client, users):
    assert client.get("/api/sessions/jobs").status_code == 401
    sign_in(client, users["student"])
    assert client.get("/api/sessions/jobs").status_code == 200
    assert client.get("/api/sessions/jobs?status=nonsense").status_code == 400


def test_only_admins_create_jobs(client, users, cleanup_jobs):
    assert client.post("/api/sessions/jobs", json=job_payload()).status_code == 401

    sign_in(client, users["student"])
    assert client.post("/api/sessions/jobs", json=job_payload()).status_code == 403
    assert client.post("/api/sessions/jobs", json=job_payload(interval_seconds=30)).status_code == 403

    sign_in(client, users["admin"])
    booked = client.post("/api/sessions/jobs", json=job_payload())
    assert booked.status_code == 201
    cleanup_jobs.append(booked.get_json()["id"])
    assert booked.get_json()["interval_seconds"] == 60  # the default when no interval is sent

    sign_in(client, users["student"])
    assert client.delete(f"/api/sessions/jobs/{booked.get_json()['id']}").status_code == 403


def test_admin_picks_interval_and_cancels(client, users, cleanup_jobs):
    sign_in(client, users["admin"])
    booked = client.post("/api/sessions/jobs", json=job_payload(interval_seconds=30))
    assert booked.status_code == 201
    cleanup_jobs.append(booked.get_json()["id"])
    assert client.delete(f"/api/sessions/jobs/{booked.get_json()['id']}").status_code == 200


# ---------- editing images ----------

@pytest.fixture
def image_id(night_of_images):
    with SessionLocal() as db:
        return db.query(Image).join(Image.session).filter(
            ObservingSession.night_of == date.fromisoformat(night_of_images), Image.tags.contains(["moon"])
        ).one().id


def test_editing_images_needs_sign_in(client, image_id):
    assert client.patch(f"/api/images/{image_id}", json={"tags": ["moon", "clouds"]}).status_code == 401
    assert client.patch(f"/api/images/{image_id}", json={"title": "New title"}).status_code == 401


def test_student_cannot_edit_image_title_or_tags(client, users, image_id):
    sign_in(client, users["student"])
    assert client.patch(f"/api/images/{image_id}", json={"title": "A clearer title"}).status_code == 403
    assert client.patch(f"/api/images/{image_id}", json={"tags": ["moon", "clouds"]}).status_code == 403
    assert client.patch(f"/api/images/{image_id}", json={"title": "A title", "tags": []}).status_code == 403
    assert client.patch(f"/api/images/{image_id}", json={"sharpness": 0.5}).status_code == 403


def test_only_admins_can_bulk_add_tags(client, users, night_of_images):
    night = date.fromisoformat(night_of_images)
    with SessionLocal() as db:
        image_ids = [
            image.id
            for image in db.query(Image)
            .join(Image.session)
            .filter(ObservingSession.night_of == night)
            .order_by(Image.id)
            .limit(2)
        ]

    assert len(image_ids) == 2
    payload = {"image_ids": image_ids, "add_tags": ["Featured"]}
    assert client.patch("/api/images/bulk", json=payload).status_code == 401
    sign_in(client, users["student"])
    assert client.patch("/api/images/bulk", json=payload).status_code == 403

    sign_in(client, users["admin"])
    response = client.patch("/api/images/bulk", json=payload)
    assert response.status_code == 200
    assert response.get_json()["updated_ids"] == image_ids
    with SessionLocal() as db:
        assert all("featured" in db.get(Image, image_id).tags for image_id in image_ids)


def test_admin_bulk_delete_validates_all_images_before_deleting(client, users, night_of_images):
    night = date.fromisoformat(night_of_images)
    with SessionLocal() as db:
        image_ids = [
            image.id
            for image in db.query(Image)
            .join(Image.session)
            .filter(ObservingSession.night_of == night)
            .order_by(Image.id)
            .limit(2)
        ]

    assert len(image_ids) == 2
    sign_in(client, users["student"])
    assert client.delete("/api/images/bulk", json={"image_ids": image_ids}).status_code == 403

    sign_in(client, users["admin"])
    missing_response = client.delete(
        "/api/images/bulk",
        json={"image_ids": [image_ids[0], 2_000_000_000]},
    )
    assert missing_response.status_code == 404
    with SessionLocal() as db:
        assert all(db.get(Image, image_id) is not None for image_id in image_ids)

    response = client.delete("/api/images/bulk", json={"image_ids": image_ids})
    assert response.status_code == 200
    assert response.get_json()["deleted_ids"] == image_ids
    with SessionLocal() as db:
        assert all(db.get(Image, image_id) is None for image_id in image_ids)


def test_admin_can_remove_tags_and_edit_details(client, users, image_id):
    with SessionLocal() as db:
        if not db.query(Target).filter_by(name="Moon").first():
            db.add(Target(name="Moon", type="moon"))
            db.commit()
    sign_in(client, users["admin"])
    response = client.patch(
        f"/api/images/{image_id}",
        json={"title": "Admin title", "tags": [], "sharpness": 0.5, "target": "moon"},
    )
    assert response.status_code == 200
    body = response.get_json()
    assert (
        body["title"] == "Admin title"
        and body["tags"] == []
        and body["sharpness"] == 0.5
        and body["target"] == "Moon"
    )


def test_only_admins_delete_images(client, users, image_id):
    thumb = THUMBNAILS_DIR / f"thumb_pytest_{uuid4().hex}.jpg"
    thumb.write_bytes(b"fake")
    with SessionLocal() as db:
        db.get(Image, image_id).preview_path = thumb.name
        db.commit()

    assert client.delete(f"/api/images/{image_id}").status_code == 401
    sign_in(client, users["student"])
    assert client.delete(f"/api/images/{image_id}").status_code == 403

    sign_in(client, users["admin"])
    assert client.delete(f"/api/images/{image_id}").status_code == 204
    assert client.get(f"/api/images/{image_id}").status_code == 404
    assert not thumb.exists()
    assert client.delete(f"/api/images/{image_id}").status_code == 404


# ---------- users ----------

def test_only_admins_manage_users(client, users):
    assert client.get("/api/users").status_code == 401
    sign_in(client, users["student"])
    assert client.get("/api/users").status_code == 403
    assert client.patch(f"/api/users/{users['admin']}", json={"role": "user"}).status_code == 403
    sign_in(client, users["admin"])
    assert client.get("/api/users").status_code == 200


def test_database_size_is_admin_only(client, users):
    endpoint = "/api/admin/database-size"
    assert client.get(endpoint).status_code == 401

    sign_in(client, users["student"])
    assert client.get(endpoint).status_code == 403

    sign_in(client, users["admin"])
    response = client.get(endpoint)
    assert response.status_code == 200
    assert response.get_json()["size_bytes"] > 0
