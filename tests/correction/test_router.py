from fastapi.testclient import TestClient

from english_learning.main import create_app
from english_learning.settings import Settings


def test_correction_rejects_blank_dialogue(correction_app):
    response = TestClient(correction_app).post(
        "/api/corrections", json={"dialogue": "\n\t"}
    )

    assert response.status_code == 422


def test_production_correction_service_reuses_translation_dependencies(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))

    correction = app.state.correction
    translation = app.state.translation
    assert correction.model is translation.model
    assert correction.repository is translation.repository
    assert correction.vocabulary is translation.vocabulary
    assert correction.write_lock is translation.write_lock
