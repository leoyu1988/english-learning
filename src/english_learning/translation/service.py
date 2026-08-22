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


_SPEAKER_TURN = re.compile(r"^([^:：]+?)[:：](.+)$")


def _parse_source_turns(dialogue: str) -> list[tuple[str | None, str]]:
    turns: list[tuple[str | None, str]] = []
    for raw_line in dialogue.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matched = _SPEAKER_TURN.fullmatch(line)
        if matched:
            speaker = matched.group(1).strip()
            chinese = matched.group(2).strip()
            if speaker and chinese:
                turns.append((speaker, chinese))
                continue
        turns.append((None, line))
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
