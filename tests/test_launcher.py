import urllib.error

import pytest
from fastapi.testclient import TestClient

from english_learning.settings import Settings
from run import main, open_browser_when_ready, require_frontend


def test_launcher_explains_how_to_build_missing_frontend(tmp_path):
    with pytest.raises(SystemExit, match="npm --prefix web run build"):
        require_frontend(tmp_path / "missing-dist")


def test_browser_opens_only_after_health_endpoint_is_ready():
    attempts = []
    opened = []

    class HealthyResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, _type, _value, _traceback):
            return False

    def urlopen(url, timeout):
        attempts.append((url, timeout))
        if len(attempts) == 1:
            raise urllib.error.URLError("not ready")
        return HealthyResponse()

    open_browser_when_ready(
        "http://127.0.0.1:8000",
        urlopen=urlopen,
        browser_open=opened.append,
        sleep=lambda _seconds: None,
        attempts=2,
    )

    assert attempts == [
        ("http://127.0.0.1:8000/api/health", 0.2),
        ("http://127.0.0.1:8000/api/health", 0.2),
    ]
    assert opened == ["http://127.0.0.1:8000"]


def test_launcher_no_browser_mode_starts_local_server_without_browser(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<main>ready</main>", encoding="utf-8")
    settings = Settings(data_dir=tmp_path / "data", frontend_dist=dist)
    observed = {}

    def fail_if_browser_is_started(_url):
        raise AssertionError("browser waiter must not start in no-browser mode")

    def run_server(app, **kwargs):
        observed.update(kwargs)
        with TestClient(app) as client:
            observed["health"] = client.get("/api/health").json()
            observed["page"] = client.get("/").text

    main(
        settings=settings,
        open_browser=False,
        server_runner=run_server,
        browser_waiter=fail_if_browser_is_started,
    )

    assert observed == {
        "host": "127.0.0.1",
        "port": 8000,
        "log_level": "info",
        "access_log": False,
        "health": {"status": "ok", "model_configured": False},
        "page": "<main>ready</main>",
    }
