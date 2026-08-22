from fastapi.testclient import TestClient


def test_wordbook_searches_english_and_chinese_and_filters_status(
    composed_app, seeded_wordbook
):
    client = TestClient(composed_app)

    english = client.get("/api/wordbook", params={"query": "  EASY  "}).json()
    chinese = client.get("/api/wordbook", params={"query": "放轻松"}).json()
    learning = client.get("/api/wordbook", params={"status": "learning"}).json()

    assert english["total"] == 1
    assert english["items"][0]["id"] == "take-it-easy"
    assert chinese["items"][0]["english"] == "take it easy"
    assert all(item["review"]["status"] == "learning" for item in learning["items"])


def test_wordbook_filters_vocabulary_type_and_reports_filtered_total(
    composed_app, seeded_wordbook
):
    response = TestClient(composed_app).get(
        "/api/wordbook", params={"type": "word", "status": "mastered"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert [item["id"] for item in response.json()["items"]] == ["patient"]


def test_wordbook_rejects_unknown_filter_values(composed_app):
    response = TestClient(composed_app).get(
        "/api/wordbook", params={"status": "unknown"}
    )

    assert response.status_code == 422
