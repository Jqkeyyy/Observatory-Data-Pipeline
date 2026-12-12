"""Flask API for the observatory pipeline.

Run from backend\\:  python server.py   ->  http://127.0.0.1:5000

The routes live in:
    routes/images.py     browsing and editing the picture archive
    routes/sessions.py   capture jobs for the Pi, and the Pi's own routes
    auth.py              Google sign-in and user management
"""

import os

from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.exceptions import HTTPException

from auth import init_auth
from db.session import SessionLocal
from rate_limits import limiter
from routes.images import images_bp
from routes.sessions import sessions_bp

app = Flask(__name__)
app.config.update(
    RATELIMIT_STORAGE_URI=os.environ.get("RATELIMIT_STORAGE_URI", "memory://"),
    RATELIMIT_DEFAULT="300 per minute",
    RATELIMIT_APPLICATION="30000 per hour",
    RATELIMIT_HEADERS_ENABLED=True,
)
# The Pi uploads one preview file per picture, and Flask refuses more than 1,000 files in one request by default.
# 12 hours at one picture every 30 seconds is 1,440 pictures, so leave plenty of room.
app.config["MAX_FORM_PARTS"] = 10_000
CORS(app, origins=["http://localhost:5173"], expose_headers=["X-Total-Count"])  # Vite dev server
limiter.init_app(app)
init_auth(app)  # Google sign-in + /api/auth/* and /api/users routes
app.register_blueprint(images_bp)
app.register_blueprint(sessions_bp)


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
