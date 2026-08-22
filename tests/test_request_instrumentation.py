import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from english_learning.api_errors import AppError, install_error_handlers
from english_learning.request_instrumentation import install_request_instrumentation


def _clock(*values: float):
    moments = iter(values)
    return moments.__next__


def test_request_log_captures_safe_success_metadata(caplog):
    app = FastAPI()
    logger = logging.getLogger("english_learning.tests.requests.success")
    install_request_instrumentation(
        app,
        logger=logger,
        clock=_clock(10.0, 10.5),
        request_id_factory=lambda: "request-success",
    )

    @app.get("/api/health", name="health_check")
    def health():
        return {"status": "ok"}

    with caplog.at_level(logging.INFO, logger=logger.name):
        response = TestClient(app).get("/api/health")

    assert response.headers["x-request-id"] == "request-success"
    assert caplog.messages == [
        "request_id=request-success operation=GET health_check "
        "duration_ms=500.000 status=200 error_category=none"
    ]


def test_request_log_captures_error_category_without_sensitive_input(caplog):
    app = FastAPI()
    install_error_handlers(app)
    logger = logging.getLogger("english_learning.tests.requests.error")
    install_request_instrumentation(
        app,
        logger=logger,
        clock=_clock(20.0, 20.25),
        request_id_factory=lambda: "request-error",
    )

    @app.post("/api/reject/{item_id}", name="reject_dialogue")
    def reject_dialogue(item_id: str):
        raise AppError("model_timeout", "模型请求超时，请稍后重试。", 504)

    with caplog.at_level(logging.INFO, logger=logger.name):
        response = TestClient(app).post(
            "/api/reject/secret-vocabulary",
            json={"dialogue": "secret-dialogue"},
            headers={"Authorization": "Bearer secret-api-key"},
        )

    assert response.status_code == 504
    assert caplog.messages == [
        "request_id=request-error operation=POST reject_dialogue "
        "duration_ms=250.000 status=504 error_category=model_timeout"
    ]
    logged = caplog.text
    assert "secret-vocabulary" not in logged
    assert "secret-dialogue" not in logged
    assert "secret-api-key" not in logged
