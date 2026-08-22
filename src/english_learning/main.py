import asyncio

from fastapi import FastAPI

from english_learning.api_errors import install_error_handlers
from english_learning.correction.router import build_correction_router
from english_learning.correction.service import CorrectionService
from english_learning.llm.client import StructuredModelClient
from english_learning.settings import Settings
from english_learning.storage.repository import LocalRepository
from english_learning.translation.router import build_translation_router
from english_learning.translation.service import TranslationService
from english_learning.vocabulary.service import VocabularyService


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.load()
    resolved.data_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="英语学习助手")
    app.state.settings = resolved
    install_error_handlers(app)

    repository = LocalRepository(resolved.data_dir)
    write_lock = asyncio.Lock()
    vocabulary = VocabularyService()
    model = StructuredModelClient(resolved)
    translation = TranslationService(
        model=model,
        repository=repository,
        vocabulary=vocabulary,
        model_name=resolved.model_name,
        write_lock=write_lock,
    )
    correction = CorrectionService(
        model=model,
        repository=repository,
        vocabulary=vocabulary,
        model_name=resolved.model_name,
        write_lock=write_lock,
    )
    app.state.repository = repository
    app.state.write_lock = write_lock
    app.state.vocabulary = vocabulary
    app.state.model = model
    app.state.translation = translation
    app.state.correction = correction
    app.include_router(build_translation_router(translation))
    app.include_router(build_correction_router(correction))

    @app.get("/api/health")
    def health() -> dict[str, str | bool]:
        return {"status": "ok", "model_configured": resolved.model_configured}

    return app
