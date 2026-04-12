from pathlib import Path

from chronosort.config import SortConfig
from chronosort.orchestrator import Sorter


def test_sorter_routes_dated_and_quarantined(sample_files: Path, tmp_path: Path):
    destination = tmp_path / "dst"
    config = SortConfig(
        source=sample_files,
        destination=destination,
        dry_run=False,
        use_filename_dates=True,
        quarantine_enabled=True,
    )
    sorter = Sorter.from_config(config)
    exit_code = sorter.run()
    assert exit_code == 0

    assert (destination / "2017-07" / "20170713_141001.mp4").exists()
    assert (destination / "2024-01" / "IMG-20240121-WA0158.jpg").exists()
    assert (destination / "2023-06" / "Screenshot_20230602-001930_Instagram.jpg").exists()
    assert (destination / "_unknown" / "recouvrance.jpg").exists()
    assert (destination / "_unknown" / "snap-1.png").exists()


def test_sorter_dry_run_creates_nothing(sample_files: Path, tmp_path: Path):
    destination = tmp_path / "dst"
    config = SortConfig(source=sample_files, destination=destination, dry_run=True)
    Sorter.from_config(config).run()
    assert not destination.exists() or not any(destination.iterdir())


def test_sorter_with_journal_records_all_ops(sample_files: Path, tmp_path: Path):
    destination = tmp_path / "dst"
    journal_dir = tmp_path / "journals"
    config = SortConfig(
        source=sample_files,
        destination=destination,
        journal_dir=journal_dir,
    )
    Sorter.from_config(config).run()

    journal_files = list(journal_dir.glob("*.jsonl"))
    assert len(journal_files) == 1
    lines = journal_files[0].read_text(encoding="utf-8").splitlines()
    # Chaque opération doit avoir un planned + done
    assert len(lines) == 14  # 7 fichiers * 2 entrées


def test_sorter_disables_filename_dates(sample_files: Path, tmp_path: Path):
    destination = tmp_path / "dst"
    config = SortConfig(
        source=sample_files,
        destination=destination,
        use_filename_dates=False,
        quarantine_enabled=True,
    )
    Sorter.from_config(config).run()
    # Sans filename extraction, les fichiers datables-par-nom tombent en quarantaine
    # (mtime est "now", donc suspect)
    assert (destination / "_unknown" / "20170713_141001.mp4").exists()
