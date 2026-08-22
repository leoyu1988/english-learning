from fastapi.testclient import TestClient


def test_translation_rejects_blank_dialogue(translation_app):
    response = TestClient(translation_app).post(
        "/api/translations", json={"dialogue": "   "}
    )

    assert response.status_code == 422
