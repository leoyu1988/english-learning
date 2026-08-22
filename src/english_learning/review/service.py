import random
from datetime import datetime, timedelta

from english_learning.api_errors import AppError
from english_learning.domain.models import (
    PromptSide,
    ReviewCard,
    ReviewResult,
    ReviewStatus,
    WordbookDocument,
)


class ReviewService:
    intervals = (1, 2, 4, 7, 15, 30)

    def __init__(self, random_source: random.Random | None = None):
        self.random = random_source or random.Random()

    def create_due_cards(
        self, document: WordbookDocument, now: datetime
    ) -> list[ReviewCard]:
        due = sorted(
            (
                item
                for item in document.items
                if item.review.status == ReviewStatus.LEARNING
                and item.review.next_review_at <= now
            ),
            key=lambda item: item.review.next_review_at,
        )
        cards = []
        for item in due:
            if item.review.last_prompt_side is None:
                side = self.random.choice((PromptSide.ENGLISH, PromptSide.CHINESE))
            else:
                side = (
                    PromptSide.CHINESE
                    if item.review.last_prompt_side == PromptSide.ENGLISH
                    else PromptSide.ENGLISH
                )
            prompt, answer = (
                (item.english, item.chinese)
                if side == PromptSide.ENGLISH
                else (item.chinese, item.english)
            )
            cards.append(
                ReviewCard(
                    item_id=item.id,
                    prompt_side=side,
                    prompt=prompt,
                    answer=answer,
                )
            )
        return cards

    def record_result(
        self,
        document: WordbookDocument,
        item_id: str,
        result: ReviewResult,
        prompt_side: PromptSide,
        now: datetime,
    ) -> WordbookDocument:
        updated = document.model_copy(deep=True)
        item = next(
            (candidate for candidate in updated.items if candidate.id == item_id), None
        )
        if item is None:
            raise AppError("word_not_found", "未找到这个词条。", 404)
        review = item.review
        review.last_reviewed_at = now
        review.last_result = result
        review.last_prompt_side = prompt_side
        if result == ReviewResult.REMEMBERED:
            if review.stage == len(self.intervals):
                review.status = ReviewStatus.MASTERED
            else:
                review.next_review_at = now + timedelta(days=self.intervals[review.stage])
                review.stage += 1
        else:
            review.stage = 0
            review.status = ReviewStatus.LEARNING
            review.next_review_at = now + timedelta(days=1)
        return updated
