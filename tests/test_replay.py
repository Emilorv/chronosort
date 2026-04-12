import json
from pathlib import Path

from chronosort.config import ResumeConfig, UndoConfig
from chronosort.journal.replay import resume, undo
from chronosort.journal.store import (
    Journal,
    JournalEntry,
    JournalStatus,
    NullJournal,
)
from chronosort.operations import CopyOperation, DeleteOperation, MoveOperation


def _write_entries(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")


def test_resume_missing_journal_returns_1(tmp_path):
    assert resume(ResumeConfig(journal_path=tmp_path / "nope.jsonl")) == 1


def test_undo_missing_journal_returns_1(tmp_path):
    assert undo(UndoConfig(journal_path=tmp_path / "nope.jsonl")) == 1


def test_resume_replays_only_planned_entries(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("data")
    dst1 = tmp_path / "dst1.txt"
    dst2 = tmp_path / "dst2.txt"

    journal_path = tmp_path / "j.jsonl"
    _write_entries(journal_path, [
        # dst1 was already done
        {"status": "planned", "op": {"op_type": "copy",
                                     "source": str(src), "destination": str(dst1)},
         "message": ""},
        {"status": "done", "op": {"op_type": "copy",
                                  "source": str(src), "destination": str(dst1)},
         "message": ""},
        # dst2 was planned but never done
        {"status": "planned", "op": {"op_type": "copy",
                                     "source": str(src), "destination": str(dst2)},
         "message": ""},
    ])
    # Simulate mid-run state: dst1 exists (was done), dst2 does not
    dst1.write_text("data")

    code = resume(ResumeConfig(journal_path=journal_path))
    assert code == 0
    assert dst2.exists()  # was replayed


def test_undo_reverses_done_copy_operations(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("data")
    dst = tmp_path / "dst.txt"
    dst.write_text("data")  # represents the "done" copy output

    journal_path = tmp_path / "j.jsonl"
    _write_entries(journal_path, [
        {"status": "planned", "op": {"op_type": "copy",
                                     "source": str(src), "destination": str(dst)},
         "message": ""},
        {"status": "done", "op": {"op_type": "copy",
                                  "source": str(src), "destination": str(dst)},
         "message": ""},
    ])

    code = undo(UndoConfig(journal_path=journal_path))
    assert code == 0
    assert not dst.exists()
    assert src.exists()


def test_undo_of_empty_log_reports_nothing_to_do(tmp_path):
    journal_path = tmp_path / "empty.jsonl"
    journal_path.write_text("")
    assert undo(UndoConfig(journal_path=journal_path)) == 0


def test_undo_of_delete_is_skipped(tmp_path):
    target = tmp_path / "victim.txt"
    # Target doesn't exist anymore (was deleted)
    journal_path = tmp_path / "j.jsonl"
    _write_entries(journal_path, [
        {"status": "done", "op": {"op_type": "delete", "target": str(target)},
         "message": ""},
    ])
    code = undo(UndoConfig(journal_path=journal_path))
    # Delete undo returns SKIPPED → overall still OK
    assert code == 0


def test_null_journal_is_noop():
    nj = NullJournal()
    nj.record_planned(CopyOperation(source=Path("/a"), destination=Path("/b")))
    nj.record_done(MoveOperation(source=Path("/a"), destination=Path("/b")))
    nj.record_failed(DeleteOperation(target=Path("/a")), "err")
    nj.close()  # no-op
    assert nj.path is None


def test_journal_entry_roundtrip(tmp_path):
    op = CopyOperation(source=Path("/a/b"), destination=Path("/c/d"))
    entry = JournalEntry(status=JournalStatus.DONE, op=op, message="ok")
    line = entry.to_line()
    restored = JournalEntry.from_line(line)
    assert restored.status == JournalStatus.DONE
    assert restored.op == op
    assert restored.message == "ok"


def test_journal_open_existing_appends(tmp_path):
    path = tmp_path / "j.jsonl"
    path.write_text("")
    journal = Journal.open_existing(path)
    op = CopyOperation(source=Path("/a"), destination=Path("/b"))
    journal.record_planned(op)
    journal.close()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert "planned" in lines[0]
