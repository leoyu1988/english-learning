import asyncio
from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from english_learning.domain.models import (
    CorrectionModelOutput,
    CorrectionRecord,
    EntrySource,
)
from english_learning.llm.prompts import (
    CORRECTION_SYSTEM_PROMPT,
    correction_user_prompt,
)
from english_learning.reports.markdown import render_correction


class CorrectionService:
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

    async def correct(
        self, dialogue: str, now: datetime | None = None
    ) -> CorrectionRecord:
        created_at = now or datetime.now().astimezone()
        output = await self.model.complete(
            CORRECTION_SYSTEM_PROMPT,
            correction_user_prompt(dialogue),
            CorrectionModelOutput,
        )

        async with self.write_lock:
            updated, stats = self.vocabulary.add_candidates(
                self.repository.load_wordbook(),
                output.vocabulary,
                EntrySource.CORRECTION,
                created_at,
            )
            record_id = f"{created_at.strftime('%Y%m%dT%H%M%S')}-{self.id_factory()}"
            record = CorrectionRecord(
                id=record_id,
                created_at=created_at,
                model=self.model_name,
                original_dialogue=dialogue,
                corrected_dialogue=output.corrected_dialogue,
                issues=output.issues,
                vocabulary=output.vocabulary,
                stats=stats,
                report_markdown_path=str(
                    self.repository.data_dir / "corrections" / f"{record_id}.md"
                ),
            )
            self.repository.commit_analysis(
                "corrections",
                record.id,
                record,
                render_correction(record),
                updated,
            )
        return record
