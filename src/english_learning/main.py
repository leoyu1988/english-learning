import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send

from english_learning.api_errors import install_error_handlers
from english_learning.correction.router import build_correction_router
from english_learning.correction.service import CorrectionService
from english_learning.llm.client import StructuredModelClient
from english_learning.review.router import build_review_router
from english_learning.review.service import ReviewService
from english_learning.request_instrumentation import install_request_instrumentation
from english_learning.settings import Settings
from english_learning.storage.repository import LocalRepository
from english_learning.translation.router import build_translation_router
from english_learning.translation.service import TranslationService
from english_learning.vocabulary.service import VocabularyService
from english_learning.wordbook.router import build_wordbook_router


def install_frontend(app: FastAPI, frontend_dist: Path) -> None:
    assets = frontend_dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    default = app.router.default

    async def frontend_fallback(
        scope: Scope, receive: Receive, send: Send
    ) -> None:
        if scope["type"] != "http" or scope["method"] != "GET":
            await default(scope, receive, send)
            return

        path = scope["path"]
        if path == "/api" or path.startswith("/api/"):
            response = JSONResponse(
                status_code=404,
                content={
                    "error": {"code": "not_found", "message": "接口不存在。"}
                },
            )
            await response(scope, receive, send)
            return

        index = frontend_dist / "index.html"
        if not index.is_file():
            response = JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "frontend_not_built",
                        "message": "前端尚未构建，请先运行 npm --prefix web run build。",
                    }
                },
            )
        else:
            response = FileResponse(index)
        await response(scope, receive, send)

    app.router.default = frontend_fallback


def create_app(
    settings: Settings | None = None,
    *,
    model_client=None,
    now_provider: Callable[[], datetime] | None = None,
) -> FastAPI:
    resolved = settings or Settings.load()
    resolved.data_dir.mkdir(parents=True, exist_ok=True)
    repository = LocalRepository(resolved.data_dir)
    repository.load_wordbook()
    write_lock = asyncio.Lock()
    vocabulary = VocabularyService()
    review = ReviewService()
    owns_model_client = model_client is None
    model = StructuredModelClient(resolved) if owns_model_client else model_client

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if owns_model_client:
                await model.aclose()

    app = FastAPI(title="英语学习助手", lifespan=lifespan)
    app.state.settings = resolved
    install_error_handlers(app)
    install_request_instrumentation(app)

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
    app.state.model_client = model
    app.state.translation = translation
    app.state.correction = correction
    app.state.review = review
    app.include_router(build_translation_router(translation))
    app.include_router(build_correction_router(correction))
    app.include_router(build_wordbook_router(repository))
    app.include_router(
        build_review_router(repository, review, write_lock, now_provider)
    )

    @app.get("/api/health")
    def health() -> dict[str, str | bool]:
        return {"status": "ok", "model_configured": resolved.model_configured}

    install_frontend(app, resolved.frontend_dist)
    return app
