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
import re
from datetime import datetime, timedelta
from pathlib import Path

from PIL import ExifTags

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))  # so "from db..." works

from sqlalchemy import func, select  # noqa: E402
from PIL import Image as PILImage  # noqa: E402

from db.models import Image, ObservingSession, Target  # noqa: E402
from db.session import SessionLocal  # noqa: E402
from storage import SAMPLE_DIR, THUMBNAILS_DIR, TZ, night_of, save_thumbnail, session_zip  # noqa: E402

TYPES = {"Moon": "moon", "Jupiter": "planet", "Saturn": "planet", "Mars": "planet", "Orion Nebula": "deep sky", "Unknown": "other"}


def metadata_capture_date(path: Path) -> datetime:
    """Use XMP DateCreated, EXIF capture time, then file modification time."""
    try:
        with PILImage.open(path) as image:
            info = getattr(image, "info", {})
            xmp = info.get("xmp")
            if xmp:
                xmp_text = xmp.decode("utf-8", errors="ignore")
                match = re.search(r'photoshop:DateCreated="([^"]+)"', xmp_text)
                if match:
                    raw = match.group(1).strip()
                    return datetime.strptime(raw[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)

            exif = image.getexif()
            named = {ExifTags.TAGS.get(key, key): value for key, value in exif.items()}
            for key in ("DateTimeOriginal", "DateTimeDigitized", "DateTime"):
                raw = named.get(key)
                if raw:
                    try:
                        return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S").replace(tzinfo=TZ)
                    except ValueError:
                        pass
    except (OSError, ValueError):
        pass
    return datetime.fromtimestamp(path.stat().st_mtime, tz=TZ)


def metadata_target(path: Path) -> str:
    try:
        with PILImage.open(path) as image:
            texts = []
            exif = image.getexif()
            texts.append(str(exif.get(270, "")))
            xmp = getattr(image, "info", {}).get("xmp")
            if xmp:
                texts.append(xmp.decode("utf-8", errors="ignore"))
            text = " ".join(texts).lower()

            for planet in ("jupiter", "saturn", "mars", "moon"):
                if planet in text:
                    return planet.title()
            if re.search(r"\borion\b|m42|orion nebula", text):
                return "Orion Nebula"
            if re.search(r"\bngc\s*\d+|\bgalaxy\b|galactic", text):
                return "Galaxy"
            if re.search(r"\bnb?\d+|\bnebula\b|star-forming region|hydrogen region", text):
                return "Nebula"
    except (OSError, ValueError):
        pass
    return "Unknown"


def normalize_sample_name(path: Path, sequence: int) -> tuple[Path, datetime, str, str]:
    """Rename an unstructured image to YYYY-MM-DD_HHMM_Target_NASA-ID.ext."""
    captured = metadata_capture_date(path)
    nasa_id = path.stem.replace("_", "-")
    target_name = metadata_target(path)

    if path.suffix.lower() == ".png":
        jpg_path = path.with_suffix(".jpg")
        with PILImage.open(path) as image:
            image.convert("RGB").save(jpg_path, "JPEG", quality=95)
        path.unlink()
        path = jpg_path

    new_name = f"{captured.strftime('%Y-%m-%d_%H%M')}_{target_name}_{nasa_id}.jpg"
    new_path = path.with_name(new_name)
    if new_path != path:
        if new_path.exists():
            new_path = path.with_name(f"{captured.strftime('%Y-%m-%d_%H%M')}_{target_name}_{nasa_id}-{sequence}.jpg")
        path.rename(new_path)
    return new_path, captured.replace(tzinfo=TZ), target_name, nasa_id


def load():
    files = sorted(set(SAMPLE_DIR.glob("*.jpg")) | set(SAMPLE_DIR.glob("*.jpeg")) | set(SAMPLE_DIR.glob("*.png")))
    if not files:
        sys.exit(f"No images in {SAMPLE_DIR}. Pull the latest main first.")

    normalized = []
    sequence = 0
    for path in files:
        try:
            day, hhmm, target_name, nasa_id = path.stem.split("_", 3)
            captured = datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H%M").replace(tzinfo=TZ)
            normalized.append((path, captured, target_name.replace("-", " "), nasa_id))
        except (ValueError, TypeError):
            path, captured, target_name, nasa_id = normalize_sample_name(path, sequence)
            print(f"Normalized {path.name} from metadata")
            normalized.append((path, captured, target_name, nasa_id))
            sequence += 1

    nights = {}
    for path, captured, target_name, nasa_id in normalized:
        nights.setdefault(night_of(captured), []).append((path, captured, target_name, nasa_id))

    added = 0
    with SessionLocal() as db:
        for night, night_files in nights.items():
            observing_session = db.scalar(select(ObservingSession).where(ObservingSession.night_of == night))
            if not observing_session:
                observing_session = ObservingSession(night_of=night)
                db.add(observing_session)
                db.flush()

            with zipfile.ZipFile(session_zip(observing_session.id), "w", zipfile.ZIP_DEFLATED) as zf:
                for path, captured, target_name, nasa_id in night_files:
                    zf.write(path, arcname=path.name)

                    thumb_name = f"thumb_{path.stem}.jpg"
                    if not (THUMBNAILS_DIR / thumb_name).exists():
                        save_thumbnail(path.name, path)

                    file_path = f"images/{path.name}"
                    if db.scalar(select(Image.id).where(Image.file_path == file_path)):
                        continue
                    target = db.scalar(select(Target).where(Target.name == target_name))
                    with PILImage.open(path) as pil_image:
                        width, height = pil_image.size
                    db.add(Image(
                        session_id=observing_session.id,
                        file_path=file_path,
                        preview_path=thumb_name,
                        target=target or Target(name=target_name, type=TYPES.get(target_name, "other")),
                        captured_at=captured,
                        width=width,
                        height=height,
                        file_size_bytes=path.stat().st_size,
                        meta={"source": "nasa-api", "nasa_id": nasa_id},
                    ))
                    added += 1
            db.commit()

        total = db.scalar(select(func.count(Image.id)))
    print(f"Added {added} sample images ({total} images in the database).")


if __name__ == "__main__":
    load()
