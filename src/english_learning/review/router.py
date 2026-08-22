import asyncio
from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from english_learning.domain.models import (
    PromptSide,
    ReviewCard,
    ReviewResult,
    WordbookItem,
)
from english_learning.storage.repository import persistence_boundary


class ReviewResultRequest(BaseModel):
    result: ReviewResult
    prompt_side: PromptSide


def build_review_router(
    repository,
    review_service,
    write_lock: asyncio.Lock,
    now_provider: Callable[[], datetime] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/reviews", tags=["review"])
    current_time = now_provider or (lambda: datetime.now().astimezone())

    @router.get("/due", response_model=list[ReviewCard])
    def due_cards() -> list[ReviewCard]:
        return review_service.create_due_cards(
            repository.load_wordbook(), current_time()
        )

    @router.post("/{item_id}/result", response_model=WordbookItem)
    async def submit_result(
        item_id: str, request: ReviewResultRequest
    ) -> WordbookItem:
        async with write_lock:
            with persistence_boundary():
                wordbook = repository.load_wordbook()
            updated = review_service.record_result(
                wordbook,
                item_id,
                request.result,
                request.prompt_side,
                current_time(),
            )
            with persistence_boundary():
                repository.save_wordbook(updated)
            return next(item for item in updated.items if item.id == item_id)

    return router
