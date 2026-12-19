"""Same-named files must never overwrite each other."""
from pathlib import Path

import pytest

from chronosort.config import SortConfig
from chronosort.orchestrator import Sorter
from chronosort.storage import DryRunFileStore, LocalFileStore


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)



def test_same_name_in_different_source_folders_keeps_every_copy(tmp_path):
    src = tmp_path / "src"
    _touch(src / "a" / "IMG_20240301_120000.jpg", b"AAA")
    _touch(src / "b" / "IMG_20240301_120000.jpg", b"BBB")
    _touch(src / "c" / "IMG_20240301_120000.jpg", b"CCC")
    dst = tmp_path / "dst"

    Sorter.from_config(SortConfig(source=src, destination=dst,
                                  quarantine_enabled=False)).run()

    folder = dst / "2024-03"
    names = sorted(p.name for p in folder.iterdir())
    assert names == ["IMG_20240301_120000.jpg", "IMG_20240301_120000_1.jpg",
                     "IMG_20240301_120000_2.jpg"]
    contents = sorted(p.read_bytes() for p in folder.iterdir())
    assert contents == [b"AAA", b"BBB", b"CCC"]


def test_names_differing_only_by_case_do_not_collide(tmp_path):
    src = tmp_path / "src"
    _touch(src / "a" / "IMG_20240301_120000.jpg", b"upper")
    _touch(src / "b" / "img_20240301_120000.JPG", b"lower")
    dst = tmp_path / "dst"

    Sorter.from_config(SortConfig(source=src, destination=dst,
                                  quarantine_enabled=False)).run()

    contents = sorted(p.read_bytes() for p in (dst / "2024-03").iterdir())
    assert contents == [b"lower", b"upper"]


def test_same_name_with_move_keeps_every_copy(tmp_path):
    src = tmp_path / "src"
    _touch(src / "a" / "20240301_120000.mp4", b"one")
    _touch(src / "b" / "20240301_120000.mp4", b"two")
    dst = tmp_path / "dst"

    Sorter.from_config(SortConfig(source=src, destination=dst, move=True,
                                  quarantine_enabled=False)).run()

    contents = sorted(p.read_bytes() for p in (dst / "2024-03").iterdir())
    assert contents == [b"one", b"two"]


def test_collision_with_file_already_in_destination(tmp_path):
    src = tmp_path / "src"
    _touch(src / "20240301_120000.jpg", b"new")
    dst = tmp_path / "dst"
    _touch(dst / "2024-03" / "20240301_120000.jpg", b"old")

    Sorter.from_config(SortConfig(source=src, destination=dst,
                                  quarantine_enabled=False)).run()

    folder = dst / "2024-03"
    assert (folder / "20240301_120000.jpg").read_bytes() == b"old"
    assert (folder / "20240301_120000_1.jpg").read_bytes() == b"new"


def test_unique_destination_reserves_paths(tmp_path):
    store = LocalFileStore()
    target = tmp_path / "IMG.jpg"
    assert store.unique_destination(target) == target
    assert store.unique_destination(target) == tmp_path / "IMG_1.jpg"
    assert store.unique_destination(tmp_path / "img.JPG") == tmp_path / "img_2.JPG"


def test_dry_run_unique_destination_reserves_paths(tmp_path):
    store = DryRunFileStore()
    target = tmp_path / "IMG.jpg"
    assert store.unique_destination(target) == target
    assert store.unique_destination(target) == tmp_path / "IMG_1.jpg"


@pytest.mark.parametrize("method", ["copy", "move"])
def test_local_store_refuses_to_overwrite(tmp_path, method):
    source = tmp_path / "source.jpg"
    source.write_bytes(b"new")
    existing = tmp_path / "out" / "target.jpg"
    _touch(existing, b"old")

    with pytest.raises(FileExistsError):
        getattr(LocalFileStore(), method)(source, existing)
    assert existing.read_bytes() == b"old"
    assert source.exists()
