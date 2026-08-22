from fastapi.testclient import TestClient

from english_learning.main import create_app
from english_learning.settings import Settings


class CallerOwnedModel:
    def __init__(self):
        self.close_count = 0

    async def complete(self, _system, _user, _response_type):
        raise AssertionError("model calls are not expected while serving the SPA")

    async def aclose(self):
        self.close_count += 1


def test_built_spa_serves_root_assets_and_client_routes_with_api_precedence(
    tmp_path,
):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        "<main>English Learning App</main>", encoding="utf-8"
    )
    (assets / "app.js").write_text("window.appReady = true;", encoding="utf-8")
    model = CallerOwnedModel()
    app = create_app(
        Settings(data_dir=tmp_path / "data", frontend_dist=dist),
        model_client=model,
    )

    with TestClient(app) as client:
        assert "English Learning App" in client.get("/").text
        assert "English Learning App" in client.get("/wordbook").text
        assert client.get("/assets/app.js").text == "window.appReady = true;"

        health = client.get("/api/health")
        missing_api = client.get("/api/missing")
        assert health.status_code == 200
        assert health.headers["content-type"].startswith("application/json")
        assert missing_api.status_code == 404
        assert missing_api.headers["content-type"].startswith("application/json")
        assert missing_api.json() == {
            "error": {"code": "not_found", "message": "接口不存在。"}
        }

    assert model.close_count == 0


def test_missing_frontend_is_reported_without_intercepting_api(tmp_path):
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            frontend_dist=tmp_path / "missing-dist",
        ),
        model_client=CallerOwnedModel(),
    )

    with TestClient(app) as client:
        page = client.get("/")
        health = client.get("/api/health")

    assert page.status_code == 503
    assert page.json() == {
        "error": {
            "code": "frontend_not_built",
            "message": "前端尚未构建，请先运行 npm --prefix web run build。",
        }
    }
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


def test_spa_fallback_preserves_wrong_method_api_response(tmp_path):
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            frontend_dist=tmp_path / "missing-dist",
        ),
        model_client=CallerOwnedModel(),
    )

    with TestClient(app) as client:
        response = client.get("/api/translations")

    assert response.status_code == 405
    assert response.headers["allow"] == "POST"
    assert response.json() == {"detail": "Method Not Allowed"}


def test_spa_fallback_preserves_unknown_non_get_api_response(tmp_path):
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            frontend_dist=tmp_path / "missing-dist",
        ),
        model_client=CallerOwnedModel(),
    )

    with TestClient(app) as client:
        response = client.post("/api/definitely-missing")

    assert response.status_code == 404
    assert "allow" not in response.headers
    assert response.json() == {"detail": "Not Found"}
