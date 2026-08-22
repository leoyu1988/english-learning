import pytest
from pydantic import BaseModel

from english_learning.domain.models import WordbookDocument
from english_learning.storage.repository import LocalRepository, PersistenceError


class AnalysisPayload(BaseModel):
    value: str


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

    with pytest.raises(PersistenceError) as raised:
        repository.commit_analysis(
            "translations",
            "record-1",
            WordbookDocument(),
            "# report\n",
            WordbookDocument(),
        )

    assert isinstance(raised.value.__cause__, OSError)
    assert str(raised.value.__cause__) == "disk full"
    assert list((tmp_path / "translations").glob("record-1.*")) == []


def test_save_wordbook_wraps_filesystem_error_as_persistence_error(
    tmp_path, monkeypatch
):
    repository = LocalRepository(tmp_path)

    def fail_write(_destination, _content):
        raise OSError("read-only filesystem")

    monkeypatch.setattr(repository, "_atomic_write_text", fail_write)

    with pytest.raises(PersistenceError) as raised:
        repository.save_wordbook(WordbookDocument())

    assert isinstance(raised.value.__cause__, OSError)
    assert str(raised.value.__cause__) == "read-only filesystem"
    assert not repository.wordbook_path.exists()


def test_corrupt_wordbook_recovers_latest_valid_backup(tmp_path):
    repository = LocalRepository(tmp_path)
    repository.save_wordbook(WordbookDocument())
    repository.save_wordbook(WordbookDocument())
    (tmp_path / "wordbook.json").write_text("{broken", encoding="utf-8")
    assert repository.load_wordbook() == WordbookDocument()


def test_corrupt_wordbook_without_backup_keeps_recovery_error(tmp_path):
    repository = LocalRepository(tmp_path)
    repository.wordbook_path.write_text("{broken", encoding="utf-8")

    with pytest.raises(RuntimeError, match="单词本已损坏"):
        repository.load_wordbook()


def test_commit_analysis_rejects_invalid_kind_before_writing(tmp_path):
    repository = LocalRepository(tmp_path)

    with pytest.raises(ValueError, match="kind"):
        repository.commit_analysis(
            "backups",
            "record-1",
            AnalysisPayload(value="payload"),
            "# report\n",
            WordbookDocument(),
        )

    assert list((tmp_path / "backups").glob("record-1.*")) == []


def test_commit_analysis_rejects_traversal_id_without_touching_wordbook(tmp_path):
    repository = LocalRepository(tmp_path)
    repository.save_wordbook(WordbookDocument())
    original_wordbook = repository.wordbook_path.read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="record_id"):
        repository.commit_analysis(
            "translations",
            "../wordbook",
            AnalysisPayload(value="payload"),
            "# report\n",
            WordbookDocument(),
        )

    assert repository.wordbook_path.read_text(encoding="utf-8") == original_wordbook
    assert not (tmp_path / "wordbook.md").exists()


def test_commit_analysis_rejects_absolute_id_without_writing_outside_reports(tmp_path):
    repository = LocalRepository(tmp_path)
    outside_record_id = str(tmp_path.parent / "outside-report")
    outside_json = tmp_path.parent / "outside-report.json"
    outside_markdown = tmp_path.parent / "outside-report.md"

    with pytest.raises(ValueError, match="record_id"):
        repository.commit_analysis(
            "translations",
            outside_record_id,
            AnalysisPayload(value="payload"),
            "# report\n",
            WordbookDocument(),
        )

    assert not outside_json.exists()
    assert not outside_markdown.exists()


def test_commit_analysis_rejects_report_collisions_without_altering_reports(
    tmp_path,
):
    repository = LocalRepository(tmp_path)
    json_path = tmp_path / "translations" / "record-1.json"
    markdown_path = tmp_path / "translations" / "record-1.md"
    json_path.write_text('{"existing": true}\n', encoding="utf-8")
    markdown_path.write_text("# existing report\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="record-1"):
        repository.commit_analysis(
            "translations",
            "record-1",
            AnalysisPayload(value="replacement"),
            "# replacement\n",
            WordbookDocument(),
        )

    assert json_path.read_text(encoding="utf-8") == '{"existing": true}\n'
    assert markdown_path.read_text(encoding="utf-8") == "# existing report\n"
