"""Shared test setup. Tests make their own rows (far in the future, so they can't clash with real data)
and delete them after."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from storage import session_zip
from uuid import uuid4
import zipfile
import pytest

from db.models import Image, ObservingSession
from db.session import SessionLocal
from server import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def night_of_images():
    night = date(2200, 1, 1) + timedelta(days=uuid4().int % 30000)
    with SessionLocal() as db:
        observing_session = ObservingSession(night_of=night)
        db.add(observing_session)
        db.flush()
        start = datetime(night.year, night.month, night.day, 3, tzinfo=timezone.utc)
        for i in range(5):
            db.add(Image(
                session_id=observing_session.id,
                file_path=f"images/pytest_{uuid4().hex}.jpg",
                captured_at=start + timedelta(minutes=i),
                tags=["moon"] if i == 0 else [],
            ))
        db.commit()
        session_id = observing_session.id

    yield night.isoformat()

    with SessionLocal() as db:
        for img in db.query(Image).filter_by(session_id=session_id):
            db.delete(img)
        db.delete(db.get(ObservingSession, session_id))
        db.commit()


@pytest.fixture
def test_image():
    unique_id = uuid4().hex
    night = date(2099, 1, 1) + timedelta(days=uuid4().int % 36500)
    image_data = b"test image file"

    session_id = None
    image_id = None
    zip_path = None

    try:
        with SessionLocal() as db:
            session = ObservingSession(
                night_of=night,
                started_at=None,
                ended_at=None,
                notes="temporary integration test"
            )

            db.add(session)
            db.flush()
            session_id = session.id

            zip_path = session_zip(session_id)
            file_path = f"sessions/{zip_path.name}/pytest_{unique_id}.jpg"

            image = Image(
                session_id=session_id,
                target_id=None,
                file_path=file_path,
                preview_path=None,
                captured_at=datetime.now(timezone.utc),
                exposure_s=1.0,
                width=1,
                height=1,
                file_size_bytes=len(image_data),
                sharpness=None
            )

            db.add(image)
            db.commit()
            image_id = image.id

        zip_path.parent.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr(Path(file_path).name, image_data)

        yield {"id": image_id, "file_path": file_path}

    finally:
        with SessionLocal() as db:
            if image_id is not None:
                image = db.get(Image, image_id)
                if image is not None:
                    db.delete(image)

            if session_id is not None:
                session = db.get(ObservingSession, session_id)
                if session is not None:
                    db.delete(session)

            db.commit()

        if zip_path is not None and zip_path.exists():
            zip_path.unlink()
