from datetime import datetime, timezone

import pytest

from english_learning.correction.service import CorrectionService
from english_learning.domain.models import CorrectionModelOutput
from english_learning.storage.repository import LocalRepository
from english_learning.vocabulary.service import VocabularyService


class FakeCorrectionModel:
    async def complete(self, _system, _user, response_type):
        assert response_type is CorrectionModelOutput
        return response_type.model_validate(
            {
                "corrected_dialogue": "I really like this movie.",
                "issues": [
                    {
                        "original": "I very like this movie.",
                        "suggestion": "I really like this movie.",
                        "explanation": "very 通常不能直接修饰动词 like。",
                        "type": "用词",
                    }
                ],
                "vocabulary": [
                    {
                        "english": "really like",
                        "chinese": "非常喜欢",
                        "type": "phrase",
                        "example": "I really like this movie.",
                    }
                ],
            }
        )


@pytest.mark.asyncio
async def test_correction_saves_report_and_vocabulary(tmp_path):
    repository = LocalRepository(tmp_path)
    service = CorrectionService(
        model=FakeCorrectionModel(),
        repository=repository,
        vocabulary=VocabularyService(id_factory=lambda: "word-1"),
        model_name="demo-model",
        id_factory=lambda: "correction-1",
    )

    record = await service.correct(
        "I very like this movie.",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert record.corrected_dialogue == "I really like this movie."
    assert repository.load_wordbook().items[0].english == "really like"
    markdown = (
        tmp_path / "corrections" / "20260822T100000-correction-1.md"
    ).read_text(encoding="utf-8")
    assert "very 通常不能直接修饰动词 like。" in markdown


@pytest.mark.asyncio
async def test_natural_dialogue_allows_empty_issue_list(tmp_path):
    class NaturalModel:
        async def complete(self, _system, _user, response_type):
            return response_type(
                corrected_dialogue="That sounds great.",
                issues=[],
                vocabulary=[],
            )

    service = CorrectionService(
        model=NaturalModel(),
        repository=LocalRepository(tmp_path),
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "correction-2",
    )

    record = await service.correct("That sounds great.")

    assert record.issues == []
    markdown = next((tmp_path / "corrections").glob("*.md")).read_text(
        encoding="utf-8"
    )
    assert "原文表达自然，没有发现需要修改的问题。" in markdown


@pytest.mark.asyncio
async def test_failed_model_call_does_not_persist_anything(tmp_path):
    class FailingModel:
        async def complete(self, _system, _user, _response_type):
            raise RuntimeError("model unavailable")

    repository = LocalRepository(tmp_path)
    service = CorrectionService(
        model=FailingModel(),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )

    with pytest.raises(RuntimeError, match="model unavailable"):
        await service.correct("I very like this movie.")

    assert list((tmp_path / "corrections").glob("*")) == []
    assert repository.load_wordbook().items == []
