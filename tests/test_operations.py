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


def test_move_execute_and_undo(tmp_path):
    from chronosort.storage import LocalFileStore

    source = tmp_path / "src.txt"
    dest = tmp_path / "sub" / "dest.txt"
    source.write_text("hello")

    store = LocalFileStore()
    op = MoveOperation(source=source, destination=dest)
    op.execute(store)
    assert dest.exists() and not source.exists()

    op.undo(store)
    assert source.exists() and not dest.exists()


def test_move_undo_handles_missing_destination(tmp_path):
    """If the destination was removed externally, undo is a no-op."""
    from chronosort.operations.base import OperationStatus
    from chronosort.storage import LocalFileStore

    store = LocalFileStore()
    op = MoveOperation(source=tmp_path / "a", destination=tmp_path / "b")
    result = op.undo(store)
    assert result.status == OperationStatus.OK


def test_copy_undo_handles_missing_destination(tmp_path):
    from chronosort.operations.base import OperationStatus
    from chronosort.storage import LocalFileStore

    store = LocalFileStore()
    op = CopyOperation(source=tmp_path / "a", destination=tmp_path / "b")
    result = op.undo(store)
    assert result.status == OperationStatus.OK


def test_skip_operation_execute_returns_skipped_status():
    from chronosort.operations.base import OperationStatus
    from chronosort.storage import LocalFileStore

    store = LocalFileStore()
    op = SkipOperation(target=Path("/a"), reason="duplicate")
    result = op.execute(store)
    assert result.status == OperationStatus.SKIPPED
    assert result.message == "duplicate"


def test_deserialize_unknown_type_raises():
    import pytest

    from chronosort.operations.base import deserialize
    with pytest.raises(ValueError, match="Unknown operation type"):
        deserialize({"op_type": "mystery"})


def test_describe_methods_return_strings():
    ops = [
        CopyOperation(source=Path("/a"), destination=Path("/b")),
        MoveOperation(source=Path("/a"), destination=Path("/b")),
        DeleteOperation(target=Path("/a")),
        SkipOperation(target=Path("/a"), reason="r"),
    ]
    for op in ops:
        desc = op.describe()
        assert isinstance(desc, str)
        assert len(desc) > 0
