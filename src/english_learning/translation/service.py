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


def _skip_layout_whitespace(text: str, position: int) -> int:
    while position < len(text) and text[position].isspace():
        position += 1
    return position


def _preserves_source(dialogue: str, pairs: list[TranslationPair]) -> bool:
    """Match returned turns sequentially without guessing speaker markers in prose."""
    position = _skip_layout_whitespace(dialogue, 0)
    for pair in pairs:
        if pair.speaker:
            if not dialogue.startswith(pair.speaker, position):
                return False
            position += len(pair.speaker)
            position = _skip_layout_whitespace(dialogue, position)
            if position >= len(dialogue) or dialogue[position] not in {":", "："}:
                return False
            position = _skip_layout_whitespace(dialogue, position + 1)
        if not dialogue.startswith(pair.chinese, position):
            return False
        position += len(pair.chinese)
        position = _skip_layout_whitespace(dialogue, position)
    return position == len(dialogue)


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
