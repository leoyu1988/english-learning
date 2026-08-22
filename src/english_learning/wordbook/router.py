from fastapi import APIRouter, Query
from pydantic import BaseModel

from english_learning.domain.models import (
    ReviewStatus,
    VocabularyType,
    WordbookItem,
)


class WordbookResponse(BaseModel):
    items: list[WordbookItem]
    total: int


def build_wordbook_router(repository) -> APIRouter:
    router = APIRouter(prefix="/api/wordbook", tags=["wordbook"])

    @router.get("", response_model=WordbookResponse)
    def list_wordbook(
        query: str = Query(default=""),
        type: VocabularyType | None = None,
        status: ReviewStatus | None = None,
    ) -> WordbookResponse:
        needle = query.strip().casefold()
        items = repository.load_wordbook().items
        if needle:
            items = [
                item
                for item in items
                if needle in item.english.casefold()
                or needle in item.chinese.casefold()
            ]
        if type is not None:
            items = [item for item in items if item.type == type]
        if status is not None:
            items = [item for item in items if item.review.status == status]
        return WordbookResponse(items=items, total=len(items))

    return router
