from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from english_learning.storage.repository import PersistenceError


class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request.state.error_category = exc.code
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(PersistenceError)
    async def handle_persistence_error(
        request: Request, _exc: PersistenceError
    ) -> JSONResponse:
        request.state.error_category = "persistence_error"
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "persistence_error",
                    "message": "保存学习数据失败，请稍后重试。",
                }
            },
        )
