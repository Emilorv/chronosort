from pathlib import Path

from chronosort.journal.store import Journal, JournalStatus
from chronosort.operations import CopyOperation


def test_journal_records_and_reads_back(tmp_path: Path):
    journal_dir = tmp_path / "j"
    journal = Journal.create(journal_dir)

    op = CopyOperation(source=tmp_path / "src.txt", destination=tmp_path / "dst.txt")
    journal.record_planned(op)
    journal.record_done(op)
    journal.close()

    entries = list(Journal.read(journal.path))
    assert len(entries) == 2
    assert entries[0].status == JournalStatus.PLANNED
    assert entries[1].status == JournalStatus.DONE
    assert entries[0].op == op
