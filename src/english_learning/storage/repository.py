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
        for directory in (
            data_dir,
            self.backup_dir,
            data_dir / "translations",
            data_dir / "corrections",
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def load_wordbook(self) -> WordbookDocument:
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
