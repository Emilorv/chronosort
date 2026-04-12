import json
from pathlib import Path

from chronosort.config import SortConfig
from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.sidecar import (
    GoogleTakeoutSidecarExtractor,
    find_takeout_sidecar,
    is_takeout_sidecar_for_peer,
)
from chronosort.orchestrator import Sorter


def _write_sidecar(path: Path, timestamp: int) -> None:
    path.write_text(json.dumps({
        "title": path.stem,
        "photoTakenTime": {"timestamp": str(timestamp), "formatted": ""},
    }), encoding="utf-8")


def test_find_sidecar_appended_json(tmp_path):
    media = tmp_path / "IMG_1234.jpg"
    media.write_bytes(b"x")
    sidecar = tmp_path / "IMG_1234.jpg.json"
    _write_sidecar(sidecar, 1628961055)
    assert find_takeout_sidecar(media) == sidecar


def test_find_sidecar_supplemental_metadata(tmp_path):
    media = tmp_path / "IMG_1234.jpg"
    media.write_bytes(b"x")
    sidecar = tmp_path / "IMG_1234.jpg.supplemental-metadata.json"
    _write_sidecar(sidecar, 1628961055)
    assert find_takeout_sidecar(media) == sidecar


def test_find_sidecar_replaced_extension(tmp_path):
    media = tmp_path / "IMG_1234.jpg"
    media.write_bytes(b"x")
    sidecar = tmp_path / "IMG_1234.json"
    _write_sidecar(sidecar, 1628961055)
    assert find_takeout_sidecar(media) == sidecar


def test_find_sidecar_returns_none_when_absent(tmp_path):
    media = tmp_path / "IMG_1234.jpg"
    media.write_bytes(b"x")
    assert find_takeout_sidecar(media) is None


def test_extractor_reads_photo_taken_time(tmp_path, clock):
    media = tmp_path / "IMG_1234.jpg"
    media.write_bytes(b"x")
    _write_sidecar(tmp_path / "IMG_1234.jpg.json", 1628961055)

    result = GoogleTakeoutSidecarExtractor().extract(MediaFile(path=media), clock)
    assert result is not None
    assert result.source == DateSource.SIDECAR
    assert result.dt.year == 2021 and result.dt.month == 8


def test_is_takeout_sidecar_detects_peer(tmp_path):
    media = tmp_path / "IMG_1234.jpg"
    sidecar = tmp_path / "IMG_1234.jpg.json"
    peers = {media, sidecar}
    assert is_takeout_sidecar_for_peer(sidecar, peers) is True


def test_is_takeout_sidecar_ignores_orphan_json(tmp_path):
    lone = tmp_path / "random.json"
    assert is_takeout_sidecar_for_peer(lone, {lone}) is False


def test_sorter_excludes_sidecars_from_destination(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    media = src / "IMG_1234.jpg"
    media.write_bytes(b"fake jpeg")
    _write_sidecar(src / "IMG_1234.jpg.json", 1628961055)

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst,
        quarantine_enabled=False,  # keep the test deterministic
    )).run()

    # Le media est rangé dans son mois
    assert (dst / "2021-08" / "IMG_1234.jpg").exists()
    # Le .json n'existe nulle part dans la destination
    assert list(dst.rglob("*.json")) == []
