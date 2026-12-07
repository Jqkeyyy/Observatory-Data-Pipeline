
from sqlalchemy import text
from werkzeug.exceptions import BadRequest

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
