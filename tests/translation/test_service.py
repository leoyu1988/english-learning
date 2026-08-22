import re
from datetime import datetime, timezone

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


class PairModel:
    def __init__(self, pairs):
        self.pairs = pairs

    async def complete(self, _system, _user, response_type):
        assert response_type is TranslationModelOutput
        return response_type.model_validate(
            {"pairs": self.pairs, "vocabulary": []}
        )


def pair(speaker, chinese, english="English translation"):
    return {"speaker": speaker, "chinese": chinese, "english": english}


async def assert_invalid_source_mapping(tmp_path, dialogue, pairs):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(pairs),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )

    with pytest.raises(AppError, match="模型没有保持中文原句和顺序"):
        await service.translate(dialogue)

    assert list((tmp_path / "translations").glob("*")) == []
    assert not repository.wordbook_path.exists()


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
async def test_translation_rejects_rewritten_chinese_before_writing(tmp_path):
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
async def test_translation_accepts_exact_multi_turn_dialogue_with_whitespace(
    tmp_path,
):
    dialogue = (
        "  小王：你今天有空吗？  \n\n"
        "小李: 我下午有时间。\n"
        "  好，那我们三点见。  "
    )
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [
                pair("小王", "你今天有空吗？", "Are you free today?"),
                pair("小李", "我下午有时间。", "I have time this afternoon."),
                pair(None, "好，那我们三点见。", "Okay, see you at three."),
            ]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "multi-turn",
    )

    record = await service.translate(
        dialogue,
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [item.speaker for item in record.pairs] == ["小王", "小李", None]
    markdown = (tmp_path / "translations" / "20260822T100000-multi-turn.md").read_text(
        encoding="utf-8"
    )
    assert "小李：我下午有时间。" in markdown
    assert "好，那我们三点见。" in markdown


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_accepts_two_speaker_turns_on_one_line(
    tmp_path, delimiter
):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [
                pair("小王", "你好。", "Hello."),
                pair("小李", "你好。", "Hello."),
            ]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "single-line",
    )

    record = await service.translate(
        f"小王{delimiter}你好。小李{delimiter}你好。",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        ("小王", "你好。"),
        ("小李", "你好。"),
    ]
    assert (
        tmp_path / "translations" / "20260822T100000-single-line.md"
    ).exists()


@pytest.mark.asyncio
async def test_translation_accepts_a_compact_role_as_a_speaker(tmp_path):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel([pair("主持人", "明天见。", "See you tomorrow.")]),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "compact-role",
    )

    record = await service.translate(
        "主持人：明天见。",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        ("主持人", "明天见。")
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_accepts_complete_turn_with_internal_discourse_colon(
    tmp_path, delimiter
):
    chinese = f"我说完了。总结一下{delimiter}明天见。"
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [
                pair(
                    "小王",
                    chinese,
                    "I am done. To sum up: see you tomorrow.",
                )
            ]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "discourse-colon",
    )

    record = await service.translate(
        f"小王：{chinese}",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        ("小王", chinese)
    ]
    assert (
        tmp_path / "translations" / "20260822T100000-discourse-colon.md"
    ).exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "time",
    ["3:30", "3：30", "3 : 30", "3 ： 30", "下午3:30", "下午3：30"],
)
async def test_translation_accepts_speakerless_time_colon(tmp_path, time):
    dialogue = f"{time} 开始。"
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel([pair(None, dialogue, "It starts at 3:30.")]),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "time-colon",
    )

    record = await service.translate(
        dialogue,
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        (None, dialogue)
    ]


@pytest.mark.asyncio
async def test_translation_accepts_speakerless_complete_turn_with_later_colon(
    tmp_path,
):
    dialogue = "我说完了。总结一下：明天见。"
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [pair(None, dialogue, "I am done. To sum up: see you tomorrow.")]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "speakerless-discourse-colon",
    )

    record = await service.translate(
        dialogue,
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        (None, dialogue)
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_accepts_a_speakerless_leading_discourse_colon(
    tmp_path, delimiter
):
    dialogue = f"总结一下{delimiter}明天见。"
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [pair(None, dialogue, "To sum up: see you tomorrow.")]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "leading-discourse-colon",
    )

    record = await service.translate(
        dialogue,
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        (None, dialogue)
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_accepts_narration_followed_by_a_speaker(
    tmp_path, delimiter
):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [
                pair(None, "旁白。", "Narration."),
                pair("小王", "你好。", "Hello."),
            ]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "narration-then-speaker",
    )

    record = await service.translate(
        f"旁白。小王{delimiter}你好。",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        (None, "旁白。"),
        ("小王", "你好。"),
    ]


@pytest.mark.asyncio
async def test_translation_accepts_mixed_newline_and_single_line_turns(tmp_path):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=PairModel(
            [
                pair("小王", "你好。", "Hello."),
                pair("小李", "下午见！", "See you this afternoon!"),
                pair(None, "好，下午见。", "Okay, see you this afternoon."),
            ]
        ),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "mixed-layout",
    )

    record = await service.translate(
        "小王：你好。  小李: 下午见！\n好，下午见。",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert [(item.speaker, item.chinese) for item in record.pairs] == [
        ("小王", "你好。"),
        ("小李", "下午见！"),
        (None, "好，下午见。"),
    ]


@pytest.mark.asyncio
async def test_translation_rejects_an_omitted_turn_before_writing(tmp_path):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你今天有空吗？\n小李：我下午有时间。",
        [pair("小王", "你今天有空吗？")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_a_truncated_utterance_before_writing(tmp_path):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你今天有空吗？",
        [pair("小王", "今天有空")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_a_wrong_or_invented_speaker_before_writing(
    tmp_path,
):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你今天有空吗？",
        [pair("老王", "你今天有空吗？")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_an_omitted_speaker_absorbed_into_chinese(
    tmp_path,
):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你好。",
        [pair(None, "小王：你好。")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_a_truncated_speaker_absorbed_into_chinese(
    tmp_path,
):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你好。",
        [pair("小", "王：你好。")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_an_omitted_inline_speaker(tmp_path):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你好。小李：你好。",
        [
            pair("小王", "你好。"),
            pair(None, "小李：你好。"),
        ],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_rejects_a_later_inline_speaker_absorbed_into_first_turn(
    tmp_path, delimiter
):
    await assert_invalid_source_mapping(
        tmp_path,
        f"小王{delimiter}你好。小李{delimiter}你好。",
        [pair("小王", f"你好。小李{delimiter}你好。")],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_rejects_a_speaker_after_narration_absorbed_into_one_turn(
    tmp_path, delimiter
):
    dialogue = f"旁白。小王{delimiter}你好。"
    await assert_invalid_source_mapping(
        tmp_path,
        dialogue,
        [pair(None, dialogue)],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("delimiter", [":", "："])
async def test_translation_rejects_a_discourse_phrase_invented_as_a_speaker(
    tmp_path, delimiter
):
    await assert_invalid_source_mapping(
        tmp_path,
        f"总结一下{delimiter}明天见。",
        [pair("总结一下", "明天见。")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_a_speaker_delimiter_shifted_to_another_pair(
    tmp_path,
):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你好。",
        [
            pair(None, "小王"),
            pair(None, "：你好。"),
        ],
    )


@pytest.mark.asyncio
async def test_translation_rejects_an_omitted_speaker_after_a_speakerless_line(
    tmp_path,
):
    await assert_invalid_source_mapping(
        tmp_path,
        "旁白。\n小王：你好。",
        [pair(None, "旁白。\n小王：你好。")],
    )


@pytest.mark.asyncio
async def test_translation_rejects_reordered_turns_before_writing(tmp_path):
    await assert_invalid_source_mapping(
        tmp_path,
        "小王：你今天有空吗？\n小李：我下午有时间。",
        [
            pair("小李", "我下午有时间。"),
            pair("小王", "你今天有空吗？"),
        ],
    )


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
