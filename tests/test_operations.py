from pathlib import Path

from chronosort.operations import CopyOperation, DeleteOperation, MoveOperation, SkipOperation
from chronosort.operations.base import deserialize


def test_copy_operation_roundtrip():
    op = CopyOperation(source=Path("/a/b.txt"), destination=Path("/c/d.txt"))
    restored = deserialize(op.to_json())
    assert restored == op


def test_move_operation_roundtrip():
    op = MoveOperation(source=Path("/a/b.txt"), destination=Path("/c/d.txt"))
    restored = deserialize(op.to_json())
    assert restored == op


def test_delete_operation_roundtrip():
    op = DeleteOperation(target=Path("/a/b.txt"))
    restored = deserialize(op.to_json())
    assert restored == op


def test_skip_operation_roundtrip():
    op = SkipOperation(target=Path("/a/b.txt"), reason="duplicate")
    restored = deserialize(op.to_json())
    assert restored == op


def test_copy_execute_and_undo(tmp_path):
    source = tmp_path / "src.txt"
    dest = tmp_path / "sub" / "dest.txt"
    source.write_text("hello")

    from chronosort.storage import LocalFileStore
    store = LocalFileStore()

    op = CopyOperation(source=source, destination=dest)
    op.execute(store)
    assert dest.exists()
    op.undo(store)
    assert not dest.exists()


def test_delete_cannot_be_undone(tmp_path):
    from chronosort.operations.base import OperationStatus
    from chronosort.storage import LocalFileStore

    target = tmp_path / "victim.txt"
    target.write_text("bye")

    store = LocalFileStore()
    op = DeleteOperation(target=target)
    op.execute(store)
    assert not target.exists()

    result = op.undo(store)
    assert result.status == OperationStatus.SKIPPED
