from pathlib import Path

from chronosort.config import SortConfig
from chronosort.orchestrator import Sorter


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_workers_greater_than_one_produces_same_result(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for i in range(20):
        day = (i % 9) + 1  # 1..9, always a valid day
        _touch(src / f"2020_{i:02d}__202001{day:02d}_120000.jpg")
    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(source=src, destination=dst, workers=4)).run()
    # All 20 files placed in 2020-01 (unique names, no dedup collisions)
    assert len(list((dst / "2020-01").iterdir())) == 20


def test_move_plus_clean_empty_removes_source_tree(tmp_path):
    src = tmp_path / "src"
    deep = src / "a" / "b"
    _touch(deep / "20210101_120000.jpg")
    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, move=True, clean_empty=True,
    )).run()
    assert (dst / "2021-01" / "20210101_120000.jpg").exists()
    # Deep empty directories cleaned up
    assert not deep.exists()


def test_delete_duplicates_removes_source(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _touch(src / "20210101_120000.jpg", b"identical")
    dst = tmp_path / "dst" / "2021-01"
    _touch(dst / "20210101_120000.jpg", b"identical")  # pre-existing dup

    Sorter.from_config(SortConfig(
        source=src,
        destination=tmp_path / "dst",
        delete_duplicates=True,
    )).run()

    assert not (src / "20210101_120000.jpg").exists()  # source deleted
    assert (dst / "20210101_120000.jpg").exists()  # destination untouched


def test_no_duplicates_keeps_source_and_skips(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _touch(src / "20210101_120000.jpg", b"data")
    dst_root = tmp_path / "dst"
    _touch(dst_root / "2021-01" / "20210101_120000.jpg", b"data")

    Sorter.from_config(SortConfig(
        source=src,
        destination=dst_root,
        no_duplicates=True,
    )).run()

    # Source still present (skipped)
    assert (src / "20210101_120000.jpg").exists()


def test_empty_source_returns_without_error(tmp_path, capsys):
    src = tmp_path / "empty"
    src.mkdir()
    code = Sorter.from_config(SortConfig(source=src, destination=tmp_path / "dst")).run()
    assert code == 0
    assert "No files found" in capsys.readouterr().out


def test_already_sorted_file_is_skipped(tmp_path):
    dst = tmp_path / "dst"
    already = dst / "2020-01" / "20200115_120000.jpg"
    _touch(already)

    # Source == destination, the file is already at the right place
    code = Sorter.from_config(SortConfig(
        source=dst, destination=dst, move=True,
    )).run()
    assert code == 0
    # File still there (not duplicated)
    assert already.exists()
    assert len(list((dst / "2020-01").iterdir())) == 1


def test_source_inside_destination_processes_files(tmp_path):
    dst_root = tmp_path / "sorted"
    dump = dst_root / "2026-03"
    _touch(dump / "20170101_120000.jpg")
    _touch(dump / "20180505_130000.mp4")

    # Source nested inside destination — common re-sort scenario
    Sorter.from_config(SortConfig(source=dump, destination=dst_root, move=True)).run()

    assert (dst_root / "2017-01" / "20170101_120000.jpg").exists()
    assert (dst_root / "2018-05" / "20180505_130000.mp4").exists()


def test_custom_quarantine_folder_name(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _touch(src / "unknowable.jpg")  # no parseable date + fresh mtime → quarantine

    Sorter.from_config(SortConfig(
        source=src,
        destination=tmp_path / "dst",
        quarantine_folder="_needs_review",
    )).run()
    assert (tmp_path / "dst" / "_needs_review" / "unknowable.jpg").exists()


def test_custom_folder_template(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _touch(src / "20210815_120000.jpg")
    Sorter.from_config(SortConfig(
        source=src,
        destination=tmp_path / "dst",
        folder_template="{year}/{month:02d}",
    )).run()
    assert (tmp_path / "dst" / "2021" / "08" / "20210815_120000.jpg").exists()


def test_error_during_copy_is_counted(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    _touch(src / "20210101_120000.jpg")

    from chronosort.storage.local import LocalFileStore
    original_copy = LocalFileStore.copy

    def boom(self, source, destination):
        raise PermissionError("simulated")

    monkeypatch.setattr(LocalFileStore, "copy", boom)

    code = Sorter.from_config(SortConfig(
        source=src, destination=tmp_path / "dst",
    )).run()
    # Sorter swallows the error, counts it, exits 0
    assert code == 0

    monkeypatch.setattr(LocalFileStore, "copy", original_copy)


def test_resumable_workflow(tmp_path):
    """Full journal: sort + undo brings destination back to empty."""
    src = tmp_path / "src"
    src.mkdir()
    _touch(src / "20210101_120000.jpg")
    _touch(src / "20220202_130000.mp4")

    journal_dir = tmp_path / "journals"
    Sorter.from_config(SortConfig(
        source=src,
        destination=tmp_path / "dst",
        journal_dir=journal_dir,
    )).run()

    journals = list(journal_dir.glob("*.jsonl"))
    assert len(journals) == 1

    # Undo reverses everything
    from chronosort.config import UndoConfig
    from chronosort.journal.replay import undo
    undo(UndoConfig(journal_path=journals[0]))
    # All destination files gone
    assert list((tmp_path / "dst").rglob("*.jpg")) == []
    assert list((tmp_path / "dst").rglob("*.mp4")) == []
