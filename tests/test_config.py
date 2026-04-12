from pathlib import Path

import pytest

from chronosort.config import ResumeConfig, SortConfig, UndoConfig


def test_sort_config_resolves_paths(tmp_path):
    cfg = SortConfig(source=tmp_path / "s", destination=tmp_path / "d")
    assert cfg.source.is_absolute()
    assert cfg.destination.is_absolute()


def test_sort_config_rejects_negative_quarantine_days(tmp_path):
    with pytest.raises(ValueError):
        SortConfig(source=tmp_path, destination=tmp_path, quarantine_days=-1)


def test_sort_config_rejects_zero_workers(tmp_path):
    with pytest.raises(ValueError):
        SortConfig(source=tmp_path, destination=tmp_path, workers=0)


def test_sort_config_defaults(tmp_path):
    cfg = SortConfig(source=tmp_path, destination=tmp_path)
    assert cfg.move is False
    assert cfg.dry_run is False
    assert cfg.use_filename_dates is True
    assert cfg.quarantine_enabled is True
    assert cfg.quarantine_days == 30
    assert cfg.workers == 1
    assert cfg.journal_dir is None
    assert cfg.folder_template == "{year}-{month:02d}"
    assert cfg.quarantine_folder == "_unknown"


def test_sort_config_resolves_journal_dir(tmp_path):
    cfg = SortConfig(source=tmp_path, destination=tmp_path,
                     journal_dir=tmp_path / "j")
    assert cfg.journal_dir is not None
    assert cfg.journal_dir.is_absolute()


def test_resume_config_resolves(tmp_path):
    cfg = ResumeConfig(journal_path=Path("rel.jsonl"))
    assert cfg.journal_path.is_absolute()


def test_undo_config_resolves():
    cfg = UndoConfig(journal_path=Path("rel.jsonl"))
    assert cfg.journal_path.is_absolute()
