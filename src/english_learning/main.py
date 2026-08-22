from fastapi import FastAPI

from english_learning.api_errors import install_error_handlers
from english_learning.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.load()
    resolved.data_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="英语学习助手")
    app.state.settings = resolved
    install_error_handlers(app)

    @app.get("/api/health")
    def health() -> dict[str, str | bool]:
        return {"status": "ok", "model_configured": resolved.model_configured}

    return app
