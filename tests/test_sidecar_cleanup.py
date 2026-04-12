"""Tests du nettoyage des sidecars Takeout en mode --move."""
import json
from pathlib import Path

from chronosort.config import SortConfig
from chronosort.orchestrator import Sorter
from chronosort.storage import LocalFileStore


def _write_sidecar(path: Path, timestamp: int) -> None:
    path.write_text(json.dumps({
        "title": path.stem,
        "photoTakenTime": {"timestamp": str(timestamp), "formatted": ""},
    }), encoding="utf-8")


def test_move_deletes_sidecar_after_media_moved(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    media = src / "20210815_120000.jpg"
    media.write_bytes(b"content")
    sidecar = src / "20210815_120000.jpg.supplemental-metadata.json"
    _write_sidecar(sidecar, 1628961055)

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, move=True, takeout=True,
        quarantine_enabled=False,
    )).run()

    # Media moved
    assert (dst / "2021-08" / "20210815_120000.jpg").exists()
    assert not media.exists()
    # Sidecar also removed from source
    assert not sidecar.exists()


def test_copy_keeps_sidecar_in_source(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    media = src / "20210815_120000.jpg"
    media.write_bytes(b"content")
    sidecar = src / "20210815_120000.jpg.supplemental-metadata.json"
    _write_sidecar(sidecar, 1628961055)

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, move=False, takeout=True,
        quarantine_enabled=False,
    )).run()

    # Media copied (both locations exist)
    assert media.exists()
    assert (dst / "2021-08" / "20210815_120000.jpg").exists()
    # Sidecar preserved in source
    assert sidecar.exists()


def test_sidecar_cleanup_preserved_when_move_fails(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    media = src / "20210815_120000.jpg"
    media.write_bytes(b"content")
    sidecar = src / "20210815_120000.jpg.json"
    _write_sidecar(sidecar, 1628961055)

    # Simuler un échec du move
    from chronosort.storage.local import LocalFileStore as _LFS
    original = _LFS.move

    def boom(self, s, d):
        raise PermissionError("simulated")

    monkeypatch.setattr(_LFS, "move", boom)

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=src, destination=dst, move=True, takeout=True,
        quarantine_enabled=False,
    )).run()

    monkeypatch.setattr(_LFS, "move", original)

    # Le media reste en source, le sidecar AUSSI (pas nettoyé car move a échoué)
    assert media.exists()
    assert sidecar.exists()


def test_clean_empty_removes_dir_with_only_album_metadata(tmp_path):
    # Structure: src/Album/media + sidecar + métadonnées.json
    album = tmp_path / "src" / "Album"
    album.mkdir(parents=True)
    media = album / "20210815_120000.jpg"
    media.write_bytes(b"content")
    _write_sidecar(album / "20210815_120000.jpg.json", 1628961055)
    (album / "métadonnées.json").write_text('{"title": "Album"}', encoding="utf-8")

    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(
        source=tmp_path / "src",
        destination=dst,
        move=True,
        takeout=True,
        clean_empty=True,
        quarantine_enabled=False,
    )).run()

    # Tout est parti du source
    assert (dst / "2021-08" / "20210815_120000.jpg").exists()
    assert not album.exists()  # supprimé parce que vide après move + nettoyage


def test_clean_empty_ignorable_names_parameter(tmp_path):
    """Test direct de LocalFileStore.clean_empty_dirs avec ignorable_names."""
    album = tmp_path / "Album"
    album.mkdir()
    (album / "métadonnées.json").write_text("{}", encoding="utf-8")

    store = LocalFileStore()
    removed, skipped = store.clean_empty_dirs(tmp_path,
                                              ignorable_names={"métadonnées.json"})
    assert removed == 1
    assert not album.exists()
