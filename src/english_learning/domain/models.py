from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class VocabularyType(StrEnum):
    WORD = "word"
    PHRASE = "phrase"


class EntrySource(StrEnum):
    TRANSLATION = "translation"
    CORRECTION = "correction"


class ReviewStatus(StrEnum):
    LEARNING = "learning"
    MASTERED = "mastered"


class PromptSide(StrEnum):
    ENGLISH = "english"
    CHINESE = "chinese"


class ReviewResult(StrEnum):
    REMEMBERED = "remembered"
    FUZZY = "fuzzy"
    FORGOTTEN = "forgotten"
    MISTAKEN = "mistaken"


class CorrectionIssueType(StrEnum):
    GRAMMAR = "语法"
    WORD_CHOICE = "用词"
    COLLOCATION = "搭配"
    TONE = "语气"
    UNNATURAL = "不自然表达"


class VocabularyCandidate(StrictModel):
    english: str = Field(min_length=1)
    chinese: str = Field(min_length=1)
    type: VocabularyType
    example: str = Field(min_length=1)


class ReviewState(StrictModel):
    stage: int = Field(default=0, ge=0, le=6)
    status: ReviewStatus = ReviewStatus.LEARNING
    next_review_at: AwareDatetime
    last_reviewed_at: AwareDatetime | None = None
    last_result: ReviewResult | None = None
    last_prompt_side: PromptSide | None = None


class WordbookItem(StrictModel):
    id: str = Field(min_length=1)
    english: str = Field(min_length=1)
    normalized_english: str = Field(min_length=1)
    chinese: str = Field(min_length=1)
    type: VocabularyType
    example: str = Field(min_length=1)
    source: EntrySource
    created_at: AwareDatetime
    review: ReviewState


class WordbookDocument(StrictModel):
    schema_version: Literal[1] = 1
    items: list[WordbookItem] = Field(default_factory=list)


class TranslationPair(StrictModel):
    speaker: str | None = None
    chinese: str = Field(min_length=1)
    english: str = Field(min_length=1)


class TranslationModelOutput(StrictModel):
    pairs: list[TranslationPair] = Field(min_length=1)
    vocabulary: list[VocabularyCandidate] = Field(default_factory=list)


class CorrectionIssue(StrictModel):
    original: str = Field(min_length=1)
    suggestion: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    type: CorrectionIssueType


class CorrectionModelOutput(StrictModel):
    corrected_dialogue: str = Field(min_length=1)
    issues: list[CorrectionIssue] = Field(default_factory=list)
    vocabulary: list[VocabularyCandidate] = Field(default_factory=list)


class WriteStats(StrictModel):
    found: int = Field(ge=0)
    added: int = Field(ge=0)
    skipped: int = Field(ge=0)


class TranslationRecord(StrictModel):
    id: str
    created_at: AwareDatetime
    model: str
    original_dialogue: str
    pairs: list[TranslationPair]
    vocabulary: list[VocabularyCandidate]
    stats: WriteStats
    report_markdown_path: str


class CorrectionRecord(StrictModel):
    id: str
    created_at: AwareDatetime
    model: str
    original_dialogue: str
    corrected_dialogue: str
    issues: list[CorrectionIssue]
    vocabulary: list[VocabularyCandidate]
    stats: WriteStats
    report_markdown_path: str


class ReviewCard(StrictModel):
    item_id: str
    prompt_side: PromptSide
    prompt: str
    answer: str


class SavedPaths(StrictModel):
    json_path: str
    markdown_path: str
