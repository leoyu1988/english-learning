import asyncio
import re
from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from english_learning.api_errors import AppError
from english_learning.domain.models import (
    EntrySource,
    TranslationModelOutput,
    TranslationRecord,
)
from english_learning.llm.prompts import (
    TRANSLATION_SYSTEM_PROMPT,
    translation_user_prompt,
)
from english_learning.reports.markdown import render_translation


_SPEAKER_MARKER = re.compile(
    r"(?:^|(?<=[。！？!?；;]))[ \t]*"
    r"(?P<speaker>[^:：。！？!?；;\n]+?)[ \t]*[:：][ \t]*(?=\S)"
)


def _parse_line_turns(line: str) -> list[tuple[str | None, str]]:
    """Split labels only at line starts or after explicit turn-ending punctuation.

    Adjacent labels without an ending mark stay in one turn. Speaker-like text followed
    by a colon at an accepted boundary is intentionally treated as a label rather than
    linguistically disambiguated.
    """
    markers = list(_SPEAKER_MARKER.finditer(line))
    if not markers:
        return [(None, line)]

    turns: list[tuple[str | None, str]] = []
    prefix = line[: markers[0].start()].strip()
    if prefix:
        turns.append((None, prefix))
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(line)
        turns.append(
            (marker.group("speaker").strip(), line[marker.end() : end].strip())
        )
    return turns


def _parse_source_turns(dialogue: str) -> list[tuple[str | None, str]]:
    turns: list[tuple[str | None, str]] = []
    for raw_line in dialogue.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        turns.extend(_parse_line_turns(line))
    return turns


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

        source_turns = _parse_source_turns(dialogue)
        model_turns = [(pair.speaker, pair.chinese) for pair in output.pairs]
        if model_turns != source_turns:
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
