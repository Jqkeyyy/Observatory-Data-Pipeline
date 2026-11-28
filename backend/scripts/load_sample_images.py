"""Load the team's sample images: pack them into nightly session zips, make web previews,
and add them to the database.

Run from backend\\ (setup_db.py runs this for you):
    python scripts\\load_sample_images.py

The pictures live in backend\\data\\images (committed to the repo).
Each file name holds its capture time and target:  2026-10-05_2030_Moon_<nasa id>.jpg
On an empty database every teammate ends up with the same image and session IDs.
"""

import sys
import zipfile
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))  # so "from db..." works

from sqlalchemy import func, select  # noqa: E402

from db.models import Image, ObservingSession, Target  # noqa: E402
from db.session import SessionLocal  # noqa: E402
from storage import SAMPLE_DIR, THUMBNAILS_DIR, TZ, night_of, save_thumbnail, session_zip  # noqa: E402

TYPES = {"Moon": "moon", "Jupiter": "planet", "Saturn": "planet", "Mars": "planet", "Orion Nebula": "deep sky"}


def load():
    files = sorted(SAMPLE_DIR.glob("*.jpg"))
    if not files:
        sys.exit(f"No images in {SAMPLE_DIR}. Pull the latest main first.")

    nights = {}
    for f in files:
        day, hhmm, target_name, nasa_id = f.stem.split("_", 3)
        captured = datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H%M").replace(tzinfo=TZ)
        nights.setdefault(night_of(captured), []).append((f, captured, target_name.replace("-", " "), nasa_id))

    added = 0
    with SessionLocal() as db:
        for night, night_files in nights.items():
            # Let Postgres number the nights. Files are in time order, so an empty database
            # gives the same session IDs (and zip names) on every computer.
            observing_session = db.scalar(select(ObservingSession).where(ObservingSession.night_of == night))
            if not observing_session:
                observing_session = ObservingSession(night_of=night)
                db.add(observing_session)
                db.flush()

            with zipfile.ZipFile(session_zip(observing_session.id), "w", zipfile.ZIP_DEFLATED) as zf:
                for f, captured, target_name, nasa_id in night_files:
                    zf.write(f, arcname=f.name)

                    thumb_name = f"thumb_{f.stem}.jpg"
                    if not (THUMBNAILS_DIR / thumb_name).exists():
                        save_thumbnail(f.name, f)

                    file_path = f"images/{f.name}"
                    if db.scalar(select(Image.id).where(Image.file_path == file_path)):
                        continue  # already loaded
                    target = db.scalar(select(Target).where(Target.name == target_name))
                    db.add(Image(
                        session_id=observing_session.id,
                        file_path=file_path,
                        preview_path=thumb_name,
                        target=target or Target(name=target_name, type=TYPES.get(target_name)),
                        captured_at=captured,
                        width=3840,
                        height=2160,
                        file_size_bytes=f.stat().st_size,
                        meta={"source": "sample", "nasa_id": nasa_id},
                    ))
                    added += 1
            db.commit()

        total = db.scalar(select(func.count(Image.id)))
    print(f"Added {added} sample images ({total} images in the database).")


if __name__ == "__main__":
    load()
