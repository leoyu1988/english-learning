from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


NOW = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)


def test_due_review_cards_use_review_service_contract(composed_app, seeded_wordbook):
    response = TestClient(composed_app).get("/api/reviews/due")

    assert response.status_code == 200
    assert response.json() == [
        {
            "item_id": "take-it-easy",
            "prompt_side": "chinese",
            "prompt": "放轻松",
            "answer": "take it easy",
        }
    ]


def test_fuzzy_result_is_saved_and_removed_from_current_due_queue(
    composed_app, seeded_wordbook
):
    client = TestClient(composed_app)
    card = client.get("/api/reviews/due").json()[0]

    response = client.post(
        f"/api/reviews/{card['item_id']}/result",
        json={"result": "fuzzy", "prompt_side": card["prompt_side"]},
    )

    assert response.status_code == 200
    assert response.json()["review"] == {
        "stage": 0,
        "status": "learning",
        "next_review_at": (NOW + timedelta(days=1)).isoformat().replace("+00:00", "Z"),
        "last_reviewed_at": NOW.isoformat().replace("+00:00", "Z"),
        "last_result": "fuzzy",
        "last_prompt_side": "chinese",
    }
    assert client.get("/api/reviews/due").json() == []
    persisted = composed_app.state.repository.load_wordbook()
    assert persisted.items[0].review.last_result == "fuzzy"


def test_unknown_review_item_returns_stable_error(composed_app):
    response = TestClient(composed_app).post(
        "/api/reviews/missing/result",
        json={"result": "remembered", "prompt_side": "english"},
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "word_not_found", "message": "未找到这个词条。"}
    }


def test_review_persistence_failure_returns_stable_error_without_file_changes(
    composed_app, seeded_wordbook, monkeypatch
):
    data_dir = composed_app.state.repository.data_dir
    before = {
        path.relative_to(data_dir): path.read_bytes()
        for path in data_dir.rglob("*")
        if path.is_file()
    }

    def fail_save(_document):
        raise OSError("disk full: secret technical detail")

    monkeypatch.setattr(composed_app.state.repository, "save_wordbook", fail_save)

    response = TestClient(composed_app, raise_server_exceptions=False).post(
        "/api/reviews/take-it-easy/result",
        json={"result": "remembered", "prompt_side": "chinese"},
    )

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "error": {
            "code": "persistence_error",
            "message": "保存学习数据失败，请稍后重试。",
        }
    }
    after = {
        path.relative_to(data_dir): path.read_bytes()
        for path in data_dir.rglob("*")
        if path.is_file()
    }
    assert after == before
