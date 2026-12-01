def test_get_images(client, test_image):
    response = client.get("/api/images")

    assert response.status_code == 200
    assert response.is_json

    images = response.get_json()
    assert any(img["id"] == test_image["id"] for img in images)