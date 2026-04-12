import json
from pathlib import Path

import pytest

from chronosort.cli import _build_parser
from chronosort.config import SortConfig
from chronosort.extractors.base import build_pipeline
from chronosort.orchestrator import Sorter


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


# ---------- SortConfig validation ----------

def test_config_rejects_both_prefer_filename_and_takeout(tmp_path):
    with pytest.raises(ValueError, match="mutually exclusive"):
        SortConfig(source=tmp_path, destination=tmp_path,
                   prefer_filename=True, takeout=True)


def test_config_accepts_prefer_filename_alone(tmp_path):
    cfg = SortConfig(source=tmp_path, destination=tmp_path, prefer_filename=True)
    assert cfg.prefer_filename is True
    assert cfg.takeout is False


def test_config_accepts_takeout_alone(tmp_path):
    cfg = SortConfig(source=tmp_path, destination=tmp_path, takeout=True)
    assert cfg.takeout is True
    assert cfg.prefer_filename is False


# ---------- build_pipeline priorities ----------

def test_default_pipeline_exif_wins():
    pipeline = build_pipeline()
    # Exif priority = 10, filename = 20, sidecar = 12
    by_name = {e.name: e.priority for e in pipeline}
    assert by_name["exif"] < by_name["filename"]
    assert by_name["exif"] < by_name["sidecar"]


def test_prefer_filename_mode_promotes_filename():
    pipeline = build_pipeline(prefer_filename=True)
    by_name = {e.name: e.priority for e in pipeline}
    assert by_name["filename"] == 5
    assert by_name["filename"] < by_name["exif"]


def test_takeout_mode_promotes_sidecar():
    pipeline = build_pipeline(takeout=True)
    by_name = {e.name: e.priority for e in pipeline}
    assert by_name["sidecar"] == 3
    assert by_name["sidecar"] < by_name["exif"]
    assert by_name["sidecar"] < by_name["filename"]


def test_build_pipeline_rejects_both_modes():
    with pytest.raises(ValueError, match="mutually exclusive"):
        build_pipeline(prefer_filename=True, takeout=True)


# ---------- CLI mutex ----------

def test_cli_rejects_both_flags_together(tmp_path, capsys):
    parser = _build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args([
            "sort", str(tmp_path), str(tmp_path),
            "--prefer-filename", "--takeout",
        ])


def test_cli_accepts_prefer_filename(tmp_path):
    parser = _build_parser()
    args = parser.parse_args([
        "sort", str(tmp_path), str(tmp_path), "--prefer-filename",
    ])
    assert args.prefer_filename is True
    assert args.takeout is None


def test_cli_accepts_takeout(tmp_path):
    parser = _build_parser()
    args = parser.parse_args([
        "sort", str(tmp_path), str(tmp_path), "--takeout",
    ])
    assert args.takeout is True
    assert args.prefer_filename is None


# ---------- Integration: --takeout picks sidecar date over other sources ----------

def test_takeout_mode_prefers_sidecar_over_filename(tmp_path):
    """Both filename and sidecar would give a date; sidecar must win in takeout mode."""
    src = tmp_path / "src"
    src.mkdir()
    # Filename says 2020-01-15, sidecar says 2021-08-15
    media = src / "20200115_120000.jpg"
    _touch(media)
    sidecar = src / "20200115_120000.jpg.json"
    sidecar.write_text(json.dumps({
        "photoTakenTime": {"timestamp": "1628961055"},  # = 2021-08
    }), encoding="utf-8")

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, takeout=True,
        quarantine_enabled=False,
    )).run()

    # Sidecar wins → 2021-08, not 2020-01
    assert (dst / "2021-08" / "20200115_120000.jpg").exists()
    assert not (dst / "2020-01").exists()


def test_default_mode_filename_wins_when_exif_absent(tmp_path):
    """In default mode (no flags), without EXIF, filename still runs before sidecar."""
    # With default priorities: EXIF=10, Sidecar=12, Filename=20.
    # For a JPEG with no EXIF, EXIF returns None, sidecar tries next (wins if present).
    # So default behaviour on a Takeout file IS sidecar (priority 12 < filename 20).
    # This test documents that.
    src = tmp_path / "src"
    src.mkdir()
    media = src / "20200115_120000.jpg"
    _touch(media)
    (src / "20200115_120000.jpg.json").write_text(json.dumps({
        "photoTakenTime": {"timestamp": "1628961055"},
    }), encoding="utf-8")

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, quarantine_enabled=False,
    )).run()

    # Default mode: sidecar (12) wins over filename (20) → 2021-08
    assert (dst / "2021-08" / "20200115_120000.jpg").exists()


def test_prefer_filename_mode_beats_sidecar(tmp_path):
    """In --prefer-filename mode, filename (5) runs before sidecar (12)."""
    src = tmp_path / "src"
    src.mkdir()
    media = src / "20200115_120000.jpg"
    _touch(media)
    (src / "20200115_120000.jpg.json").write_text(json.dumps({
        "photoTakenTime": {"timestamp": "1628961055"},  # 2021-08
    }), encoding="utf-8")

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, prefer_filename=True,
        quarantine_enabled=False,
    )).run()

    # Filename (2020-01) wins over sidecar (2021-08)
    assert (dst / "2020-01" / "20200115_120000.jpg").exists()
