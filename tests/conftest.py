from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI

from english_learning.api_errors import install_error_handlers
from english_learning.domain.models import (
    EntrySource,
    ReviewState,
    ReviewStatus,
    TranslationModelOutput,
    VocabularyType,
    WordbookDocument,
    WordbookItem,
)
from english_learning.main import create_app
from english_learning.settings import Settings
from english_learning.storage.repository import LocalRepository
from english_learning.translation.router import build_translation_router
from english_learning.translation.service import TranslationService
from english_learning.vocabulary.service import VocabularyService


NOW = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)


class FakeTranslationModel:
    async def complete(self, _system, _user, response_type):
        assert response_type is TranslationModelOutput
        return response_type.model_validate(
            {
                "pairs": [
                    {
                        "speaker": "小王",
                        "chinese": "你今天有空吗？",
                        "english": "Are you free today?",
                    }
                ],
                "vocabulary": [],
            }
        )


@pytest.fixture
def translation_app(tmp_path):
    settings = Settings(data_dir=tmp_path)
    app = FastAPI()
    app.state.settings = settings
    install_error_handlers(app)
    service = TranslationService(
        model=FakeTranslationModel(),
        repository=LocalRepository(tmp_path),
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )
    app.include_router(build_translation_router(service))
    return app


@pytest.fixture
def correction_app(tmp_path):
    from english_learning.correction.router import build_correction_router
    from english_learning.correction.service import CorrectionService
    from english_learning.domain.models import CorrectionModelOutput

    class FakeCorrectionModel:
        async def complete(self, _system, _user, response_type):
            assert response_type is CorrectionModelOutput
            return response_type.model_validate(
                {
                    "corrected_dialogue": "I really like this movie.",
                    "issues": [],
                    "vocabulary": [],
                }
            )

    app = FastAPI()
    app.state.settings = Settings(data_dir=tmp_path)
    install_error_handlers(app)
    service = CorrectionService(
        model=FakeCorrectionModel(),
        repository=LocalRepository(tmp_path),
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )
    app.include_router(build_correction_router(service))
    return app


class FakeComposedModel:
    async def complete(self, _system, _user, _response_type):
        raise AssertionError("model calls are not expected in wordbook or review tests")


@pytest.fixture
def composed_app(tmp_path):
    return create_app(
        Settings(data_dir=tmp_path),
        model_client=FakeComposedModel(),
        now_provider=lambda: NOW,
    )


@pytest.fixture
def seeded_wordbook(composed_app):
    document = WordbookDocument(
        items=[
            WordbookItem(
                id="take-it-easy",
                english="take it easy",
                normalized_english="take it easy",
                chinese="放轻松",
                type=VocabularyType.PHRASE,
                example="Take it easy.",
                source=EntrySource.TRANSLATION,
                created_at=NOW - timedelta(days=2),
                review=ReviewState(
                    next_review_at=NOW - timedelta(days=1),
                    last_prompt_side="english",
                ),
            ),
            WordbookItem(
                id="patient",
                english="patient",
                normalized_english="patient",
                chinese="耐心的",
                type=VocabularyType.WORD,
                example="Please be patient.",
                source=EntrySource.CORRECTION,
                created_at=NOW - timedelta(days=4),
                review=ReviewState(
                    stage=6,
                    status=ReviewStatus.MASTERED,
                    next_review_at=NOW - timedelta(days=3),
                ),
            ),
        ]
    )
    composed_app.state.repository.save_wordbook(document)
    return document
