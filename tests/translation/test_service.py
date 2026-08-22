from datetime import datetime, timezone
import re

import pytest

from english_learning.api_errors import AppError
from english_learning.domain.models import TranslationModelOutput
from english_learning.storage.repository import LocalRepository
from english_learning.translation.service import TranslationService
from english_learning.vocabulary.service import VocabularyService


class FakeModel:
    async def complete(self, _system, _user, response_type):
        assert response_type is TranslationModelOutput
        return response_type.model_validate(
            {
                "pairs": [
                    {
                        "speaker": "小王",
                        "chinese": "你今天有空吗？",
                        "english": "Are you free today?",
                    }
                ],
                "vocabulary": [
                    {
                        "english": "be free",
                        "chinese": "有空",
                        "type": "phrase",
                        "example": "Are you free this afternoon?",
                    }
                ],
            }
        )


class RewritingModel:
    async def complete(self, _system, _user, response_type):
        return response_type.model_validate(
            {
                "pairs": [
                    {
                        "speaker": "小王",
                        "chinese": "你明天有空吗？",
                        "english": "Are you free tomorrow?",
                    }
                ],
                "vocabulary": [],
            }
        )


@pytest.mark.asyncio
async def test_translation_saves_pairs_markdown_and_new_word(tmp_path):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=FakeModel(),
        repository=repository,
        vocabulary=VocabularyService(id_factory=lambda: "word-1"),
        model_name="demo-model",
        id_factory=lambda: "translation-1",
    )
    record = await service.translate(
        "小王：你今天有空吗？",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert record.stats.model_dump() == {"found": 1, "added": 1, "skipped": 0}
    assert repository.load_wordbook().items[0].english == "be free"
    report_stem = "20260822T100000-translation-1"
    persisted = (tmp_path / "translations" / f"{report_stem}.json").read_text(
        encoding="utf-8"
    )
    markdown = (tmp_path / "translations" / f"{report_stem}.md").read_text(
        encoding="utf-8"
    )
    assert '"original_dialogue":"小王：你今天有空吗？"' in persisted.replace(" ", "").replace("\n", "")
    assert "小王：你今天有空吗？" in markdown
    assert "Xiao Wang" not in markdown
    assert "Are you free today?" in markdown


@pytest.mark.asyncio
async def test_translation_rejects_rewritten_or_reordered_chinese_before_writing(
    tmp_path,
):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=RewritingModel(),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )
    with pytest.raises(AppError, match="模型没有保持中文原句和顺序"):
        await service.translate("小王：你今天有空吗？")
    assert list((tmp_path / "translations").glob("*")) == []
    assert repository.load_wordbook().items == []


@pytest.mark.asyncio
async def test_default_report_ids_are_safe_and_unique_within_the_same_second(tmp_path):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=FakeModel(),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )
    now = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)

    first = await service.translate("小王：你今天有空吗？", now)
    second = await service.translate("小王：你今天有空吗？", now)

    assert first.id != second.id
    assert re.fullmatch(r"20260822T100000-[0-9a-f]{8}", first.id)
    assert re.fullmatch(r"20260822T100000-[0-9a-f]{8}", second.id)
    assert len(list((tmp_path / "translations").glob("*.json"))) == 2
    assert len(list((tmp_path / "translations").glob("*.md"))) == 2
