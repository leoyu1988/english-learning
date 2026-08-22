import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from english_learning.domain.models import SavedPaths, WordbookDocument


class PersistenceError(Exception):
    """A local storage operation failed for a non-domain reason."""


@contextmanager
def persistence_boundary() -> Iterator[None]:
    try:
        yield
    except PersistenceError:
        raise
    except OSError as exc:
        raise PersistenceError("local persistence operation failed") from exc


class LocalRepository:
    def __init__(self, data_dir: Path, backup_limit: int = 10):
        self.data_dir = data_dir
        self.backup_limit = backup_limit
        self.wordbook_path = data_dir / "wordbook.json"
        self.backup_dir = data_dir / "backups"
        for directory in (
            data_dir,
            self.backup_dir,
            data_dir / "translations",
            data_dir / "corrections",
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def load_wordbook(self) -> WordbookDocument:
        with persistence_boundary():
            if not self.wordbook_path.exists():
                return WordbookDocument()
            try:
                return WordbookDocument.model_validate_json(
                    self.wordbook_path.read_text(encoding="utf-8")
                )
            except (ValidationError, ValueError):
                recovered = self._latest_valid_backup()
                if recovered is None:
                    raise RuntimeError("单词本已损坏，且没有可用备份。")
                self._atomic_write_text(
                    self.wordbook_path, recovered.model_dump_json(indent=2)
                )
                return recovered

    def save_wordbook(self, document: WordbookDocument) -> None:
        with persistence_boundary():
            if self.wordbook_path.exists():
                current = WordbookDocument.model_validate_json(
                    self.wordbook_path.read_text(encoding="utf-8")
                )
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                self._atomic_write_text(
                    self.backup_dir / f"wordbook-{stamp}.json",
                    current.model_dump_json(indent=2),
                )
                self._prune_backups()
            self._atomic_write_text(
                self.wordbook_path, document.model_dump_json(indent=2)
            )

    def commit_analysis(
        self,
        kind: Literal["translations", "corrections"],
        record_id: str,
        payload: BaseModel,
        markdown: str,
        wordbook: WordbookDocument,
    ) -> SavedPaths:
        json_path, markdown_path = self._analysis_paths(kind, record_id)
        if any(
            path.exists() or path.is_symlink()
            for path in (json_path, markdown_path)
        ):
            raise FileExistsError(f"Reports already exist for record_id: {record_id}")
        with persistence_boundary():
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

    def _analysis_paths(
        self, kind: str, record_id: str
    ) -> tuple[Path, Path]:
        if kind not in {"translations", "corrections"}:
            raise ValueError("kind must be 'translations' or 'corrections'")
        if (
            not record_id
            or record_id in {".", ".."}
            or "/" in record_id
            or "\\" in record_id
            or Path(record_id).name != record_id
        ):
            raise ValueError("record_id must be a safe single path component")

        directory = self.data_dir / kind
        resolved_data_dir = self.data_dir.resolve()
        resolved_directory = directory.resolve()
        if resolved_directory.parent != resolved_data_dir:
            raise ValueError("report directory must be a direct child of data_dir")

        json_path = directory / f"{record_id}.json"
        markdown_path = directory / f"{record_id}.md"
        if any(
            path.resolve().parent != resolved_directory
            for path in (json_path, markdown_path)
        ):
            raise ValueError("report paths must be direct children of the report directory")
        return json_path, markdown_path

    def _atomic_write_text(self, destination: Path, content: str) -> None:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=destination.parent, delete=False
        ) as handle:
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
                return WordbookDocument.model_validate_json(
                    path.read_text(encoding="utf-8")
                )
            except (ValidationError, ValueError):
                continue
        return None

    def _prune_backups(self) -> None:
        backups = sorted(self.backup_dir.glob("wordbook-*.json"), reverse=True)
        for path in backups[self.backup_limit :]:
            path.unlink(missing_ok=True)
