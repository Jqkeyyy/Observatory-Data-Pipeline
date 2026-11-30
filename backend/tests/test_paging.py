"""/api/images sends one page at a time, so it works however many pictures a night has."""

import pytest


def test_pages_cover_every_image_once(client, night_of_images):
    first = client.get(f"/api/images?night={night_of_images}&limit=2")
    assert first.status_code == 200
    assert first.headers["X-Total-Count"] == "5"
    assert len(first.get_json()) == 2

    seen = [img["id"] for img in first.get_json()]
    while len(seen) < 5:
        page = client.get(f"/api/images?night={night_of_images}&limit=2&offset={len(seen)}").get_json()
        assert page
        seen += [img["id"] for img in page]
    assert len(set(seen)) == 5  # nothing repeated, nothing skipped

    captured = [img["captured_at"] for img in client.get(f"/api/images?night={night_of_images}").get_json()]
    assert captured == sorted(captured, reverse=True)  # newest first


def test_past_the_end_is_empty(client, night_of_images):
    response = client.get(f"/api/images?night={night_of_images}&offset=5")
    assert response.get_json() == []
    assert response.headers["X-Total-Count"] == "5"


def test_count_follows_filters(client, night_of_images):
    response = client.get(f"/api/images?night={night_of_images}&tag=moon")
    assert response.headers["X-Total-Count"] == "1"


@pytest.mark.parametrize("query", ["limit=0", "limit=-5", "limit=201", "limit=abc", "offset=-1", "night=yesterday"])
def test_bad_paging_values_are_400_json(client, query):
    response = client.get(f"/api/images?{query}")
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_errors_are_json(client):
    response = client.delete("/api/health")  # wrong method
    assert response.status_code == 405
    assert response.get_json() == {"error": "method not allowed"}
    assert client.get("/api/nope").get_json() == {"error": "not found"}
