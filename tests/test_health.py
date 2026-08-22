import json

from fastapi.testclient import TestClient

from english_learning.main import create_app
from english_learning.settings import Settings


def test_settings_loads_non_secret_config_and_environment_key(tmp_path, monkeypatch):
    (tmp_path / "config.json").write_text(
        json.dumps({"model_base_url": "https://example.test/v1", "model_name": "demo-model"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_API_KEY", "secret-value")

    settings = Settings.load(tmp_path)

    assert settings.model_base_url == "https://example.test/v1"
    assert settings.model_name == "demo-model"
    assert settings.model_api_key.get_secret_value() == "secret-value"
    assert settings.model_configured is True


def test_health_does_not_expose_api_key(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        model_base_url="https://example.test/v1",
        model_name="demo-model",
        model_api_key="secret-value",
    )
    response = TestClient(create_app(settings)).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model_configured": True}
    assert "secret-value" not in response.text


def test_unrelated_oserror_is_not_mislabeled_as_persistence_failure(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))

    @app.get("/api/unrelated-oserror")
    def unrelated_oserror():
        raise FileNotFoundError("unrelated implementation failure")

    response = TestClient(app, raise_server_exceptions=False).get(
        "/api/unrelated-oserror"
    )

    assert response.status_code == 500
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert "persistence_error" not in response.text
