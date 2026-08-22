import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from english_learning.domain.models import (
    CorrectionModelOutput,
    TranslationModelOutput,
)
from english_learning.main import create_app
from english_learning.settings import Settings


REVIEW_NOW = datetime(2099, 8, 22, 10, 0, tzinfo=timezone.utc)


class WorkflowModel:
    def __init__(self):
        self.close_count = 0

    async def complete(self, _system, _user, response_type):
        if response_type is TranslationModelOutput:
            return response_type.model_validate(
                {
                    "pairs": [
                        {
                            "speaker": "小王",
                            "chinese": "你有空吗？",
                            "english": "Are you free?",
                        }
                    ],
                    "vocabulary": [
                        {
                            "english": "Take It Easy.",
                            "chinese": "放轻松",
                            "type": "phrase",
                            "example": "Take it easy. We have time.",
                        }
                    ],
                }
            )
        if response_type is CorrectionModelOutput:
            return response_type.model_validate(
                {
                    "corrected_dialogue": "I really like it.",
                    "issues": [
                        {
                            "original": "I very like it.",
                            "suggestion": "I really like it.",
                            "explanation": "really 修饰动词。",
                            "type": "用词",
                        }
                    ],
                    "vocabulary": [
                        {
                            "english": " take  it easy ",
                            "chinese": "别紧张",
                            "type": "phrase",
                            "example": "Take it easy.",
                        },
                        {
                            "english": "really like",
                            "chinese": "非常喜欢",
                            "type": "phrase",
                            "example": "I really like it.",
                        },
                    ],
                }
            )
        raise AssertionError(f"unexpected response type: {response_type}")

    async def aclose(self):
        self.close_count += 1


def _assert_report_pair(data_dir: Path, kind: str, record: dict) -> None:
    json_path = data_dir / kind / f"{record['id']}.json"
    markdown_path = data_dir / kind / f"{record['id']}.md"
    assert Path(record["report_markdown_path"]) == markdown_path
    assert json.loads(json_path.read_text(encoding="utf-8"))["id"] == record["id"]
    assert markdown_path.read_text(encoding="utf-8").startswith("# ")


def test_complete_workflow_deduplicates_reports_and_survives_restart(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        frontend_dist=tmp_path / "missing-dist",
        model_base_url="https://model.test/v1",
        model_name="demo",
        model_api_key="key",
    )
    model = WorkflowModel()
    app = create_app(
        settings,
        model_client=model,
        now_provider=lambda: REVIEW_NOW,
    )

    with TestClient(app) as client:
        translation_response = client.post(
            "/api/translations", json={"dialogue": "小王：你有空吗？"}
        )
        correction_response = client.post(
            "/api/corrections", json={"dialogue": "I very like it."}
        )
        assert translation_response.status_code == 200
        assert correction_response.status_code == 200
        translation = translation_response.json()
        correction = correction_response.json()
        assert translation["stats"] == {"found": 1, "added": 1, "skipped": 0}
        assert correction["stats"] == {"found": 2, "added": 1, "skipped": 1}

        wordbook = client.get("/api/wordbook").json()
        assert wordbook["total"] == 2
        assert {item["english"] for item in wordbook["items"]} == {
            "Take It Easy.",
            "really like",
        }

        cards = client.get("/api/reviews/due").json()
        assert len(cards) == 2
        fuzzy = client.post(
            f"/api/reviews/{cards[0]['item_id']}/result",
            json={"result": "fuzzy", "prompt_side": cards[0]["prompt_side"]},
        )
        remembered = client.post(
            f"/api/reviews/{cards[1]['item_id']}/result",
            json={"result": "remembered", "prompt_side": cards[1]["prompt_side"]},
        )
        assert fuzzy.status_code == 200
        assert fuzzy.json()["review"]["stage"] == 0
        assert fuzzy.json()["review"]["last_result"] == "fuzzy"
        assert remembered.status_code == 200
        assert remembered.json()["review"]["stage"] == 1
        assert remembered.json()["review"]["last_result"] == "remembered"
        assert client.get("/api/reviews/due").json() == []

    assert model.close_count == 0
    _assert_report_pair(tmp_path, "translations", translation)
    _assert_report_pair(tmp_path, "corrections", correction)
    assert {path.stem for path in (tmp_path / "translations").glob("*.json")} == {
        path.stem for path in (tmp_path / "translations").glob("*.md")
    }
    assert {path.stem for path in (tmp_path / "corrections").glob("*.json")} == {
        path.stem for path in (tmp_path / "corrections").glob("*.md")
    }

    restarted = create_app(
        settings,
        model_client=model,
        now_provider=lambda: REVIEW_NOW,
    )
    with TestClient(restarted) as client:
        persisted = client.get("/api/wordbook").json()
        assert persisted["total"] == 2
        assert {item["review"]["last_result"] for item in persisted["items"]} == {
            "fuzzy",
            "remembered",
        }
        assert client.get("/api/reviews/due").json() == []
    assert model.close_count == 0


def test_failed_analysis_leaves_wordbook_and_report_pairs_unchanged(
    tmp_path, monkeypatch
):
    settings = Settings(
        data_dir=tmp_path,
        frontend_dist=tmp_path / "missing-dist",
        model_name="demo",
    )
    app = create_app(settings, model_client=WorkflowModel())

    with TestClient(app, raise_server_exceptions=False) as client:
        translation = client.post(
            "/api/translations", json={"dialogue": "小王：你有空吗？"}
        )
        assert translation.status_code == 200
        original_wordbook = (tmp_path / "wordbook.json").read_text(encoding="utf-8")

        def fail_save(_document):
            raise OSError("disk full")

        monkeypatch.setattr(app.state.repository, "save_wordbook", fail_save)
        correction = client.post(
            "/api/corrections", json={"dialogue": "I very like it."}
        )

    assert correction.status_code == 500
    assert correction.headers["content-type"] == "application/json"
    assert correction.json() == {
        "error": {
            "code": "persistence_error",
            "message": "保存学习数据失败，请稍后重试。",
        }
    }
    assert (tmp_path / "wordbook.json").read_text(encoding="utf-8") == original_wordbook
    assert list((tmp_path / "corrections").glob("*")) == []
    assert len(list((tmp_path / "translations").glob("*.json"))) == 1
    assert len(list((tmp_path / "translations").glob("*.md"))) == 1


@pytest.mark.parametrize(
    ("path", "dialogue"),
    [
        ("/api/translations", "小王：你有空吗？"),
        ("/api/corrections", "I very like it."),
    ],
)
def test_analysis_persistence_failures_share_stable_error_and_rollback(
    tmp_path, monkeypatch, path, dialogue
):
    settings = Settings(
        data_dir=tmp_path,
        frontend_dist=tmp_path / "missing-dist",
        model_name="demo",
    )
    app = create_app(settings, model_client=WorkflowModel())
    before = {
        file.relative_to(tmp_path): file.read_bytes()
        for file in tmp_path.rglob("*")
        if file.is_file()
    }

    def fail_save(_document):
        raise OSError("permission denied: secret technical detail")

    monkeypatch.setattr(app.state.repository, "save_wordbook", fail_save)

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(path, json={"dialogue": dialogue})

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "error": {
            "code": "persistence_error",
            "message": "保存学习数据失败，请稍后重试。",
        }
    }
    after = {
        file.relative_to(tmp_path): file.read_bytes()
        for file in tmp_path.rglob("*")
        if file.is_file()
    }
    assert after == before
