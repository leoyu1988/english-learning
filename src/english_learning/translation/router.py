from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from english_learning.domain.models import TranslationRecord


class TranslationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    dialogue: str = Field(min_length=1)


def build_translation_router(service) -> APIRouter:
    router = APIRouter(prefix="/api/translations", tags=["translation"])

    @router.post("", response_model=TranslationRecord)
    async def create_translation(request: TranslationRequest) -> TranslationRecord:
        return await service.translate(request.dialogue)

    return router
