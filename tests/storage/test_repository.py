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
