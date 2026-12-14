# Observatory Image Pipeline: IT Handoff

December 9, 2026  ·  Jake Sass

## Why it isn't on a campus server yet

The plan was always to host the system on a campus server. We asked IT about campus hosting early in the semester, but the request was still under review when the December 9 deadline arrived. To deliver on time, the finished system runs on a temporary cloud host for the demo.

Moving it to campus takes the steps below. There are no real pictures yet, so the campus install starts with an empty database and nothing needs to be migrated.

## What the system is

A Raspberry Pi at the observatory takes pictures on a schedule that faculty set and uploads them to the server. The server stores them by observing night, and a website lets faculty and students browse, search and tag them. The code is at `Jqkeyyy/observatory-data-pipeline`; deploy the `main` branch.

| Part | What it is |
| --- | --- |
| Capture | Python client on a Raspberry Pi with a webcam (`PI_Client/`) |
| API | Python 3.11 Flask app, run with gunicorn (`backend/`) |
| Database | PostgreSQL 17 |
| Pictures | Stored on the server disk in `backend/data/` |
| Website | React app built into static files and served by nginx (`frontend/`) |
| Sign-in | Google sign-in |

## What we need from IT

1. A Linux server or VM with 2 vCPU, 4 GB RAM and a 20 GB disk, plus storage for pictures at `backend/data/`. Plan on about 1 GB per observing night at the default capture rate (an estimate until the real camera is in).
2. A campus hostname and TLS certificate. The steps below call it `<hostname>`.
3. Firewall rules: inbound 443 (and 80, to redirect) from the campus network, and outbound HTTPS from the server to Google for sign-in. Ports 5000 (API) and 5432 (Postgres) stay local.
4. The Pi registered on the campus network at the observatory, with outbound HTTPS to `<hostname>`.
5. Nightly backups of the database and `backend/data/`, taken together.

## How to set it up

### 1. Install packages and create the database

Install git, Python 3.11, PostgreSQL 17, Redis, nginx and Node.js LTS, and create an `observatory` service account. Keep Redis accessible only locally and start its service. Then:

```bash
sudo -u postgres psql -c "CREATE USER observatory WITH PASSWORD '<db password>';"
sudo -u postgres psql -c "CREATE DATABASE observatory OWNER observatory;"

```

### 2. Install the API

Run these as the `observatory` user:

```bash
git clone https://github.com/Jqkeyyy/observatory-data-pipeline.git /opt/observatory
cd /opt/observatory/backend
python3.11 -m venv venv
venv/bin/pip install -r requirements.txt gunicorn

```

Create `backend/.env` with the settings below, `chmod 600` it, then create the tables:

```bash
venv/bin/python -m alembic upgrade head

```

Don't run `dev.py` or `scripts/setup_db.py` on the server. They're for developer laptops and load sample pictures.

### 3. Run the API as a service

Save as `/etc/systemd/system/observatory-api.service`, then run `systemctl enable --now observatory-api`:

```ini
[Unit]
Description=Observatory image pipeline API
Requires=redis-server.service
After=network.target postgresql.service redis-server.service
 
[Service]
User=observatory
WorkingDirectory=/opt/observatory/backend
ExecStart=/opt/observatory/backend/venv/bin/gunicorn --workers 3 --bind 127.0.0.1:5000 --timeout 900 server:app
Restart=always
 
[Install]
WantedBy=multi-user.target

```

The 900-second timeout is there because the Pi's nightly uploads are large and can take minutes to process.

### 4. Build the website

```bash
cd /opt/observatory/frontend
npm ci
npm run build

```

### 5. Set up nginx

The website and the API must be on the same hostname, or sign-in breaks:

```nginx
server {
    listen 80;
    server_name <hostname>;
    return 301 https://$host$request_uri;
}
 
server {
    listen 443 ssl;
    server_name <hostname>;
    ssl_certificate     /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
 
    root /opt/observatory/frontend/dist;
    index index.html;
 
    location /api/ {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 5G;
        proxy_read_timeout 900s;
    }

    location = /api/sessions/jobs/admin-upload {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 2500m;
        proxy_read_timeout 900s;
    }
}

```

The app applies the exact 2.5 GB request limit, including multipart overhead,
to student/admin uploads. The slightly higher nginx limit lets the app report
the error; Pi uploads keep the existing 5G nginx allowance. `TRUST_PROXY=1` is safe only when
clients cannot access Flask directly and nginx replaces, rather than appends to,
the forwarded IP header as shown. If another proxy precedes nginx, configure and
secure its real-IP handling separately. The rate limits do not cover public reads
or provide network-level DDoS protection; use appropriate upstream protection.

### 6. Set up the Pi

Copy `PI_Client/client.py` and `PI_Client/scripts/` to `/home/pi/observatory/`, run `pip install requests pillow`, and save this as `/etc/systemd/system/observatory-client.service`:

```ini
[Unit]
Description=Observatory Pi Camera Client Service
After=network.target
 
[Service]
ExecStart=/usr/bin/python3 /home/pi/observatory/client.py
Environment=OBSERVATORY_SERVER=https://<hostname>
Environment=PI_API_KEY=<same value as the server>
Restart=always
User=pi
 
[Install]
WantedBy=multi-user.target

```

Then run `sudo systemctl enable --now observatory-client.service`.

### 7. Check it works

1. `curl https://<hostname>/api/health` returns `{"status": "ok"}`.
2. Open `https://<hostname>` and sign in with an account listed in `ADMIN_EMAILS`. The Admin page should show.
3. Create a short capture session on the Admin page and confirm the pictures show up on the Search page.

## Settings for backend/.env

Generate fresh secrets rather than reusing the team's development values. The Google client ID and secret will be sent separately.

| Setting | Value |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://observatory:<db password>@localhost:5432/observatory` |
| `SECRET_KEY` | Random: `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `PI_API_KEY` | Random, made the same way. The Pi gets the same value. |
| `GOOGLE_CLIENT_ID` | From the Google sign-in client |
| `GOOGLE_CLIENT_SECRET` | From the Google sign-in client |
| `OAUTH_REDIRECT_URI` | `https://<hostname>/api/auth/callback` |
| `SESSION_COOKIE_SECURE` | `1` |
| `RATELIMIT_STORAGE_URI` | `redis://127.0.0.1:6379/0` (shared across all Flask workers) |
| `TRUST_PROXY` | `1` only with the trusted nginx setup above |
| `ADMIN_EMAILS` | Faculty emails, comma-separated (for example Dr. Nine). These accounts are always admins. |
| `ALLOWED_EMAIL_DOMAINS` | Optional, e.g. `uww.edu` to only allow campus accounts |

In the Google Cloud Console, add `https://<hostname>/api/auth/callback` as a redirect URI on the sign-in client. The app is in Testing mode, so either publish it or add each user as a test user.

## Good to know

* The camera step is still a placeholder. No camera could be set up at the observatory this semester, so `PI_Client/client.py` saves blank test frames at the line marked `# --- CAMERA CAPTURE GOES HERE ---`. Everything else on the Pi works.
* Back up the database and the picture folder together. Each picture's database row points to a file in `backend/data/`. Don't delete files there by hand.
* Admins: accounts in `ADMIN_EMAILS` are permanent admins. They can promote other people on the Admin page. Other new accounts start as users.
* If the server is down, the Pi keeps its pictures and retries about once an hour, so nothing is lost.

## Contacts

| Name | Area |
| --- | --- |
| Jake Sass (sassjw17@uww.edu) | Backend API, database, Google sign-in |
| Caleb Ellefson (ellefsoncr16@uww.edu) | Raspberry Pi and capture hardware |