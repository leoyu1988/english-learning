# English Learning Web System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a single-user local Web application that translates Chinese dialogue, corrects English dialogue, maintains a deduplicated local vocabulary notebook, and schedules reviews at 0/1/2/4/7/15/30-day intervals.

**Architecture:** A FastAPI process owns model calls, domain rules, and atomic JSON/Markdown persistence, and also serves a built React application. Feature modules communicate through typed Pydantic contracts; the React UI calls stable JSON APIs and keeps only transient card state in the browser.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic 2, HTTPX, pytest, React 19, TypeScript 5, Vite 7, Vitest, Testing Library

**Spec:** `docs/superpowers/specs/2026-08-22-english-learning-web-system-design.md`

## Global Constraints

- The application is single-machine and single-user; do not add authentication, a database, cloud sync, or multi-process writes.
- Start the finished application with one local command; FastAPI serves both `/api/*` and the built React files and opens the browser.
- Call a configurable OpenAI-compatible Chat Completions endpoint; never log or return the complete API key.
- Save structured data as JSON and human-readable reports as Markdown under `data/`.
- Extract only learning-worthy words, collocations, and idiomatic phrases; do not collect every token.
- Deduplicate by normalized English while preserving distinct word forms such as `work` and `works`.
- Use fixed review intervals of today, 1, 2, 4, 7, 15, and 30 days.
- `fuzzy`, `forgotten`, and `mistaken` reset a word to stage 0 and schedule it for the next day.
- After `fuzzy` or `forgotten`, reveal the opposite side and require `Next` before advancing the UI.
- Validate all model output before persistence; failed requests must not change the wordbook or leave partial reports.
- Treat every file under `sources/` as read-only.

## Planned File Structure

```text
.
├── .gitignore                         # Runtime data, secrets, environments, caches, and builds
├── pyproject.toml                     # Python package, backend dependencies, and pytest settings
├── run.py                             # One-command local launcher and browser opener
├── README.md                          # Setup, configuration, startup, storage, and recovery instructions
├── src/english_learning/
│   ├── __init__.py
│   ├── main.py                        # FastAPI composition and static SPA serving
│   ├── settings.py                    # Environment/config-file loading and secret-safe status
│   ├── api_errors.py                  # Stable API error codes and handlers
│   ├── domain/models.py               # Shared Pydantic data contracts and enums
│   ├── storage/repository.py          # JSON/Markdown reads, transactions, backup, and recovery
│   ├── vocabulary/normalization.py    # English deduplication key
│   ├── vocabulary/service.py          # Candidate insertion and statistics
│   ├── review/service.py              # Due queue, card direction, and interval transitions
│   ├── llm/client.py                  # OpenAI-compatible HTTP client and one repair attempt
│   ├── llm/prompts.py                 # Chinese translation and English correction prompts
│   ├── reports/markdown.py            # Translation and correction Markdown renderers
│   ├── translation/service.py         # Translation orchestration
│   ├── translation/router.py          # Translation HTTP endpoint
│   ├── correction/service.py          # Correction orchestration
│   ├── correction/router.py           # Correction HTTP endpoint
│   ├── wordbook/router.py             # Searchable/filterable wordbook endpoint
│   └── review/router.py               # Due-card and review-result endpoints
├── tests/                              # Backend unit, integration, recovery, and workflow tests
└── web/
    ├── package.json
    ├── package-lock.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── styles.css
        ├── api/client.ts
        ├── api/types.ts
        ├── test/setup.ts
        └── features/
            ├── translation/TranslationPage.tsx
            ├── correction/CorrectionPage.tsx
            ├── review/ReviewPage.tsx
            └── wordbook/WordbookPage.tsx
```

---

### Task 1: Backend Foundation, Settings, and Health Endpoint

**Files:**
- Create: `.gitignore`
- Create: `pyproject.toml`
- Create: `src/english_learning/__init__.py`
- Create: `src/english_learning/settings.py`
- Create: `src/english_learning/api_errors.py`
- Create: `src/english_learning/main.py`
- Create: `tests/conftest.py`
- Create: `tests/test_health.py`

**Interfaces:**
- Consumes: none
- Produces: `Settings.load(data_dir: Path | None = None) -> Settings`, `Settings.model_configured -> bool`, `create_app(settings: Settings | None = None) -> FastAPI`, and JSON error shape `{"error":{"code":str,"message":str}}`

- [ ] **Step 1: Write the failing health and settings tests**

```python
# tests/test_health.py
import json

from fastapi.testclient import TestClient

from english_learning.main import create_app
from english_learning.settings import Settings


def test_settings_loads_non_secret_config_and_environment_key(tmp_path, monkeypatch):
    (tmp_path / "config.json").write_text(
        json.dumps({"model_base_url": "https://example.test/v1", "model_name": "demo-model"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_API_KEY", "secret-value")

    settings = Settings.load(tmp_path)

    assert settings.model_base_url == "https://example.test/v1"
    assert settings.model_name == "demo-model"
    assert settings.model_api_key.get_secret_value() == "secret-value"
    assert settings.model_configured is True


def test_health_does_not_expose_api_key(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        model_base_url="https://example.test/v1",
        model_name="demo-model",
        model_api_key="secret-value",
    )
    response = TestClient(create_app(settings)).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model_configured": True}
    assert "secret-value" not in response.text
```

- [ ] **Step 2: Run the focused test and verify the missing package failure**

Run: `python3 -m pytest tests/test_health.py -v`

Expected: collection fails with `ModuleNotFoundError: No module named 'english_learning'`.

- [ ] **Step 3: Add packaging, settings, stable errors, and the app factory**

```toml
# pyproject.toml
[build-system]
requires = ["setuptools>=75"]
build-backend = "setuptools.build_meta"

[project]
name = "english-learning-local"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "fastapi>=0.116,<1",
  "httpx>=0.28,<1",
  "pydantic>=2.11,<3",
  "uvicorn[standard]>=0.35,<1",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.4,<9",
  "pytest-asyncio>=1,<2",
]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

```python
# src/english_learning/settings.py
import json
import os
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr


class Settings(BaseModel):
    data_dir: Path = Path("data")
    model_base_url: str = ""
    model_name: str = ""
    model_api_key: SecretStr = Field(default_factory=lambda: SecretStr(""))
    model_timeout_seconds: float = 60.0

    @property
    def model_configured(self) -> bool:
        return bool(
            self.model_base_url.strip()
            and self.model_name.strip()
            and self.model_api_key.get_secret_value().strip()
        )

    @classmethod
    def load(cls, data_dir: Path | None = None) -> "Settings":
        resolved = data_dir or Path(os.getenv("ENGLISH_LEARNING_DATA_DIR", "data"))
        config_path = resolved / "config.json"
        values = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        values["data_dir"] = resolved
        values["model_api_key"] = os.getenv("LLM_API_KEY", values.get("model_api_key", ""))
        return cls.model_validate(values)
```

```python
# src/english_learning/api_errors.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )
```

```python
# src/english_learning/main.py
from fastapi import FastAPI

from english_learning.api_errors import install_error_handlers
from english_learning.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.load()
    resolved.data_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="英语学习助手")
    app.state.settings = resolved
    install_error_handlers(app)

    @app.get("/api/health")
    def health() -> dict[str, str | bool]:
        return {"status": "ok", "model_configured": resolved.model_configured}

    return app
```

Add `.gitignore` entries for `.venv/`, `__pycache__/`, `.pytest_cache/`, `web/node_modules/`, `web/dist/`, and `data/`. Keep `src/english_learning/__init__.py` empty.

- [ ] **Step 4: Install the editable package and run the test**

Run: `python3 -m pip install -e ".[dev]"`

Run: `python3 -m pytest tests/test_health.py -v`

Expected: 2 tests pass and the response body never contains `secret-value`.

- [ ] **Step 5: Commit the backend foundation**

```bash
git add .gitignore pyproject.toml src/english_learning tests/conftest.py tests/test_health.py
git commit -m "chore: bootstrap local FastAPI application"
```

---

### Task 2: Typed Domain Contracts

**Files:**
- Create: `src/english_learning/domain/__init__.py`
- Create: `src/english_learning/domain/models.py`
- Create: `tests/test_domain_models.py`

**Interfaces:**
- Consumes: Pydantic 2 from Task 1
- Produces: `VocabularyCandidate`, `ReviewState`, `WordbookItem`, `WordbookDocument`, `TranslationPair`, `TranslationModelOutput`, `CorrectionIssue`, `CorrectionModelOutput`, `WriteStats`, `TranslationRecord`, `CorrectionRecord`, `ReviewCard`, `ReviewResult`, and `PromptSide`

- [ ] **Step 1: Write failing schema tests**

```python
# tests/test_domain_models.py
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
```

- [ ] **Step 2: Run the schema tests and verify the missing module failure**

Run: `python3 -m pytest tests/test_domain_models.py -v`

Expected: collection fails because `english_learning.domain.models` does not exist.

- [ ] **Step 3: Implement the complete domain model vocabulary**

```python
# src/english_learning/domain/models.py
from datetime import datetime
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
```

Keep `src/english_learning/domain/__init__.py` empty. Import `datetime` only where runtime values are built; Pydantic's `AwareDatetime` enforces timezone awareness in all record fields.

- [ ] **Step 4: Run the schema tests**

Run: `python3 -m pytest tests/test_domain_models.py -v`

Expected: 3 tests pass.

- [ ] **Step 5: Commit the shared contracts**

```bash
git add src/english_learning/domain tests/test_domain_models.py
git commit -m "feat: define English learning domain contracts"
```

---

### Task 3: Atomic Local Repository, Backup, and Recovery

**Files:**
- Create: `src/english_learning/storage/__init__.py`
- Create: `src/english_learning/storage/repository.py`
- Create: `tests/storage/test_repository.py`

**Interfaces:**
- Consumes: `WordbookDocument` and `SavedPaths` from Task 2
- Produces: `LocalRepository(data_dir: Path, backup_limit: int = 10)`, `load_wordbook() -> WordbookDocument`, `save_wordbook(document: WordbookDocument) -> None`, `commit_analysis(kind: Literal["translations", "corrections"], record_id: str, payload: BaseModel, markdown: str, wordbook: WordbookDocument) -> SavedPaths`

- [ ] **Step 1: Write failing repository transaction tests**

```python
# tests/storage/test_repository.py
from datetime import datetime, timezone

import pytest

from english_learning.domain.models import WordbookDocument
from english_learning.storage.repository import LocalRepository


def test_missing_wordbook_returns_empty_document(tmp_path):
    repository = LocalRepository(tmp_path)
    assert repository.load_wordbook() == WordbookDocument()


def test_save_wordbook_creates_backup_of_previous_valid_version(tmp_path):
    repository = LocalRepository(tmp_path)
    repository.save_wordbook(WordbookDocument())
    repository.save_wordbook(WordbookDocument())
    assert len(list((tmp_path / "backups").glob("wordbook-*.json"))) == 1


def test_commit_analysis_removes_reports_when_wordbook_save_fails(tmp_path, monkeypatch):
    repository = LocalRepository(tmp_path)
    repository.save_wordbook(WordbookDocument())

    def fail_save(_document):
        raise OSError("disk full")

    monkeypatch.setattr(repository, "save_wordbook", fail_save)

    with pytest.raises(OSError, match="disk full"):
        repository.commit_analysis(
            "translations",
            "record-1",
            WordbookDocument(),
            "# report\n",
            WordbookDocument(),
        )

    assert list((tmp_path / "translations").glob("record-1.*")) == []


def test_corrupt_wordbook_recovers_latest_valid_backup(tmp_path):
    repository = LocalRepository(tmp_path)
    repository.save_wordbook(WordbookDocument())
    repository.save_wordbook(WordbookDocument())
    (tmp_path / "wordbook.json").write_text("{broken", encoding="utf-8")
    assert repository.load_wordbook() == WordbookDocument()
```

- [ ] **Step 2: Run the repository tests and verify failure**

Run: `python3 -m pytest tests/storage/test_repository.py -v`

Expected: collection fails because `english_learning.storage.repository` does not exist.

- [ ] **Step 3: Implement directory preparation, atomic writes, backups, and rollback**

```python
# src/english_learning/storage/repository.py
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from english_learning.domain.models import SavedPaths, WordbookDocument


class LocalRepository:
    def __init__(self, data_dir: Path, backup_limit: int = 10):
        self.data_dir = data_dir
        self.backup_limit = backup_limit
        self.wordbook_path = data_dir / "wordbook.json"
        self.backup_dir = data_dir / "backups"
        for directory in (data_dir, self.backup_dir, data_dir / "translations", data_dir / "corrections"):
            directory.mkdir(parents=True, exist_ok=True)

    def load_wordbook(self) -> WordbookDocument:
        if not self.wordbook_path.exists():
            return WordbookDocument()
        try:
            return WordbookDocument.model_validate_json(self.wordbook_path.read_text(encoding="utf-8"))
        except (ValidationError, ValueError):
            recovered = self._latest_valid_backup()
            if recovered is None:
                raise RuntimeError("单词本已损坏，且没有可用备份。")
            self._atomic_write_text(self.wordbook_path, recovered.model_dump_json(indent=2))
            return recovered

    def save_wordbook(self, document: WordbookDocument) -> None:
        if self.wordbook_path.exists():
            current = WordbookDocument.model_validate_json(self.wordbook_path.read_text(encoding="utf-8"))
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            self._atomic_write_text(self.backup_dir / f"wordbook-{stamp}.json", current.model_dump_json(indent=2))
            self._prune_backups()
        self._atomic_write_text(self.wordbook_path, document.model_dump_json(indent=2))

    def commit_analysis(
        self,
        kind: Literal["translations", "corrections"],
        record_id: str,
        payload: BaseModel,
        markdown: str,
        wordbook: WordbookDocument,
    ) -> SavedPaths:
        directory = self.data_dir / kind
        json_path = directory / f"{record_id}.json"
        markdown_path = directory / f"{record_id}.md"
        created: list[Path] = []
        try:
            self._atomic_write_text(json_path, payload.model_dump_json(indent=2))
            created.append(json_path)
            self._atomic_write_text(markdown_path, markdown)
            created.append(markdown_path)
            self.save_wordbook(wordbook)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            raise
        return SavedPaths(json_path=str(json_path), markdown_path=str(markdown_path))

    def _atomic_write_text(self, destination: Path, content: str) -> None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent, delete=False) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            temporary = Path(handle.name)
        try:
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)

    def _latest_valid_backup(self) -> WordbookDocument | None:
        for path in sorted(self.backup_dir.glob("wordbook-*.json"), reverse=True):
            try:
                return WordbookDocument.model_validate_json(path.read_text(encoding="utf-8"))
            except (ValidationError, ValueError):
                continue
        return None

    def _prune_backups(self) -> None:
        backups = sorted(self.backup_dir.glob("wordbook-*.json"), reverse=True)
        for path in backups[self.backup_limit :]:
            path.unlink(missing_ok=True)
```

Use distinct microsecond timestamps so two fast saves cannot overwrite the same backup. Keep the public methods synchronous; callers serialize writes with one application-level `asyncio.Lock`.

- [ ] **Step 4: Run the repository tests**

Run: `python3 -m pytest tests/storage/test_repository.py -v`

Expected: 4 tests pass, including recovery and report cleanup.

- [ ] **Step 5: Commit persistence behavior**

```bash
git add src/english_learning/storage tests/storage/test_repository.py
git commit -m "feat: add atomic local data repository"
```

---

### Task 4: Vocabulary Normalization and Deduplicated Insertion

**Files:**
- Create: `src/english_learning/vocabulary/__init__.py`
- Create: `src/english_learning/vocabulary/normalization.py`
- Create: `src/english_learning/vocabulary/service.py`
- Create: `tests/vocabulary/test_normalization.py`
- Create: `tests/vocabulary/test_service.py`

**Interfaces:**
- Consumes: `VocabularyCandidate`, `EntrySource`, `ReviewState`, `WordbookItem`, `WordbookDocument`, and `WriteStats` from Task 2
- Produces: `normalize_english(value: str) -> str` and `VocabularyService.add_candidates(document, candidates, source, now) -> tuple[WordbookDocument, WriteStats]`

- [ ] **Step 1: Write failing normalization and no-overwrite tests**

```python
# tests/vocabulary/test_normalization.py
from english_learning.vocabulary.normalization import normalize_english


def test_normalization_collapses_case_space_unicode_and_terminal_punctuation():
    assert normalize_english("  Ｔake   It Easy！ ") == "take it easy"


def test_normalization_preserves_word_forms():
    assert normalize_english("work") != normalize_english("works")
```

```python
# tests/vocabulary/test_service.py
from datetime import datetime, timezone

from english_learning.domain.models import EntrySource, VocabularyCandidate, VocabularyType, WordbookDocument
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
```

- [ ] **Step 2: Run the vocabulary tests and verify failure**

Run: `python3 -m pytest tests/vocabulary -v`

Expected: collection fails because the vocabulary modules do not exist.

- [ ] **Step 3: Implement the approved English key and append-only service**

```python
# src/english_learning/vocabulary/normalization.py
import re
import unicodedata


_WHITESPACE = re.compile(r"\s+")
_TERMINAL_PUNCTUATION = re.compile(r"[.,!?。！？]+$")


def normalize_english(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip()
    normalized = _WHITESPACE.sub(" ", normalized).casefold()
    return _TERMINAL_PUNCTUATION.sub("", normalized).strip()
```

```python
# src/english_learning/vocabulary/service.py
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
```

- [ ] **Step 4: Run the vocabulary tests**

Run: `python3 -m pytest tests/vocabulary -v`

Expected: 3 tests pass and the original meaning/review state remain unchanged on duplicate input.

- [ ] **Step 5: Commit vocabulary insertion**

```bash
git add src/english_learning/vocabulary tests/vocabulary
git commit -m "feat: add deduplicated local vocabulary service"
```

---

### Task 5: Review Queue and Ebbinghaus Transitions

**Files:**
- Create: `src/english_learning/review/__init__.py`
- Create: `src/english_learning/review/service.py`
- Create: `tests/review/test_service.py`

**Interfaces:**
- Consumes: `PromptSide`, `ReviewCard`, `ReviewResult`, `ReviewStatus`, and `WordbookDocument` from Task 2
- Produces: `ReviewService.create_due_cards(document, now) -> list[ReviewCard]` and `ReviewService.record_result(document, item_id, result, prompt_side, now) -> WordbookDocument`

- [ ] **Step 1: Write failing queue and transition tests**

```python
# tests/review/test_service.py
from datetime import datetime, timedelta, timezone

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
```

- [ ] **Step 2: Run the review tests and verify failure**

Run: `python3 -m pytest tests/review/test_service.py -v`

Expected: collection fails because `english_learning.review.service` does not exist.

- [ ] **Step 3: Implement due sorting, alternating sides, and fixed stages**

```python
# src/english_learning/review/service.py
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

    def create_due_cards(self, document: WordbookDocument, now: datetime) -> list[ReviewCard]:
        due = sorted(
            (
                item for item in document.items
                if item.review.status == ReviewStatus.LEARNING and item.review.next_review_at <= now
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
            cards.append(ReviewCard(item_id=item.id, prompt_side=side, prompt=prompt, answer=answer))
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
        item = next((candidate for candidate in updated.items if candidate.id == item_id), None)
        if item is None:
            raise AppError("word_not_found", "未找到这个词条。", 404)
        review = item.review
        review.last_reviewed_at = now
        review.last_result = result
        review.last_prompt_side = prompt_side
        if result == ReviewResult.REMEMBERED:
            if review.stage == 6:
                review.status = ReviewStatus.MASTERED
            else:
                review.next_review_at = now + timedelta(days=self.intervals[review.stage])
                review.stage += 1
        else:
            review.stage = 0
            review.status = ReviewStatus.LEARNING
            review.next_review_at = now + timedelta(days=1)
        return updated
```

- [ ] **Step 4: Run the review tests**

Run: `python3 -m pytest tests/review/test_service.py -v`

Expected: 3 tests pass, exercising every fixed interval and all failure results.

- [ ] **Step 5: Commit the review domain**

```bash
git add src/english_learning/review tests/review
git commit -m "feat: add fixed interval review scheduling"
```

---

### Task 6: OpenAI-Compatible Structured Model Client

**Files:**
- Create: `src/english_learning/llm/__init__.py`
- Create: `src/english_learning/llm/client.py`
- Create: `tests/llm/test_client.py`

**Interfaces:**
- Consumes: `Settings` from Task 1 and any `type[BaseModel]` response contract from Task 2
- Produces: `StructuredModelClient.complete(system_prompt: str, user_prompt: str, response_type: type[T]) -> T`, `StructuredModelClient.aclose() -> None`, and safe `AppError` codes `model_not_configured`, `model_authentication`, `model_rate_limited`, `model_timeout`, `model_unavailable`, and `model_invalid_response`

- [ ] **Step 1: Write failing success, repair, and secret-safe error tests**

```python
# tests/llm/test_client.py
import httpx
import pytest
from pydantic import BaseModel

from english_learning.api_errors import AppError
from english_learning.llm.client import StructuredModelClient
from english_learning.settings import Settings


class Answer(BaseModel):
    value: str


def settings(tmp_path):
    return Settings(
        data_dir=tmp_path,
        model_base_url="https://model.test/v1",
        model_name="demo-model",
        model_api_key="top-secret",
    )


@pytest.mark.asyncio
async def test_valid_json_is_parsed(tmp_path):
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://model.test/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer top-secret"
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"value":"ok"}'}}]})

    client = StructuredModelClient(settings(tmp_path), httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert await client.complete("system", "user", Answer) == Answer(value="ok")


@pytest.mark.asyncio
async def test_invalid_first_response_gets_one_repair_attempt(tmp_path):
    responses = iter(("not-json", '{"value":"repaired"}'))

    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": next(responses)}}]})

    client = StructuredModelClient(settings(tmp_path), httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert await client.complete("system", "user", Answer) == Answer(value="repaired")


@pytest.mark.asyncio
async def test_authentication_error_never_contains_api_key(tmp_path):
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="bad top-secret")

    client = StructuredModelClient(settings(tmp_path), httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with pytest.raises(AppError) as captured:
        await client.complete("system", "user", Answer)
    assert captured.value.code == "model_authentication"
    assert "top-secret" not in captured.value.message
```

- [ ] **Step 2: Run the model client tests and verify failure**

Run: `python3 -m pytest tests/llm/test_client.py -v`

Expected: collection fails because `english_learning.llm.client` does not exist.

- [ ] **Step 3: Implement compatible HTTP calls and exactly one schema repair**

```python
# src/english_learning/llm/client.py
import json
import re
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from english_learning.api_errors import AppError
from english_learning.settings import Settings


T = TypeVar("T", bound=BaseModel)
_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class StructuredModelClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None):
        self.settings = settings
        self._owns_http_client = http_client is None
        self.http_client = http_client or httpx.AsyncClient(timeout=settings.model_timeout_seconds)

    async def aclose(self) -> None:
        if self._owns_http_client:
            await self.http_client.aclose()

    async def complete(self, system_prompt: str, user_prompt: str, response_type: type[T]) -> T:
        if not self.settings.model_configured:
            raise AppError("model_not_configured", "请先配置模型地址、模型名称和 API Key。")
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        first = await self._request(messages)
        try:
            return self._parse(first, response_type)
        except (json.JSONDecodeError, ValidationError):
            repair_messages = messages + [
                {"role": "assistant", "content": first},
                {
                    "role": "user",
                    "content": "仅返回符合所给 JSON 结构的对象，不要使用 Markdown 代码块，也不要补充解释。",
                },
            ]
            repaired = await self._request(repair_messages)
            try:
                return self._parse(repaired, response_type)
            except (json.JSONDecodeError, ValidationError) as exc:
                raise AppError("model_invalid_response", "模型返回的数据格式无效，请重试。", 502) from exc

    async def _request(self, messages: list[dict[str, str]]) -> str:
        try:
            response = await self.http_client.post(
                f"{self.settings.model_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.model_api_key.get_secret_value()}"},
                json={"model": self.settings.model_name, "messages": messages, "temperature": 0.2},
            )
        except httpx.TimeoutException as exc:
            raise AppError("model_timeout", "模型请求超时，请稍后重试。", 504) from exc
        except httpx.HTTPError as exc:
            raise AppError("model_unavailable", "无法连接模型服务，请检查地址和网络。", 502) from exc
        if response.status_code == 401:
            raise AppError("model_authentication", "模型认证失败，请检查 API Key。", 401)
        if response.status_code == 429:
            raise AppError("model_rate_limited", "模型请求过于频繁，请稍后重试。", 429)
        if response.is_error:
            raise AppError("model_unavailable", "模型服务暂时不可用。", 502)
        try:
            return response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AppError("model_invalid_response", "模型返回的数据格式无效，请重试。", 502) from exc

    @staticmethod
    def _parse(content: str, response_type: type[T]) -> T:
        cleaned = _JSON_FENCE.sub("", content.strip())
        return response_type.model_validate(json.loads(cleaned))
```

Do not include raw upstream response text in exceptions or logs. Call `StructuredModelClient.aclose()` during FastAPI shutdown in Task 9; it closes only an internally created HTTPX client, while injected clients remain owned by their tests.

- [ ] **Step 4: Run the model client tests**

Run: `python3 -m pytest tests/llm/test_client.py -v`

Expected: 3 tests pass and the repair case performs two HTTP requests.

- [ ] **Step 5: Commit the model adapter**

```bash
git add src/english_learning/llm tests/llm
git commit -m "feat: add structured compatible model client"
```

---

### Task 7: Chinese Translation Workflow and API

**Files:**
- Create: `src/english_learning/llm/prompts.py`
- Create: `src/english_learning/reports/__init__.py`
- Create: `src/english_learning/reports/markdown.py`
- Create: `src/english_learning/translation/__init__.py`
- Create: `src/english_learning/translation/service.py`
- Create: `src/english_learning/translation/router.py`
- Create: `tests/translation/test_service.py`
- Create: `tests/translation/test_router.py`
- Modify: `src/english_learning/main.py`

**Interfaces:**
- Consumes: `StructuredModelClient.complete`, `TranslationModelOutput`, `VocabularyService.add_candidates`, and `LocalRepository.commit_analysis`
- Produces: `TranslationService.translate(dialogue: str, now: datetime | None = None) -> TranslationRecord`, `render_translation(record: TranslationRecord) -> str`, and `POST /api/translations` with body `{"dialogue": str}`

- [ ] **Step 1: Write failing workflow and empty-input API tests**

```python
# tests/translation/test_service.py
from datetime import datetime, timezone

import pytest

from english_learning.api_errors import AppError
from english_learning.domain.models import TranslationModelOutput
from english_learning.storage.repository import LocalRepository
from english_learning.translation.service import TranslationService
from english_learning.vocabulary.service import VocabularyService


class FakeModel:
    async def complete(self, _system, _user, response_type):
        assert response_type is TranslationModelOutput
        return response_type.model_validate({
            "pairs": [{"speaker": "小王", "chinese": "你今天有空吗？", "english": "Are you free today?"}],
            "vocabulary": [{
                "english": "be free",
                "chinese": "有空",
                "type": "phrase",
                "example": "Are you free this afternoon?",
            }],
        })


class RewritingModel:
    async def complete(self, _system, _user, response_type):
        return response_type.model_validate({
            "pairs": [{"speaker": "小王", "chinese": "你明天有空吗？", "english": "Are you free tomorrow?"}],
            "vocabulary": [],
        })


@pytest.mark.asyncio
async def test_translation_saves_pairs_markdown_and_new_word(tmp_path):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=FakeModel(),
        repository=repository,
        vocabulary=VocabularyService(id_factory=lambda: "word-1"),
        model_name="demo-model",
        id_factory=lambda: "translation-1",
    )
    record = await service.translate("小王：你今天有空吗？", datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc))

    assert record.stats.model_dump() == {"found": 1, "added": 1, "skipped": 0}
    assert repository.load_wordbook().items[0].english == "be free"
    markdown = (tmp_path / "translations" / "20260822T100000-translation-1.md").read_text(encoding="utf-8")
    assert "小王：你今天有空吗？" in markdown
    assert "Xiao Wang" not in markdown
    assert "Are you free today?" in markdown


@pytest.mark.asyncio
async def test_translation_rejects_rewritten_or_reordered_chinese_before_writing(tmp_path):
    repository = LocalRepository(tmp_path)
    service = TranslationService(
        model=RewritingModel(),
        repository=repository,
        vocabulary=VocabularyService(),
        model_name="demo-model",
    )
    with pytest.raises(AppError, match="模型没有保持中文原句和顺序"):
        await service.translate("小王：你今天有空吗？")
    assert list((tmp_path / "translations").glob("*")) == []
```

```python
# tests/translation/test_router.py
from fastapi.testclient import TestClient


def test_translation_rejects_blank_dialogue(translation_app):
    response = TestClient(translation_app).post("/api/translations", json={"dialogue": "   "})
    assert response.status_code == 422
```

- [ ] **Step 2: Run translation tests and verify failure**

Run: `python3 -m pytest tests/translation -v`

Expected: collection fails because the translation modules and `translation_app` fixture do not exist.

- [ ] **Step 3: Implement the translation prompt, renderer, workflow, router, and fixture**

```python
# src/english_learning/llm/prompts.py
TRANSLATION_SYSTEM_PROMPT = """你是英语教学翻译助手。保持说话人和中文原句顺序，为每条中文生成自然、符合语境的英文。仅提取值得学习的重点单词、固定搭配和地道表达，过滤基础功能词。返回 JSON：pairs 数组包含 speaker、chinese、english；vocabulary 数组包含 english、chinese、type（word 或 phrase）、example。不得改写中文原句。"""


def translation_user_prompt(dialogue: str) -> str:
    return f"请处理以下中文对话：\n\n{dialogue}"
```

```python
# src/english_learning/reports/markdown.py
from english_learning.domain.models import TranslationRecord


def render_translation(record: TranslationRecord) -> str:
    lines = ["# 中英对照", ""]
    for pair in record.pairs:
        chinese = f"{pair.speaker}：{pair.chinese}" if pair.speaker else pair.chinese
        lines.extend((chinese, pair.english, ""))
    lines.extend(("## 重点表达", ""))
    for item in record.vocabulary:
        lines.append(f"- **{item.english}**：{item.chinese} — {item.example}")
    lines.extend(("", "## 写入统计", "", f"发现 {record.stats.found}，新增 {record.stats.added}，跳过重复 {record.stats.skipped}。", ""))
    return "\n".join(lines)
```

```python
# src/english_learning/translation/service.py
import asyncio
from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from english_learning.domain.models import EntrySource, TranslationModelOutput, TranslationRecord
from english_learning.api_errors import AppError
from english_learning.llm.prompts import TRANSLATION_SYSTEM_PROMPT, translation_user_prompt
from english_learning.reports.markdown import render_translation


class TranslationService:
    def __init__(self, model, repository, vocabulary, model_name: str, write_lock=None, id_factory: Callable[[], str] | None = None):
        self.model = model
        self.repository = repository
        self.vocabulary = vocabulary
        self.model_name = model_name
        self.write_lock = write_lock or asyncio.Lock()
        self.id_factory = id_factory or (lambda: uuid4().hex)

    async def translate(self, dialogue: str, now: datetime | None = None) -> TranslationRecord:
        created_at = now or datetime.now().astimezone()
        output = await self.model.complete(
            TRANSLATION_SYSTEM_PROMPT,
            translation_user_prompt(dialogue),
            TranslationModelOutput,
        )
        cursor = 0
        for pair in output.pairs:
            position = dialogue.find(pair.chinese, cursor)
            if position < 0:
                raise AppError(
                    "model_invalid_translation",
                    "模型没有保持中文原句和顺序，请重试。",
                    502,
                )
            cursor = position + len(pair.chinese)
        async with self.write_lock:
            updated, stats = self.vocabulary.add_candidates(
                self.repository.load_wordbook(), output.vocabulary, EntrySource.TRANSLATION, created_at
            )
            record_id = f"{created_at.strftime('%Y%m%dT%H%M%S')}-{self.id_factory()}"
            record = TranslationRecord(
                id=record_id,
                created_at=created_at,
                model=self.model_name,
                original_dialogue=dialogue,
                pairs=output.pairs,
                vocabulary=output.vocabulary,
                stats=stats,
                report_markdown_path=str(self.repository.data_dir / "translations" / f"{record_id}.md"),
            )
            self.repository.commit_analysis(
                "translations", record.id, record, render_translation(record), updated
            )
        return record
```

```python
# src/english_learning/translation/router.py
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
```

In `tests/conftest.py`, add a `translation_app` fixture that creates `Settings(data_dir=tmp_path)`, builds a FastAPI app, and includes `build_translation_router` with a `TranslationService` using `FakeModel`, `LocalRepository`, and `VocabularyService`. In `main.py`, construct the real repository, shared write lock, vocabulary service, model client, and translation service, then include the router.

- [ ] **Step 4: Run translation tests and the backend regression suite**

Run: `python3 -m pytest tests/translation -v`

Expected: service, original-order validation, and blank-input API tests pass.

Run: `python3 -m pytest -q`

Expected: all backend tests pass.

- [ ] **Step 5: Commit the Chinese translation workflow**

```bash
git add src/english_learning/llm/prompts.py src/english_learning/reports src/english_learning/translation src/english_learning/main.py tests
git commit -m "feat: translate and save Chinese dialogue"
```

---
### Task 8: English Correction Workflow and API

**Files:**
- Modify: `src/english_learning/llm/prompts.py`
- Modify: `src/english_learning/reports/markdown.py`
- Create: `src/english_learning/correction/__init__.py`
- Create: `src/english_learning/correction/service.py`
- Create: `src/english_learning/correction/router.py`
- Create: `tests/correction/test_service.py`
- Create: `tests/correction/test_router.py`
- Modify: `src/english_learning/main.py`

**Interfaces:**
- Consumes: `StructuredModelClient.complete`, `CorrectionModelOutput`, `VocabularyService.add_candidates`, `LocalRepository.commit_analysis`, and the shared application write lock
- Produces: `CorrectionService.correct(dialogue: str, now: datetime | None = None) -> CorrectionRecord`, `render_correction(record: CorrectionRecord) -> str`, and `POST /api/corrections` with body `{"dialogue": str}`

- [ ] **Step 1: Write failing corrected-dialogue and no-issue tests**

```python
# tests/correction/test_service.py
from datetime import datetime, timezone

import pytest

from english_learning.correction.service import CorrectionService
from english_learning.domain.models import CorrectionModelOutput
from english_learning.storage.repository import LocalRepository
from english_learning.vocabulary.service import VocabularyService


class FakeCorrectionModel:
    async def complete(self, _system, _user, response_type):
        assert response_type is CorrectionModelOutput
        return response_type.model_validate({
            "corrected_dialogue": "I really like this movie.",
            "issues": [{
                "original": "I very like this movie.",
                "suggestion": "I really like this movie.",
                "explanation": "very 通常不能直接修饰动词 like。",
                "type": "用词",
            }],
            "vocabulary": [{
                "english": "really like",
                "chinese": "非常喜欢",
                "type": "phrase",
                "example": "I really like this movie.",
            }],
        })


@pytest.mark.asyncio
async def test_correction_saves_report_and_vocabulary(tmp_path):
    repository = LocalRepository(tmp_path)
    service = CorrectionService(
        model=FakeCorrectionModel(),
        repository=repository,
        vocabulary=VocabularyService(id_factory=lambda: "word-1"),
        model_name="demo-model",
        id_factory=lambda: "correction-1",
    )
    record = await service.correct(
        "I very like this movie.",
        datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc),
    )

    assert record.corrected_dialogue == "I really like this movie."
    assert repository.load_wordbook().items[0].english == "really like"
    markdown = (tmp_path / "corrections" / "20260822T100000-correction-1.md").read_text(encoding="utf-8")
    assert "very 通常不能直接修饰动词 like" in markdown


@pytest.mark.asyncio
async def test_natural_dialogue_allows_empty_issue_list(tmp_path):
    class NaturalModel:
        async def complete(self, _system, _user, response_type):
            return response_type(
                corrected_dialogue="That sounds great.",
                issues=[],
                vocabulary=[],
            )

    service = CorrectionService(
        model=NaturalModel(),
        repository=LocalRepository(tmp_path),
        vocabulary=VocabularyService(),
        model_name="demo-model",
        id_factory=lambda: "correction-2",
    )
    record = await service.correct("That sounds great.")
    assert record.issues == []
```

```python
# tests/correction/test_router.py
from fastapi.testclient import TestClient


def test_correction_rejects_blank_dialogue(correction_app):
    response = TestClient(correction_app).post("/api/corrections", json={"dialogue": "\n\t"})
    assert response.status_code == 422
```

- [ ] **Step 2: Run correction tests and verify failure**

Run: `python3 -m pytest tests/correction -v`

Expected: collection fails because the correction modules and fixture do not exist.

- [ ] **Step 3: Implement the correction prompt, renderer, workflow, router, and fixture**

```python
# append to src/english_learning/llm/prompts.py
CORRECTION_SYSTEM_PROMPT = """你是英语对话教练。保持原意和语气，只修正必要的语法、用词、搭配、语气或不自然表达。返回 JSON：corrected_dialogue 是完整地道版本；issues 数组每项包含 original、suggestion、explanation 和 type，type 只能是语法、用词、搭配、语气、不自然表达；vocabulary 只包含改进中值得学习的重点单词或短语，每项包含 english、chinese、type（word 或 phrase）、example。自然无误时 issues 可以为空。"""


def correction_user_prompt(dialogue: str) -> str:
    return f"请分析并改进以下英文对话：\n\n{dialogue}"
```

```python
# append to src/english_learning/reports/markdown.py
from english_learning.domain.models import CorrectionRecord


def render_correction(record: CorrectionRecord) -> str:
    lines = ["# 英文对话改进", "", "## 地道版本", "", record.corrected_dialogue, "", "## 问题说明", ""]
    if not record.issues:
        lines.extend(("原文表达自然，没有发现需要修改的问题。", ""))
    for issue in record.issues:
        lines.extend((
            f"### {issue.type.value}",
            "",
            f"- 原文：{issue.original}",
            f"- 建议：{issue.suggestion}",
            f"- 说明：{issue.explanation}",
            "",
        ))
    lines.extend(("## 重点表达", ""))
    for item in record.vocabulary:
        lines.append(f"- **{item.english}**：{item.chinese} — {item.example}")
    lines.extend(("", "## 写入统计", "", f"发现 {record.stats.found}，新增 {record.stats.added}，跳过重复 {record.stats.skipped}。", ""))
    return "\n".join(lines)
```

```python
# src/english_learning/correction/service.py
import asyncio
from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from english_learning.domain.models import CorrectionModelOutput, CorrectionRecord, EntrySource
from english_learning.llm.prompts import CORRECTION_SYSTEM_PROMPT, correction_user_prompt
from english_learning.reports.markdown import render_correction


class CorrectionService:
    def __init__(self, model, repository, vocabulary, model_name: str, write_lock=None, id_factory: Callable[[], str] | None = None):
        self.model = model
        self.repository = repository
        self.vocabulary = vocabulary
        self.model_name = model_name
        self.write_lock = write_lock or asyncio.Lock()
        self.id_factory = id_factory or (lambda: uuid4().hex[:8])

    async def correct(self, dialogue: str, now: datetime | None = None) -> CorrectionRecord:
        created_at = now or datetime.now().astimezone()
        output = await self.model.complete(
            CORRECTION_SYSTEM_PROMPT,
            correction_user_prompt(dialogue),
            CorrectionModelOutput,
        )
        async with self.write_lock:
            updated, stats = self.vocabulary.add_candidates(
                self.repository.load_wordbook(), output.vocabulary, EntrySource.CORRECTION, created_at
            )
            record_id = f"{created_at.strftime('%Y%m%dT%H%M%S')}-{self.id_factory()}"
            record = CorrectionRecord(
                id=record_id,
                created_at=created_at,
                model=self.model_name,
                original_dialogue=dialogue,
                corrected_dialogue=output.corrected_dialogue,
                issues=output.issues,
                vocabulary=output.vocabulary,
                stats=stats,
                report_markdown_path=str(self.repository.data_dir / "corrections" / f"{record_id}.md"),
            )
            self.repository.commit_analysis(
                "corrections", record.id, record, render_correction(record), updated
            )
        return record
```

```python
# src/english_learning/correction/router.py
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
```

Add the `correction_app` fixture with a `FakeCorrectionModel`, `LocalRepository(tmp_path)`, and `VocabularyService`, then include `build_correction_router(service)` in a small FastAPI test app. Compose the production correction service with the same repository, vocabulary service, model client, and write lock already used by translation.

- [ ] **Step 4: Run correction tests and backend regression tests**

Run: `python3 -m pytest tests/correction -v`

Expected: 3 tests pass, including the natural-dialogue case.

Run: `python3 -m pytest -q`

Expected: all backend tests pass.

- [ ] **Step 5: Commit English correction**

```bash
git add src/english_learning/llm/prompts.py src/english_learning/reports/markdown.py src/english_learning/correction src/english_learning/main.py tests
git commit -m "feat: analyze and save English corrections"
```

---

### Task 9: Wordbook Search, Review APIs, and Application Composition

**Files:**
- Create: `src/english_learning/wordbook/__init__.py`
- Create: `src/english_learning/wordbook/router.py`
- Create: `src/english_learning/review/router.py`
- Modify: `src/english_learning/main.py`
- Create: `tests/wordbook/test_router.py`
- Create: `tests/review/test_router.py`
- Create: `tests/test_app_lifecycle.py`

**Interfaces:**
- Consumes: `LocalRepository`, `ReviewService`, `WordbookItem`, `ReviewCard`, `ReviewResult`, `PromptSide`, and the shared `asyncio.Lock`
- Produces: `GET /api/wordbook?query=&type=&status=`, `GET /api/reviews/due`, `POST /api/reviews/{item_id}/result`, and one composed application state containing repository, model client, write lock, and services

- [ ] **Step 1: Write failing search and result-persistence API tests**

```python
# tests/wordbook/test_router.py
from fastapi.testclient import TestClient


def test_wordbook_searches_english_and_chinese_and_filters_status(composed_app, seeded_wordbook):
    client = TestClient(composed_app)
    english = client.get("/api/wordbook", params={"query": "EASY"}).json()
    chinese = client.get("/api/wordbook", params={"query": "放轻松"}).json()
    learning = client.get("/api/wordbook", params={"status": "learning"}).json()

    assert english["total"] == 1
    assert chinese["items"][0]["english"] == "take it easy"
    assert all(item["review"]["status"] == "learning" for item in learning["items"])
```

```python
# tests/review/test_router.py
from fastapi.testclient import TestClient


def test_fuzzy_result_is_saved_and_removed_from_current_due_queue(composed_app, seeded_wordbook):
    client = TestClient(composed_app)
    card = client.get("/api/reviews/due").json()[0]
    response = client.post(
        f"/api/reviews/{card['item_id']}/result",
        json={"result": "fuzzy", "prompt_side": card["prompt_side"]},
    )

    assert response.status_code == 200
    assert response.json()["review"]["stage"] == 0
    assert client.get("/api/reviews/due").json() == []


def test_unknown_review_item_returns_stable_error(composed_app):
    response = TestClient(composed_app).post(
        "/api/reviews/missing/result",
        json={"result": "remembered", "prompt_side": "english"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "word_not_found"
```

- [ ] **Step 2: Run router tests and verify the missing routes**

Run: `python3 -m pytest tests/wordbook/test_router.py tests/review/test_router.py -v`

Expected: collection fails because the routers and composed fixtures do not exist.

- [ ] **Step 3: Implement wordbook query and review mutation routes**

```python
# src/english_learning/wordbook/router.py
from fastapi import APIRouter, Query
from pydantic import BaseModel

from english_learning.domain.models import ReviewStatus, VocabularyType, WordbookItem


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
            items = [item for item in items if needle in item.english.casefold() or needle in item.chinese.casefold()]
        if type is not None:
            items = [item for item in items if item.type == type]
        if status is not None:
            items = [item for item in items if item.review.status == status]
        return WordbookResponse(items=items, total=len(items))

    return router
```

```python
# src/english_learning/review/router.py
import asyncio
from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from english_learning.domain.models import PromptSide, ReviewCard, ReviewResult, WordbookItem


class ReviewResultRequest(BaseModel):
    result: ReviewResult
    prompt_side: PromptSide


def build_review_router(repository, review_service, write_lock: asyncio.Lock, now_provider: Callable[[], datetime] | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/reviews", tags=["review"])
    current_time = now_provider or (lambda: datetime.now().astimezone())

    @router.get("/due", response_model=list[ReviewCard])
    def due_cards() -> list[ReviewCard]:
        return review_service.create_due_cards(repository.load_wordbook(), current_time())

    @router.post("/{item_id}/result", response_model=WordbookItem)
    async def submit_result(item_id: str, request: ReviewResultRequest) -> WordbookItem:
        async with write_lock:
            updated = review_service.record_result(
                repository.load_wordbook(), item_id, request.result, request.prompt_side, current_time()
            )
            repository.save_wordbook(updated)
            return next(item for item in updated.items if item.id == item_id)

    return router
```

Refactor `main.create_app` so one `LocalRepository`, one `asyncio.Lock`, one `VocabularyService`, one `ReviewService`, and one `StructuredModelClient` are created and shared by all routers. Immediately call `repository.load_wordbook()` during app creation so a corrupt file is restored before the UI can accept writes. Store dependencies on `app.state` for integration tests. Use FastAPI lifespan to call `await model_client.aclose()`. Add `seeded_wordbook` and `composed_app` fixtures with a fixed timezone-aware clock so review tests do not depend on wall-clock time.

- [ ] **Step 4: Test APIs and the complete backend**

Run: `python3 -m pytest tests/wordbook tests/review/test_router.py tests/test_app_lifecycle.py -v`

Expected: search, filters, persisted review results, stable 404s, and client shutdown pass.

Run: `python3 -m pytest -q`

Expected: the complete backend suite passes.

- [ ] **Step 5: Commit API composition**

```bash
git add src/english_learning/main.py src/english_learning/wordbook src/english_learning/review/router.py tests
git commit -m "feat: expose wordbook and review APIs"
```

---

### Task 10: React Application Shell and API Client

**Files:**
- Create: `web/package.json`
- Create: `web/package-lock.json`
- Create: `web/tsconfig.json`
- Create: `web/vite.config.ts`
- Create: `web/index.html`
- Create: `web/src/main.tsx`
- Create: `web/src/App.tsx`
- Create: `web/src/styles.css`
- Create: `web/src/api/client.ts`
- Create: `web/src/api/client.test.ts`
- Create: `web/src/api/types.ts`
- Create: `web/src/test/setup.ts`
- Create: `web/src/App.test.tsx`

**Interfaces:**
- Consumes: the API error shape from Task 1 and JSON contracts from Tasks 7–9
- Produces: four-tab `App`, `apiRequest<T>(path: string, init?: RequestInit) -> Promise<T>`, `ApiError`, and TypeScript types mirroring backend response fields

- [ ] **Step 1: Create the frontend package and write failing shell/client tests**

```json
{
  "name": "english-learning-web",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "test": "vitest run",
    "test:watch": "vitest"
  },
  "dependencies": {
    "react": "19.1.1",
    "react-dom": "19.1.1"
  },
  "devDependencies": {
    "@testing-library/jest-dom": "6.8.0",
    "@testing-library/react": "16.3.0",
    "@testing-library/user-event": "14.6.1",
    "@types/react": "19.1.12",
    "@types/react-dom": "19.1.9",
    "@vitejs/plugin-react": "5.0.4",
    "jsdom": "26.1.0",
    "typescript": "5.9.2",
    "vite": "7.1.7",
    "vitest": "3.2.4"
  }
}
```

```tsx
// web/src/App.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";


test("shows the four product areas and switches the active page", async () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "中文对话翻译" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "今日复习" }));
  expect(screen.getByRole("heading", { name: "今日复习" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "英文纠错" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "单词本" })).toBeInTheDocument();
});
```

```ts
// web/src/api/client.test.ts
import { apiRequest, ApiError } from "./client";


test("uses the safe Chinese API error message", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
    JSON.stringify({ error: { code: "model_timeout", message: "模型请求超时，请稍后重试。" } }),
    { status: 504, headers: { "Content-Type": "application/json" } },
  )));
  await expect(apiRequest("/api/test")).rejects.toEqual(
    new ApiError("model_timeout", "模型请求超时，请稍后重试。", 504),
  );
});
```

- [ ] **Step 2: Install packages and run tests to verify missing components**

Run: `npm --prefix web install`

Run: `npm --prefix web test`

Expected: tests fail because `App` and `api/client` do not exist; `package-lock.json` is generated.

- [ ] **Step 3: Implement the app shell, API helper, types, and responsive base styles**

```ts
// web/src/api/client.ts
export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) {
    super(message);
    this.name = "ApiError";
  }
}


export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const body = await response.json();
  if (!response.ok) {
    throw new ApiError(body.error?.code ?? "request_failed", body.error?.message ?? "操作失败，请重试。", response.status);
  }
  return body as T;
}
```

```tsx
// web/src/App.tsx
import { useState } from "react";

type Page = "translation" | "review" | "correction" | "wordbook";
const labels: Record<Page, string> = {
  translation: "中文翻译",
  review: "今日复习",
  correction: "英文纠错",
  wordbook: "单词本",
};


export function App() {
  const [page, setPage] = useState<Page>("translation");
  const headings: Record<Page, string> = {
    translation: "中文对话翻译",
    review: "今日复习",
    correction: "英文对话纠错",
    wordbook: "单词本",
  };
  return (
    <div className="app-shell">
      <header><h1>英语学习助手</h1></header>
      <nav aria-label="主要功能">
        {(Object.keys(labels) as Page[]).map((key) => (
          <button key={key} aria-current={page === key ? "page" : undefined} onClick={() => setPage(key)}>
            {labels[key]}
          </button>
        ))}
      </nav>
      <main><h2>{headings[page]}</h2></main>
    </div>
  );
}
```

```ts
// web/src/api/types.ts
export type VocabularyType = "word" | "phrase";
export type ReviewStatus = "learning" | "mastered";
export type PromptSide = "english" | "chinese";
export type ReviewResult = "remembered" | "fuzzy" | "forgotten" | "mistaken";

export interface VocabularyCandidate {
  english: string;
  chinese: string;
  type: VocabularyType;
  example: string;
}
export interface WriteStats { found: number; added: number; skipped: number }
export interface TranslationPair { speaker: string | null; chinese: string; english: string }
export interface TranslationRecord {
  id: string; created_at: string; model: string; original_dialogue: string;
  pairs: TranslationPair[]; vocabulary: VocabularyCandidate[]; stats: WriteStats; report_markdown_path: string;
}
export interface CorrectionIssue {
  original: string; suggestion: string; explanation: string;
  type: "语法" | "用词" | "搭配" | "语气" | "不自然表达";
}
export interface CorrectionRecord {
  id: string; created_at: string; model: string; original_dialogue: string;
  corrected_dialogue: string; issues: CorrectionIssue[];
  vocabulary: VocabularyCandidate[]; stats: WriteStats; report_markdown_path: string;
}
export interface ReviewCard { item_id: string; prompt_side: PromptSide; prompt: string; answer: string }
export interface ReviewState {
  stage: number; status: ReviewStatus; next_review_at: string;
  last_reviewed_at: string | null; last_result: ReviewResult | null; last_prompt_side: PromptSide | null;
}
export interface WordbookItem {
  id: string; english: string; normalized_english: string; chinese: string;
  type: VocabularyType; example: string; source: "translation" | "correction";
  created_at: string; review: ReviewState;
}
export interface WordbookResponse { items: WordbookItem[]; total: number }
```

```ts
// web/vite.config.ts
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], globals: true },
});
```

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "skipLibCheck": true,
    "esModuleInterop": true,
    "allowSyntheticDefaultImports": true,
    "strict": true,
    "forceConsistentCasingInFileNames": true,
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "types": ["vitest/globals"]
  },
  "include": ["src", "vite.config.ts"]
}
```

Import `@testing-library/jest-dom/vitest` from `src/test/setup.ts`. Add a readable responsive layout with a 44px minimum button height, visible focus states, and a centered content width of 960px.

- [ ] **Step 4: Run frontend tests and production build**

Run: `npm --prefix web test`

Expected: shell and API error tests pass.

Run: `npm --prefix web run build`

Expected: TypeScript succeeds and `web/dist/index.html` is generated.

- [ ] **Step 5: Commit the frontend foundation**

```bash
git add web
git commit -m "chore: bootstrap React learning interface"
```

---

### Task 11: Chinese Translation Page

**Files:**
- Create: `web/src/features/translation/TranslationPage.tsx`
- Create: `web/src/features/translation/TranslationPage.test.tsx`
- Modify: `web/src/App.tsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `POST /api/translations`, `TranslationRecord`, and `apiRequest`
- Produces: input → disabled submit → paired bilingual result → vocabulary/write statistics interaction

- [ ] **Step 1: Write the failing translation-page interaction test**

```tsx
// web/src/features/translation/TranslationPage.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TranslationPage } from "./TranslationPage";


test("submits dialogue and renders alternating Chinese and English with stats", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
    id: "translation-1",
    created_at: "2026-08-22T10:00:00+08:00",
    model: "demo-model",
    original_dialogue: "小王：你今天有空吗？",
    pairs: [{ speaker: "小王", chinese: "你今天有空吗？", english: "Are you free today?" }],
    vocabulary: [{ english: "be free", chinese: "有空", type: "phrase", example: "Are you free today?" }],
    stats: { found: 1, added: 1, skipped: 0 },
    report_markdown_path: "data/translations/20260822T100000-translation-1.md",
  }), { status: 200, headers: { "Content-Type": "application/json" } })));

  render(<TranslationPage />);
  await userEvent.type(screen.getByLabelText("中文对话"), "小王：你今天有空吗？");
  await userEvent.click(screen.getByRole("button", { name: "翻译并保存" }));

  expect(await screen.findByText("Are you free today?")).toBeInTheDocument();
  expect(screen.getByText("小王：你今天有空吗？")).toBeInTheDocument();
  expect(screen.getByText("新增 1 个，跳过 0 个重复词条")).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the focused test and verify failure**

Run: `npm --prefix web test -- TranslationPage.test.tsx`

Expected: test fails because `TranslationPage` does not exist.

- [ ] **Step 3: Implement the translation state and result layout**

```tsx
// web/src/features/translation/TranslationPage.tsx
import { FormEvent, useState } from "react";
import { apiRequest } from "../../api/client";
import type { TranslationRecord } from "../../api/types";


export function TranslationPage() {
  const [dialogue, setDialogue] = useState("");
  const [result, setResult] = useState<TranslationRecord | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!dialogue.trim() || loading) return;
    setLoading(true);
    setError("");
    try {
      setResult(await apiRequest<TranslationRecord>("/api/translations", {
        method: "POST",
        body: JSON.stringify({ dialogue }),
      }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "翻译失败，请重试。");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section>
      <h2>中文对话翻译</h2>
      <form onSubmit={submit}>
        <label htmlFor="chinese-dialogue">中文对话</label>
        <textarea id="chinese-dialogue" value={dialogue} onChange={(event) => setDialogue(event.target.value)} rows={9} />
        <button disabled={!dialogue.trim() || loading}>{loading ? "正在翻译…" : "翻译并保存"}</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {result && <div className="result-panel">
        <h3>中英对照</h3>
        {result.pairs.map((pair, index) => <div className="dialogue-pair" key={`${pair.chinese}-${index}`}>
          <p>{pair.speaker ? `${pair.speaker}：` : ""}{pair.chinese}</p>
          <p lang="en">{pair.english}</p>
        </div>)}
        <h3>重点表达</h3>
        <ul>{result.vocabulary.map((item) => <li key={item.english}><strong>{item.english}</strong>：{item.chinese}</li>)}</ul>
        <p>新增 {result.stats.added} 个，跳过 {result.stats.skipped} 个重复词条</p>
        <p>本地报告：<code>{result.report_markdown_path}</code></p>
      </div>}
    </section>
  );
}
```

Replace the translation placeholder in `App` with `<TranslationPage />`. Add styles for the textarea, bilingual pairs, loading/disabled state, alert, result panel, and mobile stacking.

- [ ] **Step 4: Run translation UI tests and the frontend suite**

Run: `npm --prefix web test -- TranslationPage.test.tsx`

Expected: the interaction test passes.

Run: `npm --prefix web test`

Expected: all frontend tests pass.

- [ ] **Step 5: Commit the translation page**

```bash
git add web/src
git commit -m "feat: add Chinese translation page"
```

---

### Task 12: English Correction Page

**Files:**
- Create: `web/src/features/correction/CorrectionPage.tsx`
- Create: `web/src/features/correction/CorrectionPage.test.tsx`
- Modify: `web/src/App.tsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `POST /api/corrections`, `CorrectionRecord`, and `apiRequest`
- Produces: input → corrected full dialogue → classified issues → vocabulary/write statistics interaction

- [ ] **Step 1: Write the failing correction-page test**

```tsx
// web/src/features/correction/CorrectionPage.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CorrectionPage } from "./CorrectionPage";


test("renders the natural rewrite before issue explanations", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
    id: "correction-1",
    created_at: "2026-08-22T10:00:00+08:00",
    model: "demo-model",
    original_dialogue: "I very like it.",
    corrected_dialogue: "I really like it.",
    issues: [{ original: "I very like it.", suggestion: "I really like it.", explanation: "really 修饰动词。", type: "用词" }],
    vocabulary: [{ english: "really like", chinese: "非常喜欢", type: "phrase", example: "I really like it." }],
    stats: { found: 1, added: 1, skipped: 0 },
    report_markdown_path: "data/corrections/20260822T100000-correction-1.md",
  }), { status: 200, headers: { "Content-Type": "application/json" } })));

  render(<CorrectionPage />);
  await userEvent.type(screen.getByLabelText("英文对话"), "I very like it.");
  await userEvent.click(screen.getByRole("button", { name: "分析并保存" }));

  expect(await screen.findByRole("heading", { name: "地道版本" })).toBeInTheDocument();
  expect(screen.getByText("I really like it.")).toBeInTheDocument();
  expect(screen.getByText("really 修饰动词。")).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the focused correction test and verify failure**

Run: `npm --prefix web test -- CorrectionPage.test.tsx`

Expected: test fails because `CorrectionPage` does not exist.

- [ ] **Step 3: Implement corrected dialogue, issues, empty state, and statistics**

```tsx
// web/src/features/correction/CorrectionPage.tsx
import { FormEvent, useState } from "react";
import { apiRequest } from "../../api/client";
import type { CorrectionRecord } from "../../api/types";


export function CorrectionPage() {
  const [dialogue, setDialogue] = useState("");
  const [result, setResult] = useState<CorrectionRecord | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!dialogue.trim() || loading) return;
    setLoading(true);
    setError("");
    try {
      setResult(await apiRequest<CorrectionRecord>("/api/corrections", {
        method: "POST",
        body: JSON.stringify({ dialogue }),
      }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "分析失败，请重试。");
    } finally {
      setLoading(false);
    }
  }

  return <section>
    <h2>英文对话纠错</h2>
    <form onSubmit={submit}>
      <label htmlFor="english-dialogue">英文对话</label>
      <textarea id="english-dialogue" lang="en" rows={9} value={dialogue} onChange={(event) => setDialogue(event.target.value)} />
      <button disabled={!dialogue.trim() || loading}>{loading ? "正在分析…" : "分析并保存"}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div className="result-panel">
      <h3>地道版本</h3><p lang="en">{result.corrected_dialogue}</p>
      <h3>问题说明</h3>
      {result.issues.length === 0 && <p>原文表达自然，没有发现需要修改的问题。</p>}
      {result.issues.map((issue, index) => <article className="issue-card" key={`${issue.original}-${index}`}>
        <span className="issue-type">{issue.type}</span>
        <p>原文：<span lang="en">{issue.original}</span></p>
        <p>建议：<span lang="en">{issue.suggestion}</span></p>
        <p>说明：{issue.explanation}</p>
      </article>)}
      <h3>重点表达</h3>
      <ul>{result.vocabulary.map((item) => <li key={item.english}><strong>{item.english}</strong>：{item.chinese}</li>)}</ul>
      <p>新增 {result.stats.added} 个，跳过 {result.stats.skipped} 个重复词条</p>
      <p>本地报告：<code>{result.report_markdown_path}</code></p>
    </div>}
  </section>;
}
```

Wire this page into the correction tab and add issue-card/type styling that remains readable on narrow screens.

- [ ] **Step 4: Run correction UI tests and the frontend suite**

Run: `npm --prefix web test -- CorrectionPage.test.tsx`

Expected: the focused test passes.

Run: `npm --prefix web test`

Expected: all frontend tests pass.

- [ ] **Step 5: Commit the correction page**

```bash
git add web/src
git commit -m "feat: add English correction page"
```

---

### Task 13: Review Card State Machine

**Files:**
- Create: `web/src/features/review/ReviewPage.tsx`
- Create: `web/src/features/review/ReviewPage.test.tsx`
- Modify: `web/src/App.tsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `GET /api/reviews/due`, `POST /api/reviews/{item_id}/result`, `ReviewCard`, and `apiRequest`
- Produces: one-card-at-a-time review UI with concealed answer, delayed remembered submission, immediate failure submission, answer reveal, Next-only failed state, and session statistics

- [ ] **Step 1: Write failing tests for fuzzy reveal and remembered confirmation**

```tsx
// web/src/features/review/ReviewPage.test.tsx
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReviewPage } from "./ReviewPage";


const cards = [
  { item_id: "word-1", prompt_side: "chinese", prompt: "放轻松", answer: "take it easy" },
  { item_id: "word-2", prompt_side: "english", prompt: "be free", answer: "有空" },
];


function installFetch() {
  const calls: Array<{ url: string; body?: string }> = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, body: init?.body as string | undefined });
    if (url === "/api/reviews/due") {
      return new Response(JSON.stringify(cards), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    return new Response(JSON.stringify({ id: "saved" }), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}


test("fuzzy reveals the answer, records immediately, and leaves only Next", async () => {
  const calls = installFetch();
  render(<ReviewPage />);
  expect(await screen.findByText("放轻松")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "模糊" }));

  expect(await screen.findByText("take it easy")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "下一个" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "已记住" })).not.toBeInTheDocument();
  expect(JSON.parse(calls.at(-1)?.body ?? "{}").result).toBe("fuzzy");

  await userEvent.click(screen.getByRole("button", { name: "下一个" }));
  expect(screen.getByText("be free")).toBeInTheDocument();
});


test("remembered is not submitted until Next and can be changed to mistaken", async () => {
  const calls = installFetch();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await userEvent.click(screen.getByRole("button", { name: "已记住" }));
  expect(screen.getByText("take it easy")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "记错了" })).toBeInTheDocument();
  expect(calls).toHaveLength(1);

  await userEvent.click(screen.getByRole("button", { name: "记错了" }));
  await waitFor(() => expect(calls).toHaveLength(2));
  expect(JSON.parse(calls[1].body ?? "{}").result).toBe("mistaken");
  expect(screen.getByRole("button", { name: "下一个" })).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the focused tests and verify failure**

Run: `npm --prefix web test -- ReviewPage.test.tsx`

Expected: tests fail because `ReviewPage` does not exist.

- [ ] **Step 3: Implement the explicit card states and result timing**

```tsx
// web/src/features/review/ReviewPage.tsx
import { useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import type { ReviewCard, ReviewResult } from "../../api/types";


type CardState = "question" | "remembered-reveal" | "failed-reveal";
type Counts = { remembered: number; fuzzy: number; failed: number };


export function ReviewPage() {
  const [cards, setCards] = useState<ReviewCard[]>([]);
  const [index, setIndex] = useState(0);
  const [state, setState] = useState<CardState>("question");
  const [counts, setCounts] = useState<Counts>({ remembered: 0, fuzzy: 0, failed: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const card = cards[index];

  useEffect(() => {
    apiRequest<ReviewCard[]>("/api/reviews/due")
      .then(setCards)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "无法加载今日复习。"))
      .finally(() => setLoading(false));
  }, []);

  async function save(result: ReviewResult) {
    await apiRequest(`/api/reviews/${card.item_id}/result`, {
      method: "POST",
      body: JSON.stringify({ result, prompt_side: card.prompt_side }),
    });
  }

  async function fail(result: "fuzzy" | "forgotten" | "mistaken") {
    try {
      await save(result);
      setCounts((current) => result === "fuzzy"
        ? { ...current, fuzzy: current.fuzzy + 1 }
        : { ...current, failed: current.failed + 1 });
      setState("failed-reveal");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "保存复习结果失败。")
    }
  }

  async function next() {
    try {
      if (state === "remembered-reveal") {
        await save("remembered");
        setCounts((current) => ({ ...current, remembered: current.remembered + 1 }));
      }
      setIndex((current) => current + 1);
      setState("question");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "保存复习结果失败。")
    }
  }

  if (loading) return <p>正在加载今日复习…</p>;
  if (error) return <p role="alert">{error}</p>;
  if (!card) return <section><h2>今日复习</h2><p>今日任务已完成。</p><p>已记住 {counts.remembered}，模糊 {counts.fuzzy}，未记住或记错 {counts.failed}。</p></section>;

  return <section className="review-page">
    <h2>今日复习</h2>
    <p>进度 {index + 1} / {cards.length}</p>
    <div className="review-card">
      <p className="review-prompt">{card.prompt}</p>
      {state !== "question" && <p className="review-answer">{card.answer}</p>}
    </div>
    <div className="review-actions">
      {state === "question" && <>
        <button onClick={() => setState("remembered-reveal")}>已记住</button>
        <button onClick={() => fail("fuzzy")}>模糊</button>
        <button onClick={() => fail("forgotten")}>不记得</button>
      </>}
      {state === "remembered-reveal" && <>
        <button onClick={() => fail("mistaken")}>记错了</button>
        <button onClick={next}>下一个</button>
      </>}
      {state === "failed-reveal" && <button onClick={next}>下一个</button>}
    </div>
  </section>;
}
```

Use the `ReviewResult` union already defined in `api/types.ts`. Wire the page into the review tab. Style the prompt and answer as visually distinct card halves while keeping button labels and focus order unchanged.

- [ ] **Step 4: Run review UI tests, then all frontend tests**

Run: `npm --prefix web test -- ReviewPage.test.tsx`

Expected: both card-state tests pass.

Run: `npm --prefix web test`

Expected: all frontend tests pass.

- [ ] **Step 5: Commit the review UI**

```bash
git add web/src
git commit -m "feat: add reveal-and-confirm review cards"
```

---

### Task 14: Read-Only Searchable Wordbook Page

**Files:**
- Create: `web/src/features/wordbook/WordbookPage.tsx`
- Create: `web/src/features/wordbook/WordbookPage.test.tsx`
- Modify: `web/src/App.tsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `GET /api/wordbook`, `WordbookResponse`, and `apiRequest`
- Produces: read-only English/Chinese search, word/phrase filter, learning/mastered filter, and visible schedule metadata

- [ ] **Step 1: Write the failing search/filter display test**

```tsx
// web/src/features/wordbook/WordbookPage.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { WordbookPage } from "./WordbookPage";


test("sends search and filters and renders review metadata", async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    total: 1,
    items: [{
      id: "word-1",
      english: "take it easy",
      normalized_english: "take it easy",
      chinese: "放轻松",
      type: "phrase",
      example: "Take it easy.",
      source: "translation",
      created_at: "2026-08-22T10:00:00+08:00",
      review: {
        stage: 2,
        status: "learning",
        next_review_at: "2026-08-24T10:00:00+08:00",
        last_reviewed_at: null,
        last_result: null,
        last_prompt_side: null,
      },
    }],
  }), { status: 200, headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);

  render(<WordbookPage />);
  await screen.findByText("take it easy");
  await userEvent.type(screen.getByLabelText("搜索单词本"), "easy");
  await userEvent.selectOptions(screen.getByLabelText("类型"), "phrase");
  await userEvent.click(screen.getByRole("button", { name: "查询" }));

  expect(String(fetchMock.mock.calls.at(-1)?.[0])).toContain("query=easy");
  expect(String(fetchMock.mock.calls.at(-1)?.[0])).toContain("type=phrase");
  expect(screen.getByText("阶段 2")).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the focused wordbook test and verify failure**

Run: `npm --prefix web test -- WordbookPage.test.tsx`

Expected: test fails because `WordbookPage` does not exist.

- [ ] **Step 3: Implement explicit query submission and read-only cards**

```tsx
// web/src/features/wordbook/WordbookPage.tsx
import { FormEvent, useEffect, useState } from "react";
import { apiRequest } from "../../api/client";
import type { WordbookResponse } from "../../api/types";


export function WordbookPage() {
  const [query, setQuery] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [data, setData] = useState<WordbookResponse>({ items: [], total: 0 });
  const [error, setError] = useState("");

  async function load() {
    const parameters = new URLSearchParams();
    if (query.trim()) parameters.set("query", query.trim());
    if (type) parameters.set("type", type);
    if (status) parameters.set("status", status);
    try {
      setError("");
      setData(await apiRequest<WordbookResponse>(`/api/wordbook?${parameters.toString()}`));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "无法读取单词本。")
    }
  }

  useEffect(() => { void load(); }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    void load();
  }

  return <section>
    <h2>单词本</h2>
    <form className="wordbook-filters" onSubmit={submit}>
      <label>搜索单词本<input value={query} onChange={(event) => setQuery(event.target.value)} /></label>
      <label>类型<select value={type} onChange={(event) => setType(event.target.value)}>
        <option value="">全部</option><option value="word">单词</option><option value="phrase">短语</option>
      </select></label>
      <label>状态<select value={status} onChange={(event) => setStatus(event.target.value)}>
        <option value="">全部</option><option value="learning">学习中</option><option value="mastered">已掌握</option>
      </select></label>
      <button>查询</button>
    </form>
    {error && <p role="alert">{error}</p>}
    <p>共 {data.total} 个词条</p>
    <div className="wordbook-grid">{data.items.map((item) => <article key={item.id} className="word-card">
      <h3 lang="en">{item.english}</h3><p>{item.chinese}</p><p lang="en">{item.example}</p>
      <p>{item.type === "phrase" ? "短语" : "单词"} · {item.review.status === "mastered" ? "已掌握" : `阶段 ${item.review.stage}`}</p>
      {item.review.status === "learning" && <p>下次复习：{new Date(item.review.next_review_at).toLocaleString()}</p>}
    </article>)}</div>
  </section>;
}
```

Wire the page into the wordbook tab and add responsive filter/grid styling. Keep the page read-only; no edit or delete controls are introduced.

- [ ] **Step 4: Run wordbook UI tests and a production build**

Run: `npm --prefix web test -- WordbookPage.test.tsx`

Expected: the search/filter test passes.

Run: `npm --prefix web test && npm --prefix web run build`

Expected: all tests and the TypeScript production build pass.

- [ ] **Step 5: Commit the wordbook page**

```bash
git add web/src
git commit -m "feat: add searchable local wordbook page"
```

---

### Task 15: Static Serving, One-Command Launch, Documentation, and Whole-System Verification

**Files:**
- Create: `run.py`
- Create: `README.md`
- Modify: `src/english_learning/settings.py`
- Modify: `src/english_learning/main.py`
- Create: `tests/test_static_app.py`
- Create: `tests/test_end_to_end.py`
- Create: `tests/test_launcher.py`

**Interfaces:**
- Consumes: the complete backend, `web/dist`, and `Settings.load`
- Produces: `python3 run.py` startup, SPA fallback that never intercepts `/api/*`, documented model configuration, and a mocked full-system acceptance test

- [ ] **Step 1: Write failing static-serving, launcher, and workflow tests**

```python
# tests/test_static_app.py
from fastapi.testclient import TestClient

from english_learning.main import create_app
from english_learning.settings import Settings


def test_built_spa_serves_root_and_client_routes_without_intercepting_api(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<main>English Learning App</main>", encoding="utf-8")
    app = create_app(Settings(data_dir=tmp_path / "data", frontend_dist=dist))
    client = TestClient(app)

    assert "English Learning App" in client.get("/").text
    assert "English Learning App" in client.get("/wordbook").text
    assert client.get("/api/health").headers["content-type"].startswith("application/json")
    assert client.get("/api/missing").headers["content-type"].startswith("application/json")
```

```python
# tests/test_launcher.py
import pytest

from run import require_frontend


def test_launcher_explains_how_to_build_missing_frontend(tmp_path):
    with pytest.raises(SystemExit, match="npm --prefix web run build"):
        require_frontend(tmp_path / "missing-dist")
```

```python
# tests/test_end_to_end.py
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from english_learning.domain.models import CorrectionModelOutput, TranslationModelOutput
from english_learning.main import create_app
from english_learning.settings import Settings


NOW = datetime(2026, 8, 22, 10, 0, tzinfo=timezone.utc)


class WorkflowModel:
    async def complete(self, _system, _user, response_type):
        if response_type is TranslationModelOutput:
            return response_type.model_validate({
                "pairs": [{"speaker": "小王", "chinese": "你有空吗？", "english": "Are you free?"}],
                "vocabulary": [{"english": "be free", "chinese": "有空", "type": "phrase", "example": "Are you free?"}],
            })
        if response_type is CorrectionModelOutput:
            return response_type.model_validate({
                "corrected_dialogue": "I really like it.",
                "issues": [{"original": "I very like it.", "suggestion": "I really like it.", "explanation": "really 修饰动词。", "type": "用词"}],
                "vocabulary": [{"english": "really like", "chinese": "非常喜欢", "type": "phrase", "example": "I really like it."}],
            })
        raise AssertionError(f"unexpected response type: {response_type}")


def test_translation_correction_wordbook_and_review_survive_restart(tmp_path):
    settings = Settings(data_dir=tmp_path, model_base_url="https://model.test/v1", model_name="demo", model_api_key="key")
    app = create_app(settings, model_client=WorkflowModel(), now_provider=lambda: NOW)
    with TestClient(app) as client:
        assert client.post("/api/translations", json={"dialogue": "小王：你有空吗？"}).status_code == 200
        assert client.post("/api/corrections", json={"dialogue": "I very like it."}).status_code == 200
        assert client.get("/api/wordbook").json()["total"] == 2
        cards = client.get("/api/reviews/due").json()
        assert len(cards) == 2
        for card in cards:
            result = "fuzzy" if card["item_id"] == cards[0]["item_id"] else "remembered"
            assert client.post(
                f"/api/reviews/{card['item_id']}/result",
                json={"result": result, "prompt_side": card["prompt_side"]},
            ).status_code == 200
    restarted = create_app(settings, model_client=WorkflowModel(), now_provider=lambda: NOW)
    with TestClient(restarted) as client:
        assert client.get("/api/wordbook").json()["total"] == 2
        assert client.get("/api/reviews/due").json() == []
    assert len(list((tmp_path / "translations").glob("*.json"))) == 1
    assert len(list((tmp_path / "translations").glob("*.md"))) == 1
    assert len(list((tmp_path / "corrections").glob("*.json"))) == 1
    assert len(list((tmp_path / "corrections").glob("*.md"))) == 1
```

- [ ] **Step 2: Run the new acceptance tests and verify missing launch/static behavior**

Run: `python3 -m pytest tests/test_static_app.py tests/test_launcher.py tests/test_end_to_end.py -v`

Expected: tests fail because `frontend_dist`, model injection, SPA serving, and `run.py` are not implemented.

- [ ] **Step 3: Serve the SPA, implement the launcher, and document exact setup**

```python
# add to src/english_learning/settings.py
frontend_dist: Path = Path("web/dist")
```

```python
# add after all API routers in src/english_learning/main.py
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def install_frontend(app: FastAPI, frontend_dist: Path) -> None:
    assets = frontend_dist / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{client_path:path}", include_in_schema=False)
    def spa_fallback(client_path: str):
        if client_path == "api" or client_path.startswith("api/"):
            raise AppError("not_found", "接口不存在。", 404)
        index = frontend_dist / "index.html"
        if not index.exists():
            raise AppError("frontend_not_built", "前端尚未构建，请先运行 npm --prefix web run build。", 503)
        return FileResponse(index)
```

Call `install_frontend` only after all API routers are included so `/api/*` keeps API semantics. Update `create_app` to accept keyword-only `model_client=None` and `now_provider=None`, using injected values in tests and production defaults otherwise.

```python
# run.py
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

from english_learning.main import create_app
from english_learning.settings import Settings


def require_frontend(frontend_dist: Path) -> None:
    if not (frontend_dist / "index.html").exists():
        raise SystemExit("前端尚未构建，请运行：npm --prefix web run build")


def open_browser_when_ready(url: str) -> None:
    health_url = f"{url}/api/health"
    for _attempt in range(100):
        try:
            with urllib.request.urlopen(health_url, timeout=0.2) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.1)


def main() -> None:
    settings = Settings.load()
    require_frontend(settings.frontend_dist)
    app = create_app(settings)
    browser_thread = threading.Thread(
        target=open_browser_when_ready,
        args=("http://127.0.0.1:8000",),
        daemon=True,
    )
    browser_thread.start()
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    main()
```

Write `README.md` with these exact user flows:

1. Create `.venv`, install `.[dev]`, run `npm --prefix web install`, and run `npm --prefix web run build` once.
2. Create `data/config.json` containing `{"model_base_url":"https://provider.example/v1","model_name":"provider-model"}` and set `LLM_API_KEY` in the local shell.
3. Start daily use with `.venv/bin/python run.py`.
4. Explain `data/wordbook.json`, report folders, backups, and that submitted dialogue leaves the computer only for the configured model provider.
5. Explain recovery behavior and that `data/` is excluded from Git.

- [ ] **Step 4: Run fresh whole-system verification**

Run: `python3 -m pytest -q`

Expected: every backend test passes, including workflow restart and transaction recovery.

Run: `npm --prefix web test`

Expected: every frontend interaction test passes.

Run: `npm --prefix web run build`

Expected: TypeScript and Vite build succeed and `web/dist/index.html` exists.

Run: `.venv/bin/python run.py`

Expected: FastAPI listens only on `127.0.0.1:8000`, the default browser opens, `/api/health` returns JSON, and the four-page React shell loads. Stop the manual smoke test with Ctrl-C after verifying these conditions.

- [ ] **Step 5: Commit the runnable application and acceptance coverage**

```bash
git add run.py README.md src/english_learning/settings.py src/english_learning/main.py tests
git commit -m "feat: deliver runnable local English learning system"
```

---

## Spec Coverage Map

- Architecture, single-user scope, local-only binding, configuration, and secret handling: Tasks 1, 6, 9, and 15.
- JSON/Markdown schemas, timezone-aware records, and stable shared contracts: Tasks 2, 3, 7, and 8.
- Atomic writes, report cleanup, backup pruning, and corrupt-wordbook recovery: Task 3, with whole-system regression in Task 15.
- Learning-worthy vocabulary extraction and English-key deduplication without overwriting progress: Tasks 4, 7, and 8.
- Chinese sentence-pair translation and readable report: Tasks 7 and 11.
- English correction, issue categories, natural no-error result, and readable report: Tasks 8 and 12.
- Due ordering, prompt-side alternation, 1/2/4/7/15/30 transitions, mastery, and three reset outcomes: Tasks 5, 9, and 13.
- Required card interaction, including fuzzy/forgotten answer reveal and Next-only state: Task 13.
- Read-only searchable/filterable wordbook: Tasks 9 and 14.
- Stable Chinese API errors, no partial model writes, one format repair, and loading/duplicate-submit protection: Tasks 1, 3, 6, 7, 8, 11, and 12.
- One-command daily startup, SPA fallback, persistence across restart, and final acceptance verification: Task 15.
