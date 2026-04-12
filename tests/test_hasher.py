import hashlib

from chronosort.dedup.hasher import ChunkedHasher


def test_hash_matches_hashlib(tmp_path):
    path = tmp_path / "x.bin"
    content = b"Hello, world!" * 1000
    path.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    assert ChunkedHasher().hash(path) == expected


def test_partial_hash_limits_bytes(tmp_path):
    path = tmp_path / "x.bin"
    content = b"A" * 10000 + b"B" * 10000
    path.write_bytes(content)
    # Partial hash over first 1000 bytes = hash of "A"*1000
    partial = ChunkedHasher().hash(path, max_bytes=1000)
    expected = hashlib.sha256(b"A" * 1000).hexdigest()
    assert partial == expected


def test_hash_empty_file(tmp_path):
    path = tmp_path / "empty.bin"
    path.write_bytes(b"")
    assert ChunkedHasher().hash(path) == hashlib.sha256(b"").hexdigest()


def test_hash_different_buf_sizes_identical(tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"X" * 100000)
    h1 = ChunkedHasher(buf_size=1024).hash(path)
    h2 = ChunkedHasher(buf_size=65536).hash(path)
    assert h1 == h2


def test_partial_larger_than_file(tmp_path):
    path = tmp_path / "small.bin"
    path.write_bytes(b"small")
    # Ask for 10000 bytes but file only has 5 → should hash those 5 bytes
    h = ChunkedHasher().hash(path, max_bytes=10000)
    assert h == hashlib.sha256(b"small").hexdigest()
