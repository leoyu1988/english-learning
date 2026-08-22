from datetime import datetime, timezone

from fastapi.testclient import TestClient

from english_learning.domain.models import WordbookDocument
from english_learning.main import create_app
from english_learning.settings import Settings
from english_learning.storage.repository import LocalRepository


NOW = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)


class CallerOwnedModel:
    async def complete(self, _system, _user, _response_type):
        raise AssertionError("not called")


class CloseTrackingModel(CallerOwnedModel):
    def __init__(self, _settings):
        self.closed = False

    async def aclose(self):
        self.closed = True


def test_composed_app_reuses_dependencies_and_does_not_close_injected_model(tmp_path):
    model = CallerOwnedModel()
    app = create_app(
        Settings(data_dir=tmp_path),
        model_client=model,
        now_provider=lambda: NOW,
    )

    assert app.state.model is model
    assert app.state.translation.model is model
    assert app.state.correction.model is model
    assert app.state.translation.repository is app.state.repository
    assert app.state.correction.repository is app.state.repository
    assert app.state.translation.vocabulary is app.state.vocabulary
    assert app.state.correction.vocabulary is app.state.vocabulary
    assert app.state.translation.write_lock is app.state.write_lock
    assert app.state.correction.write_lock is app.state.write_lock
    assert app.state.review is not None

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200


def test_lifespan_closes_only_model_created_by_application(tmp_path, monkeypatch):
    created = []

    def build_model(settings):
        model = CloseTrackingModel(settings)
        created.append(model)
        return model

    monkeypatch.setattr("english_learning.main.StructuredModelClient", build_model)
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(app):
        assert created[0].closed is False

    assert created[0].closed is True


def test_app_creation_recovers_corrupt_wordbook_before_serving_requests(tmp_path):
    repository = LocalRepository(tmp_path)
    repository.save_wordbook(WordbookDocument())
    repository.save_wordbook(WordbookDocument())
    repository.wordbook_path.write_text("{broken", encoding="utf-8")

    app = create_app(Settings(data_dir=tmp_path), model_client=CallerOwnedModel())

    assert app.state.repository.load_wordbook() == WordbookDocument()
