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


def test_find_sidecar_handles_truncated_name(tmp_path):
    """Google tronque les noms longs: `<media>.jpg.supplemental-metadata.json`
    peut devenir `<media>.jpg.supple.json`."""
    media = tmp_path / "Screenshot_20220828-171211_Facebook.jpg"
    media.write_bytes(b"x")
    truncated = tmp_path / "Screenshot_20220828-171211_Facebook.jpg.supple.json"
    _write_sidecar(truncated, 1661699531)
    from chronosort.extractors.sidecar import find_takeout_sidecar
    assert find_takeout_sidecar(media) == truncated


def test_is_sidecar_peer_handles_truncation(tmp_path):
    from chronosort.extractors.sidecar import is_takeout_sidecar_for_peer
    media = tmp_path / "IMG.jpg"
    sidecar = tmp_path / "IMG.jpg.supple.json"
    peers = {media, sidecar}
    assert is_takeout_sidecar_for_peer(sidecar, peers) is True


def test_is_takeout_json_detects_album_metadata(tmp_path):
    from chronosort.extractors.sidecar import is_takeout_json
    meta = tmp_path / "métadonnées.json"
    meta.write_text('{"title": "My Album"}', encoding="utf-8")
    assert is_takeout_json(meta, {meta}) is True


def test_is_takeout_json_detects_metadata_english(tmp_path):
    from chronosort.extractors.sidecar import is_takeout_json
    meta = tmp_path / "metadata.json"
    meta.write_text('{"title": "Album"}', encoding="utf-8")
    assert is_takeout_json(meta, {meta}) is True


def test_is_takeout_json_content_sniff(tmp_path):
    """Un .json sans peer media mais avec photoTakenTime doit être identifié."""
    from chronosort.extractors.sidecar import is_takeout_json
    orphan = tmp_path / "random_name.json"
    _write_sidecar(orphan, 1628961055)
    assert is_takeout_json(orphan, {orphan}) is True


def test_is_takeout_json_ignores_unrelated_json(tmp_path):
    from chronosort.extractors.sidecar import is_takeout_json
    data = tmp_path / "config.json"
    data.write_text('{"server": "localhost", "port": 8080}', encoding="utf-8")
    assert is_takeout_json(data, {data}) is False


def test_sorter_excludes_truncated_sidecars_and_album_meta(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    media = src / "Screenshot_20220828-171211_Facebook.jpg"
    media.write_bytes(b"fake")
    truncated = src / "Screenshot_20220828-171211_Facebook.jpg.supple.json"
    _write_sidecar(truncated, 1661699531)
    (src / "métadonnées.json").write_text('{"title": "Album"}', encoding="utf-8")

    dst = tmp_path / "dst"
    from chronosort.config import SortConfig
    Sorter.from_config(SortConfig(
        source=src, destination=dst, takeout=True,
        quarantine_enabled=False,
    )).run()

    # Le média est rangé via la date du sidecar tronqué (2022-08)
    assert (dst / "2022-08" / "Screenshot_20220828-171211_Facebook.jpg").exists()
    # Ni le sidecar tronqué ni métadonnées.json n'atterrissent en destination
    assert list(dst.rglob("*.json")) == []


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
