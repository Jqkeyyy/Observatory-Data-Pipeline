"""Shared test setup. Tests make their own rows (far in the future, so they can't clash with real data)
and delete them after."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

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
    """One night with 5 images, the first one tagged "moon". Gives the night as "2200-03-14"."""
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
                title="Andromeda Galaxy" if i == 0 else None,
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
