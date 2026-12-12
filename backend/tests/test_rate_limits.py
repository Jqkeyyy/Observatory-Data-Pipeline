from auth import oauth
from rate_limits import limiter


def test_login_is_rate_limited_per_ip(monkeypatch, client):
    monkeypatch.setattr(oauth, "create_client", lambda _name: None)
    limiter.reset()
    try:
        for _ in range(20):
            assert client.get("/api/auth/login").status_code == 503

        response = client.get("/api/auth/login")
        assert response.status_code == 429
        assert response.is_json
        assert response.get_json()["error"]
        assert response.headers.get("Retry-After")
    finally:
        limiter.reset()
