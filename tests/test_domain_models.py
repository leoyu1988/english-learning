from datetime import datetime

import pytest
from pydantic import ValidationError

from english_learning.domain.models import (
    CorrectionIssue,
    CorrectionIssueType,
    ReviewState,
    VocabularyCandidate,
    VocabularyType,
)


def test_review_time_requires_timezone():
    with pytest.raises(ValidationError):
        ReviewState(stage=0, next_review_at=datetime(2026, 8, 22, 10, 0))


def test_vocabulary_candidate_rejects_blank_english():
    with pytest.raises(ValidationError):
        VocabularyCandidate(
            english="   ", chinese="放轻松", type=VocabularyType.PHRASE, example="Take it easy."
        )


def test_correction_issue_type_is_bounded():
    issue = CorrectionIssue(
        original="I very like it.",
        suggestion="I really like it.",
        explanation="really 修饰动词 like。",
        type=CorrectionIssueType.WORD_CHOICE,
    )
    assert issue.type.value == "用词"
