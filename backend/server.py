"""Flask API for the observatory pipeline.

Run from backend\\:  python server.py   ->  http://127.0.0.1:5000

The routes live in:
    routes/images.py     browsing and editing the picture archive
    routes/sessions.py   capture jobs for the Pi, and the Pi's own routes
    auth.py              Google sign-in and user management
"""

import os

from flask import Flask, jsonify, request
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from auth import bp as auth_bp, init_auth
from db.session import SessionLocal
from rate_limit import limiter
from routes.images import images_bp
from routes.sessions import MAX_UPLOAD_BYTES, sessions_bp

app = Flask(__name__)
if os.environ.get("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)
app.config["RATELIMIT_STORAGE_URI"] = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
limiter.init_app(app)
if app.config["RATELIMIT_STORAGE_URI"] == "memory://":
    app.logger.warning("Rate limits use per-process memory; configure Redis for multi-worker deployments")

write_limit = limiter.shared_limit(
    "60 per minute",
    scope="writes",
    methods=["POST", "PUT", "PATCH", "DELETE"],
    exempt_when=lambda: request.endpoint in {"sessions.upload_observing_session", "sessions.acknowledge_job"},
    override_defaults=False,
)
for blueprint in (auth_bp, images_bp, sessions_bp):
    write_limit(blueprint)

# The Pi uploads one preview file per picture, and Flask refuses more than 1,000 files in one request by default.
# 12 hours at one picture every 30 seconds is 1,440 pictures, so leave plenty of room.
app.config["MAX_FORM_PARTS"] = 10_000
CORS(app, origins=["http://localhost:5173"], expose_headers=["X-Total-Count"])  # Vite dev server
init_auth(app)  # Google sign-in + /api/auth/* and /api/users routes
app.register_blueprint(images_bp)
app.register_blueprint(sessions_bp)


@app.before_request
def limit_contributor_upload():
    if request.endpoint == "sessions.upload_admin_images":
        request.max_content_length = MAX_UPLOAD_BYTES
        request.max_form_parts = 105


@app.get("/api/health")
def health():
    """Quick check that Flask is up and can reach Postgres."""
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return jsonify({"status": "ok"})


@app.errorhandler(HTTPException)
def json_error(e):
    """Every error comes back as {"error": "..."} JSON, never an HTML page.
    abort(400, "message") sends that message; a bare abort(404) sends "not found"."""
    custom = e.description != type(e).description
    return jsonify({"error": e.description if custom else e.name.lower()}), e.code


if __name__ == "__main__":
    app.run(port=5000, debug=True)
