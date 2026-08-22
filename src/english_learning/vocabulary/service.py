from collections.abc import Callable, Iterable
from datetime import datetime
from uuid import uuid4

from english_learning.domain.models import (
    EntrySource,
    ReviewState,
    VocabularyCandidate,
    WordbookDocument,
    WordbookItem,
    WriteStats,
)
from english_learning.vocabulary.normalization import normalize_english


class VocabularyService:
    def __init__(self, id_factory: Callable[[], str] | None = None):
        self.id_factory = id_factory or (lambda: uuid4().hex[:8])

    def add_candidates(
        self,
        document: WordbookDocument,
        candidates: Iterable[VocabularyCandidate],
        source: EntrySource,
        now: datetime,
    ) -> tuple[WordbookDocument, WriteStats]:
        candidate_list = list(candidates)
        updated = document.model_copy(deep=True)
        existing = {item.normalized_english for item in updated.items}
        added = 0
        for candidate in candidate_list:
            key = normalize_english(candidate.english)
            if key in existing:
                continue
            updated.items.append(
                WordbookItem(
                    id=self.id_factory(),
                    english=candidate.english,
                    normalized_english=key,
                    chinese=candidate.chinese,
                    type=candidate.type,
                    example=candidate.example,
                    source=source,
                    created_at=now,
                    review=ReviewState(next_review_at=now),
                )
            )
            existing.add(key)
            added += 1
        return updated, WriteStats(
            found=len(candidate_list),
            added=added,
            skipped=len(candidate_list) - added,
        )
