import threading
from pathlib import Path

from chronosort.dedup.index import DuplicateIndex
from chronosort.storage import LocalFileStore


def _make(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_duplicate_detected_when_identical(tmp_path):
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "src" / "file.bin"
    _make(src, b"same content")
    _make(dest / "file.bin", b"same content")

    index = DuplicateIndex(store=LocalFileStore())
    assert index.is_duplicate(src, dest) is True


def test_not_duplicate_when_name_differs(tmp_path):
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "src.bin"
    src.write_bytes(b"x")
    # dest has a file but with different name
    (dest / "different.bin").write_bytes(b"x")

    index = DuplicateIndex(store=LocalFileStore())
    assert index.is_duplicate(src, dest) is False


def test_not_duplicate_when_size_differs(tmp_path):
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "file.bin"
    _make(src, b"short")
    _make(dest / "file.bin", b"much longer content")

    index = DuplicateIndex(store=LocalFileStore())
    assert index.is_duplicate(src, dest) is False


def test_not_duplicate_when_hash_differs(tmp_path):
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "file.bin"
    _make(src, b"A" * 10)
    _make(dest / "file.bin", b"B" * 10)  # same size, different content

    index = DuplicateIndex(store=LocalFileStore())
    assert index.is_duplicate(src, dest) is False


def test_full_hash_needed_for_large_files(tmp_path):
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "big.bin"
    # Same first 1 MB, different tail
    header = b"H" * 1_048_576
    _make(src, header + b"TAIL1")
    _make(dest / "big.bin", header + b"TAIL2")

    index = DuplicateIndex(store=LocalFileStore())
    assert index.is_duplicate(src, dest) is False  # tails differ


def test_partial_hash_caches(tmp_path):
    """Calling is_duplicate twice should not recompute hashes (coverage of cache)."""
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "file.bin"
    _make(src, b"content")
    _make(dest / "file.bin", b"content")

    index = DuplicateIndex(store=LocalFileStore())
    assert index.is_duplicate(src, dest) is True
    assert index.is_duplicate(src, dest) is True  # second call uses cache


def test_thread_safe_concurrent_calls(tmp_path):
    dest = tmp_path / "dest"
    dest.mkdir()
    src = tmp_path / "file.bin"
    _make(src, b"x" * 500)
    _make(dest / "file.bin", b"x" * 500)

    index = DuplicateIndex(store=LocalFileStore())
    errors = []

    def worker():
        try:
            for _ in range(10):
                assert index.is_duplicate(src, dest) is True
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
