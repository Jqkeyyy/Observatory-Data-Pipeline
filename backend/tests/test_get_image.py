def test_get_existing_image(client, test_image):
    response = client.get(f"/api/images/{test_image['id']}")

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json()["id"] == test_image["id"]


def test_get_missing_image(client):
    response = client.get("/api/images/999999999")

    assert response.status_code == 404
    