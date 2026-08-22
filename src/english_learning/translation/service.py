import asyncio
from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from english_learning.api_errors import AppError
from english_learning.domain.models import (
    EntrySource,
    TranslationModelOutput,
    TranslationPair,
    TranslationRecord,
)
from english_learning.llm.prompts import (
    TRANSLATION_SYSTEM_PROMPT,
    translation_user_prompt,
)
from english_learning.reports.markdown import render_translation


_SPEAKER_DELIMITERS = frozenset({":", "："})
_UTTERANCE_BOUNDARIES = frozenset("。！？!?；;")
_MAX_SPEAKER_LABEL_LENGTH = 3


def _is_compact_speaker_label(label: str) -> bool:
    """Apply the bounded source convention for inherently ambiguous colons.

    At a turn boundary, one to three identifier characters with at least one
    letter form a speaker label. Longer prefixes remain dialogue text, so
    ``总结一下：明天见。`` is discourse while ``主持人：明天见。`` is a turn.
    The deliberate cost is that short discourse headings use speaker syntax,
    and speaker labels longer than three characters are treated as prose.
    """
    return (
        1 <= len(label) <= _MAX_SPEAKER_LABEL_LENGTH
        and any(character.isalpha() for character in label)
        and all(
            character.isalnum() or character in {"_", "-"}
            for character in label
        )
    )


def _is_time_delimiter(text: str, position: int) -> bool:
    left = position - 1
    while left >= 0 and text[left].isspace():
        left -= 1
    right = position + 1
    while right < len(text) and text[right].isspace():
        right += 1
    return (
        left >= 0
        and right < len(text)
        and text[left].isdigit()
        and text[right].isdigit()
    )


def _speaker_marker_at(line: str, boundary: int) -> tuple[int, str] | None:
    position = boundary
    while position < len(line) and line[position].isspace():
        position += 1
    label_start = position
    while (
        position < len(line)
        and line[position] not in _SPEAKER_DELIMITERS
        and line[position] not in _UTTERANCE_BOUNDARIES
    ):
        position += 1
    if position >= len(line) or line[position] not in _SPEAKER_DELIMITERS:
        return None
    if _is_time_delimiter(line, position):
        return None

    label = line[label_start:position].rstrip()
    if not _is_compact_speaker_label(label):
        return None

    position += 1
    while position < len(line) and line[position].isspace():
        position += 1
    if position == len(line):
        return None
    return position, label


def _parse_line_turns(line: str) -> list[tuple[str | None, str]]:
    """Split only compact labels at a line start or after an ending mark."""
    boundaries = [0]
    boundaries.extend(
        position + 1
        for position, character in enumerate(line)
        if character in _UTTERANCE_BOUNDARIES
    )
    markers = [
        (boundary, marker[0], marker[1])
        for boundary in boundaries
        if (marker := _speaker_marker_at(line, boundary)) is not None
    ]
    if not markers:
        return [(None, line)]

    turns: list[tuple[str | None, str]] = []
    prefix = line[: markers[0][0]].strip()
    if prefix:
        turns.append((None, prefix))
    for index, (_, utterance_start, speaker) in enumerate(markers):
        utterance_end = (
            markers[index + 1][0] if index + 1 < len(markers) else len(line)
        )
        turns.append((speaker, line[utterance_start:utterance_end].strip()))
    return turns


def _parse_source_turns(dialogue: str) -> list[tuple[str | None, str]]:
    turns: list[tuple[str | None, str]] = []
    for raw_line in dialogue.splitlines():
        line = raw_line.strip()
        if line:
            turns.extend(_parse_line_turns(line))
    return turns


def _preserves_source(dialogue: str, pairs: list[TranslationPair]) -> bool:
    source_turns = _parse_source_turns(dialogue)
    model_turns = [(pair.speaker, pair.chinese) for pair in pairs]
    return model_turns == source_turns


class TranslationService:
    def __init__(
        self,
        model,
        repository,
        vocabulary,
        model_name: str,
        write_lock=None,
        id_factory: Callable[[], str] | None = None,
    ):
        self.model = model
        self.repository = repository
        self.vocabulary = vocabulary
        self.model_name = model_name
        self.write_lock = write_lock if write_lock is not None else asyncio.Lock()
        self.id_factory = id_factory or (lambda: uuid4().hex[:8])

    async def translate(
        self, dialogue: str, now: datetime | None = None
    ) -> TranslationRecord:
        created_at = now or datetime.now().astimezone()
        output = await self.model.complete(
            TRANSLATION_SYSTEM_PROMPT,
            translation_user_prompt(dialogue),
            TranslationModelOutput,
        )

        if not _preserves_source(dialogue, output.pairs):
            raise AppError(
                "model_invalid_translation",
                "模型没有保持中文原句和顺序，请重试。",
                502,
            )

        async with self.write_lock:
            updated, stats = self.vocabulary.add_candidates(
                self.repository.load_wordbook(),
                output.vocabulary,
                EntrySource.TRANSLATION,
                created_at,
            )
            record_id = (
                f"{created_at.strftime('%Y%m%dT%H%M%S')}-{self.id_factory()}"
            )
            record = TranslationRecord(
                id=record_id,
                created_at=created_at,
                model=self.model_name,
                original_dialogue=dialogue,
                pairs=output.pairs,
                vocabulary=output.vocabulary,
                stats=stats,
                report_markdown_path=str(
                    self.repository.data_dir
                    / "translations"
                    / f"{record_id}.md"
                ),
            )
            self.repository.commit_analysis(
                "translations",
                record.id,
                record,
                render_translation(record),
                updated,
            )
        return record
