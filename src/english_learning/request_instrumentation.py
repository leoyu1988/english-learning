import logging
from collections.abc import Callable
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request


request_logger = logging.getLogger("uvicorn.error")


def _new_request_id() -> str:
    return uuid4().hex


def install_request_instrumentation(
    app: FastAPI,
    *,
    logger: logging.Logger = request_logger,
    clock: Callable[[], float] = perf_counter,
    request_id_factory: Callable[[], str] = _new_request_id,
) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next):
        request_id = request_id_factory()
        started_at = clock()
        try:
            response = await call_next(request)
        except Exception:
            _log_request(
                logger,
                request,
                request_id,
                clock() - started_at,
                500,
                "unexpected_error",
            )
            raise

        response.headers["X-Request-ID"] = request_id
        error_category = getattr(request.state, "error_category", None)
        if error_category is None:
            error_category = (
                f"http_{response.status_code}"
                if response.status_code >= 400
                else "none"
            )
        _log_request(
            logger,
            request,
            request_id,
            clock() - started_at,
            response.status_code,
            error_category,
        )
        return response


def _log_request(
    logger: logging.Logger,
    request: Request,
    request_id: str,
    duration_seconds: float,
    status: int,
    error_category: str,
) -> None:
    route = request.scope.get("route")
    operation_name = getattr(route, "name", None) or "unmatched"
    logger.info(
        "request_id=%s operation=%s %s duration_ms=%.3f status=%d error_category=%s",
        request_id,
        request.method,
        operation_name,
        duration_seconds * 1000,
        status,
        error_category,
    )
