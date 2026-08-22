import pytest
from fastapi import FastAPI

from english_learning.api_errors import install_error_handlers
from english_learning.domain.models import TranslationModelOutput
from english_learning.settings import Settings
from english_learning.storage.repository import LocalRepository
from english_learning.translation.router import build_translation_router
from english_learning.translation.service import TranslationService
from english_learning.vocabulary.service import VocabularyService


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
