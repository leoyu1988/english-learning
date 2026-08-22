from datetime import datetime, timedelta, timezone

import pytest

from english_learning.api_errors import AppError
from english_learning.domain.models import (
    EntrySource,
    PromptSide,
    ReviewResult,
    ReviewState,
    ReviewStatus,
    VocabularyType,
    WordbookDocument,
    WordbookItem,
)
from english_learning.review.service import ReviewService


NOW = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)


def document_at(stage: int = 0, last_side: PromptSide | None = None) -> WordbookDocument:
    return WordbookDocument(items=[WordbookItem(
        id="item-1",
        english="take it easy",
        normalized_english="take it easy",
        chinese="放轻松",
        type=VocabularyType.PHRASE,
        example="Take it easy.",
        source=EntrySource.TRANSLATION,
        created_at=NOW,
        review=ReviewState(stage=stage, next_review_at=NOW, last_prompt_side=last_side),
    )])


def test_due_card_uses_opposite_side_from_previous_review():
    card = ReviewService().create_due_cards(document_at(last_side=PromptSide.ENGLISH), NOW)[0]

    assert card.prompt_side == PromptSide.CHINESE
    assert (card.prompt, card.answer) == ("放轻松", "take it easy")


def test_due_cards_exclude_mastered_and_future_items_then_sort_by_due_time():
    document = document_at()
    document.items.extend([
        document_at().items[0].model_copy(update={
            "id": "later-due",
            "review": ReviewState(next_review_at=NOW),
        }),
        document_at().items[0].model_copy(update={
            "id": "earlier-due",
            "review": ReviewState(next_review_at=NOW - timedelta(seconds=1)),
        }),
        document_at().items[0].model_copy(update={
            "id": "future",
            "review": ReviewState(next_review_at=NOW + timedelta(seconds=1)),
        }),
        document_at().items[0].model_copy(update={
            "id": "mastered",
            "review": ReviewState(next_review_at=NOW - timedelta(days=1), status=ReviewStatus.MASTERED),
        }),
    ])

    cards = ReviewService().create_due_cards(document, NOW)

    assert [card.item_id for card in cards] == ["earlier-due", "item-1", "later-due"]


def test_success_uses_all_intervals_then_marks_mastered():
    service = ReviewService()
    document = document_at()
    for expected_stage, days in enumerate((1, 2, 4, 7, 15, 30), start=1):
        document = service.record_result(
            document, "item-1", ReviewResult.REMEMBERED, PromptSide.CHINESE, NOW
        )
        assert document.items[0].review.stage == expected_stage
        assert document.items[0].review.next_review_at == NOW + timedelta(days=days)
    document = service.record_result(
        document, "item-1", ReviewResult.REMEMBERED, PromptSide.ENGLISH, NOW
    )

    assert document.items[0].review.status == ReviewStatus.MASTERED


def test_every_failure_result_resets_to_stage_zero_and_tomorrow():
    service = ReviewService()
    for result in (ReviewResult.FUZZY, ReviewResult.FORGOTTEN, ReviewResult.MISTAKEN):
        updated = service.record_result(document_at(stage=4), "item-1", result, PromptSide.ENGLISH, NOW)
        review = updated.items[0].review
        assert review.stage == 0
        assert review.next_review_at == NOW + timedelta(days=1)
        assert review.last_result == result


def test_recording_an_unknown_item_raises_a_not_found_app_error():
    with pytest.raises(AppError, match="未找到这个词条。") as error:
        ReviewService().record_result(
            document_at(), "missing", ReviewResult.REMEMBERED, PromptSide.ENGLISH, NOW
        )

    assert error.value.code == "word_not_found"
    assert error.value.status_code == 404
