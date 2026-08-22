from datetime import datetime, timezone

from english_learning.domain.models import (
    EntrySource,
    VocabularyCandidate,
    VocabularyType,
    WordbookDocument,
)
from english_learning.vocabulary.service import VocabularyService


NOW = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)


def candidate(english: str, chinese: str = "放轻松") -> VocabularyCandidate:
    return VocabularyCandidate(
        english=english,
        chinese=chinese,
        type=VocabularyType.PHRASE,
        example="Take it easy. We have time.",
    )


def test_duplicate_candidate_is_skipped_without_overwriting_existing_item():
    service = VocabularyService(id_factory=lambda: "first-id")
    original, first_stats = service.add_candidates(
        WordbookDocument(), [candidate("Take It Easy")], EntrySource.TRANSLATION, NOW
    )
    updated, second_stats = service.add_candidates(
        original, [candidate("take  it easy.", "慢慢来")], EntrySource.CORRECTION, NOW
    )

    assert first_stats.added == 1
    assert second_stats.model_dump() == {"found": 1, "added": 0, "skipped": 1}
    assert updated.items[0].chinese == "放轻松"
    assert updated.items[0].review.stage == 0
