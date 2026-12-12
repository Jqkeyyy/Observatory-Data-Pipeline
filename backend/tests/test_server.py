
from sqlalchemy import text
from werkzeug.exceptions import BadRequest

from auth import oauth
from db.session import SessionLocal
from server import app, json_error


def test_health_status(client):
    response = client.get("/api/health")

    assert response.status_code == 200


def test_health_response(client):
    response = client.get("/api/health")

    assert response.is_json
    assert response.get_json() == {"status": "ok"}


def test_database_connection():
    with SessionLocal() as db:
        result = db.execute(text("SELECT 1"))

        assert result.scalar() == 1


def test_not_found(client):
    response = client.get("/api/nonexistent")

    assert response.status_code == 404
    assert response.is_json
    assert response.get_json() == {"error": "not found"}


def test_method_not_allowed(client):
    response = client.post("/api/health")

    assert response.status_code == 405
    assert response.is_json
    assert response.get_json() == {
        "error": "method not allowed"
    }


def test_custom_error():
    with app.app_context():
        response, status = json_error(
            BadRequest("Custom error message")
        )

        assert status == 400
        assert response.is_json
        assert response.get_json() == {
            "error": "Custom error message"
        }


def test_cors_origin(client):
    response = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"}
    )

    assert response.status_code == 200
    assert response.headers.get(
        "Access-Control-Allow-Origin"
    ) == "http://localhost:5173"


def test_cors_exposed_headers(client):
    response = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"}
    )

    assert "X-Total-Count" in response.headers.get(
        "Access-Control-Expose-Headers", ""
    )


def test_max_form_parts():
    assert app.config["MAX_FORM_PARTS"] == 10000


def test_login_rate_limit_is_per_ip(monkeypatch, client):
    monkeypatch.setattr(oauth, "create_client", lambda _name: None)
    for _ in range(10):
        assert client.get("/api/auth/login", environ_base={"REMOTE_ADDR": "192.0.2.10"}).status_code == 503
    assert client.get("/api/auth/login", environ_base={"REMOTE_ADDR": "192.0.2.10"}).status_code == 429
    assert client.get("/api/auth/login", environ_base={"REMOTE_ADDR": "192.0.2.11"}).status_code == 503


def test_write_limit_is_shared_between_routes_and_scoped_per_user(monkeypatch, client):
    monkeypatch.setattr("auth.current_user", lambda: None)
    with client.session_transaction() as session:
        session["user_id"] = 123456789
    for _ in range(30):
        assert client.patch("/api/images/1", json={}).status_code == 401
        assert client.delete("/api/images/1").status_code == 401
    assert client.patch("/api/images/1", json={}).status_code == 429
    assert client.post("/api/sessions/jobs/admin-upload").status_code == 429
    with client.session_transaction() as session:
        session["user_id"] = 123456790
    assert client.patch("/api/images/1", json={}).status_code == 401


def test_pi_writes_are_not_rate_limited(monkeypatch, client):
    monkeypatch.setenv("PI_API_KEY", "test-pi-key")
    for _ in range(61):
        assert client.post("/api/sessions/jobs/1/ack").status_code == 401
