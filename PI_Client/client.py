"""Runs on the Observatory Pi (see README.md for running it as a service).
Asks the server for a job, takes the pictures, then uploads them as one zip plus thumbnails.
"""

import os
import shutil
import sys
import time
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image

from scripts.compress import package_session

SERVER_URL = os.environ.get("OBSERVATORY_SERVER", "http://192.168.1.50:5000")
JOBS_URL = f"{SERVER_URL}/api/sessions/jobs"
DEVICE_ID = "observatory_pi_1"
IDLE_POLL_SECONDS = 60

# Same value as PI_API_KEY in the server's backend/.env. The server refuses the Pi's requests without it.
PI_API_KEY = os.environ.get("PI_API_KEY")
server = requests.Session()  # every request to the server goes through this, so they all carry the key
server.headers["Authorization"] = f"Bearer {PI_API_KEY}"

LOCAL_STAGING_DIR = Path(os.environ.get("OBSERVATORY_STAGING", "/home/pi/observatory_staging")) / "current_session"
# Jobs whose upload failed wait here (one job_<id> folder each) until they're sent, so the next job can't delete them
SAVED_DIR = LOCAL_STAGING_DIR.parent / "failed_uploads"

UPLOAD_TRIES = 3  # if the network or server has trouble right after a job
UPLOAD_RETRY_WAIT_SECONDS = 120
UPLOAD_TIMEOUT_SECONDS = 900  # give up if the upload stalls this long, or the server takes this long to answer
SAVED_RETRY_SECONDS = 3600  # while idle, try the saved jobs again once an hour


def capture_photos(duration, interval):
    """Simulates or executes camera capture, saving raw frames locally."""
    shutil.rmtree(LOCAL_STAGING_DIR, ignore_errors=True)  # leftovers from a failed job
    LOCAL_STAGING_DIR.mkdir(parents=True)

    print(f"Starting session capture: duration={duration}s, interval={interval}s")

    start_time = time.time()
    frame_count = 0
    while time.time() - start_time < duration:
        frame_count += 1
        # The server reads the capture time from this name: frame_<unix time>_<n>.jpg
        frame_path = LOCAL_STAGING_DIR / f"frame_{int(time.time())}_{frame_count:03d}.jpg"

        # --- CAMERA CAPTURE GOES HERE ---
        mock_img = Image.new("RGB", (3840, 2160), color=(20, 20, 40))
        mock_img.save(frame_path, "JPEG")
        # ---------------------------------

        print(f"Captured frame {frame_count} -> {frame_path.name}")
        time.sleep(max(0, min(interval, duration - (time.time() - start_time))))

    print("Session capture completed.")
    return frame_count


def acknowledge(job_id, status):
    """Tell the server the job is 'running', 'completed', or 'error'."""
    try:
        server.post(f"{JOBS_URL}/{job_id}/ack", json={"status": status}, timeout=10).raise_for_status()
    except requests.RequestException as e:
        print(f"Couldn't mark job {job_id} as {status}: {e}")


def upload_session(job_id, zip_path, thumbnail_files, tries=UPLOAD_TRIES):
    """Upload a finished job: the zip of pictures plus one thumbnail per picture.
    Tries again on network trouble or a server error. Sending the same pictures twice is safe,
    because the server skips pictures it already has."""
    for attempt in range(1, tries + 1):
        response = None
        with ExitStack() as stack:
            files = [("archive", (zip_path.name, stack.enter_context(open(zip_path, "rb")), "application/zip"))]
            for t_path in thumbnail_files:
                files.append(("thumbnails", (t_path.name, stack.enter_context(open(t_path, "rb")), "image/jpeg")))

            try:
                print(f"Uploading job {job_id} ({len(thumbnail_files)} pictures), try {attempt} of {tries}...")
                response = server.post(
                    f"{JOBS_URL}/upload", data={"job_id": job_id}, files=files, timeout=UPLOAD_TIMEOUT_SECONDS
                )
            except requests.exceptions.RequestException as e:
                print(f"Network error during upload: {e}")

        if response is not None:
            if response.status_code == 201:
                print("Session successfully uploaded and registered!")
                return True
            print(f"Server rejected upload: {response.status_code} - {response.text}")
            if response.status_code < 500:
                return False  # something wrong with the upload itself; sending it again won't help
        if attempt < tries:
            time.sleep(UPLOAD_RETRY_WAIT_SECONDS)
    return False


def save_for_later(job_id):
    """Move a failed job's pictures into SAVED_DIR, where the next job won't delete them."""
    (LOCAL_STAGING_DIR.parent / f"job_{job_id}.zip").unlink(missing_ok=True)  # rebuilt when it's sent again
    if not any(LOCAL_STAGING_DIR.glob("*.jpg")):
        return  # nothing was captured
    folder = SAVED_DIR / f"job_{job_id}"
    SAVED_DIR.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(folder, ignore_errors=True)
    shutil.move(LOCAL_STAGING_DIR, folder)
    print(f"Saved job {job_id}'s pictures in {folder}. They'll be uploaded again later.")


def upload_saved_jobs():
    """Try once more to send each job whose upload failed before (e.g. the network was down that morning)."""
    for folder in sorted(SAVED_DIR.glob("job_*")):
        try:
            job_id = int(folder.name.removeprefix("job_"))
            zip_path, thumbnail_files = package_session(job_id, folder)
        except Exception as e:
            print(f"Couldn't get {folder} ready to upload: {e}")
            continue
        try:
            if upload_session(job_id, zip_path, thumbnail_files, tries=1):
                acknowledge(job_id, "completed")
                shutil.rmtree(folder, ignore_errors=True)
        finally:
            zip_path.unlink(missing_ok=True)


def execute_imaging_session(job):
    """Run one job from start to finish and report how it went."""
    job_id = job["id"]
    print(f"Starting job {job_id}...")
    acknowledge(job_id, "running")

    try:
        capture_photos(job["duration_seconds"], job["interval_seconds"])
        zip_path, thumbnail_files = package_session(job_id, LOCAL_STAGING_DIR)
        uploaded = upload_session(job_id, zip_path, thumbnail_files)
    except Exception as e:  # camera or disk trouble: report it instead of crashing the service
        print(f"Job {job_id} failed: {e}")
        uploaded = False

    acknowledge(job_id, "completed" if uploaded else "error")
    if uploaded:
        shutil.rmtree(LOCAL_STAGING_DIR, ignore_errors=True)
        zip_path.unlink(missing_ok=True)
    else:
        save_for_later(job_id)


def main():
    if not PI_API_KEY:
        sys.exit("PI_API_KEY isn't set. Add it to the service's Environment= lines (see README.md).")
    print(f"Raspberry Pi worker started. Polling server at {SERVER_URL}...")
    last_saved_try = 0.0

    while True:
        sleep_time = IDLE_POLL_SECONDS
        try:
            response = server.get(f"{JOBS_URL}/next-pending", timeout=10)
            response.raise_for_status()
            data = response.json()

            if data.get("status") != "idle" and "id" in data:
                execute_imaging_session(data)
                continue

            seconds_until_job = None
            next_scheduled_str = data.get("next_scheduled_for")
            if next_scheduled_str:
                next_dt = datetime.fromisoformat(next_scheduled_str.replace("Z", "+00:00"))
                seconds_until_job = (next_dt - datetime.now(timezone.utc)).total_seconds()
                sleep_time = max(1, min(seconds_until_job, IDLE_POLL_SECONDS))
                print(f"Next job in {int(seconds_until_job)}s. Sleeping for {int(sleep_time)}s...")

            # Idle: send any saved jobs, unless the next job starts within 15 minutes
            if time.time() - last_saved_try >= SAVED_RETRY_SECONDS and (seconds_until_job is None or seconds_until_job > 900):
                last_saved_try = time.time()
                upload_saved_jobs()

        except (requests.RequestException, ValueError) as e:
            print(f"Polling error: {e}")

        time.sleep(sleep_time)


if __name__ == "__main__":
    main()
