"""Where pictures live on disk, plus the helpers the API and the scripts share.

backend/data/
    images/       the team's sample pictures (the only part of data/ kept in git)
    sessions/     session_<id>.zip: every full-size picture from one observing night
    thumbnails/   960x540 previews the website shows
"""

import io
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from sqlalchemy import text

# NASA originals can exceed Pillow's default pixel-count guard. These files are
# trusted, downloaded locally, and validated before being stored in the archive.
PILImage.MAX_IMAGE_PIXELS = None

DATA_DIR = Path(__file__).resolve().parent / "data"
SAMPLE_DIR = DATA_DIR / "images"
SESSIONS_DIR = DATA_DIR / "sessions"
THUMBNAILS_DIR = DATA_DIR / "thumbnails"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
THUMBNAILS_DIR.mkdir(parents=True, exist_ok=True)

TZ = ZoneInfo("America/Chicago")  # observatory time
THUMB_SIZE = (960, 540)


def session_zip(session_id):
    """The zip holding every full-size picture from one ObservingSession."""
    return SESSIONS_DIR / f"session_{session_id}.zip"


def lock_session_archive(db, session_id, *, shared):
    function = "pg_advisory_xact_lock_shared" if shared else "pg_advisory_xact_lock"
    db.execute(text(f"SELECT {function}(hashtext('session_archive'), :session_id)").bindparams(session_id=session_id))


def night_of(captured):
    """Pictures taken after midnight count as the night before."""
    return (captured.astimezone(TZ) - timedelta(hours=12)).date()


def save_thumbnail(name, picture):
    """Save a 960x540 preview of a picture (a file path or its bytes) as thumb_<name>.jpg.
    Returns the thumbnail's file name, or None if the picture can't be opened."""
    thumb_name = f"thumb_{Path(name).stem}.jpg"
    if isinstance(picture, bytes):
        picture = io.BytesIO(picture)
    try:
        with PILImage.open(picture) as img:
            img.thumbnail(THUMB_SIZE)  # keeps the picture's shape, unlike resize()
            img.convert("RGB").save(THUMBNAILS_DIR / thumb_name, "JPEG", quality=85)
    except (UnidentifiedImageError, OSError):
        return None
    return thumb_name
