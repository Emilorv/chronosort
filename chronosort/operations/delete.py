from dataclasses import dataclass
from pathlib import Path

from chronosort.operations.base import (
    FileOperation,
    OperationResult,
    OperationStatus,
    register_op,
)


@register_op
@dataclass
class DeleteOperation(FileOperation):
    """Utilisée pour --delete-duplicates. L'undo n'est pas garanti (le fichier peut
    avoir été définitivement supprimé) — on le signale via un status SKIPPED."""

    target: Path
    op_type: str = "delete"

    def execute(self, store) -> OperationResult:
        try:
            store.delete(self.target)
            return OperationResult(OperationStatus.OK)
        except Exception as e:
            return OperationResult(OperationStatus.FAILED, str(e))

    def undo(self, store) -> OperationResult:
        return OperationResult(OperationStatus.SKIPPED,
                               "delete operations cannot be undone automatically")

    def to_json(self) -> dict:
        return {"op_type": self.op_type, "target": str(self.target)}

    @classmethod
    def from_json(cls, data: dict) -> "DeleteOperation":
        return cls(target=Path(data["target"]))

    def describe(self) -> str:
        return f"delete {self.target}"
