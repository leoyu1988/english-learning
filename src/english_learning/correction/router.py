from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from english_learning.domain.models import CorrectionRecord


class CorrectionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    dialogue: str = Field(min_length=1)


def build_correction_router(service) -> APIRouter:
    router = APIRouter(prefix="/api/corrections", tags=["correction"])

    @router.post("", response_model=CorrectionRecord)
    async def create_correction(request: CorrectionRequest) -> CorrectionRecord:
        return await service.correct(request.dialogue)

    return router
