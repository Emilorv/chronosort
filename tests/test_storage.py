
from chronosort.storage import DryRunFileStore, LocalFileStore


def test_local_copy_creates_parent_and_file(tmp_path):
    store = LocalFileStore()
    src = tmp_path / "a.txt"
    src.write_text("data")
    dst = tmp_path / "sub1" / "sub2" / "a.txt"
    store.copy(src, dst)
    assert dst.read_text() == "data"


def test_local_move_moves_file(tmp_path):
    store = LocalFileStore()
    src = tmp_path / "a.txt"
    src.write_text("data")
    dst = tmp_path / "b.txt"
    store.move(src, dst)
    assert not src.exists()
    assert dst.read_text() == "data"


def test_local_delete_removes_file(tmp_path):
    store = LocalFileStore()
    path = tmp_path / "x.txt"
    path.write_text("x")
    store.delete(path)
    assert not path.exists()


def test_unique_destination_adds_suffix(tmp_path):
    store = LocalFileStore()
    existing = tmp_path / "f.txt"
    existing.write_text("1")
    candidate = store.unique_destination(existing)
    assert candidate.name == "f_1.txt"


def test_unique_destination_increments_until_free(tmp_path):
    store = LocalFileStore()
    (tmp_path / "f.txt").write_text("0")
    (tmp_path / "f_1.txt").write_text("1")
    (tmp_path / "f_2.txt").write_text("2")
    candidate = store.unique_destination(tmp_path / "f.txt")
    assert candidate.name == "f_3.txt"


def test_unique_destination_passthrough_when_free(tmp_path):
    store = LocalFileStore()
    path = tmp_path / "fresh.txt"
    assert store.unique_destination(path) == path


def test_size_and_exists(tmp_path):
    store = LocalFileStore()
    path = tmp_path / "x.bin"
    path.write_bytes(b"hello")
    assert store.exists(path) is True
    assert store.size(path) == 5


def test_mkdir_is_idempotent(tmp_path):
    store = LocalFileStore()
    target = tmp_path / "a" / "b" / "c"
    store.mkdir(target)
    store.mkdir(target)  # no error on second call
    assert target.is_dir()


def test_clean_empty_dirs(tmp_path):
    store = LocalFileStore()
    # Setup: root/a/b (empty), root/c/file.txt (non-empty)
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "c").mkdir()
    (tmp_path / "c" / "file.txt").write_text("keep")
    removed, skipped = store.clean_empty_dirs(tmp_path)
    assert removed == 2  # a/b and a
    assert (tmp_path / "c").is_dir()


def test_dry_run_store_does_not_touch_filesystem(tmp_path):
    store = DryRunFileStore()
    src = tmp_path / "a.txt"
    src.write_text("data")
    dst = tmp_path / "sub" / "a.txt"
    store.copy(src, dst)
    # Destination never actually created
    assert not dst.exists()
    # But tracked virtually
    assert store.exists(dst) is True


def test_dry_run_unique_destination_tracks_virtual_paths(tmp_path):
    store = DryRunFileStore()
    # Simulate placing two files with same name
    target = tmp_path / "img.jpg"
    store.copy(tmp_path / "src1.jpg", target)
    next_candidate = store.unique_destination(target)
    assert next_candidate.name == "img_1.jpg"


def test_dry_run_delete_untracks_virtual(tmp_path):
    store = DryRunFileStore()
    target = tmp_path / "virtual.txt"
    store.copy(tmp_path / "src.txt", target)
    assert store.exists(target) is True
    store.delete(target)
    assert store.exists(target) is False


def test_dry_run_clean_empty_is_noop(tmp_path):
    store = DryRunFileStore()
    assert store.clean_empty_dirs(tmp_path) == (0, 0)
