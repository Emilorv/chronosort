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
class CopyOperation(FileOperation):
    source: Path
    destination: Path
    op_type: str = "copy"

    def execute(self, store) -> OperationResult:
        try:
            store.copy(self.source, self.destination)
            return OperationResult(OperationStatus.OK)
        except Exception as e:
            return OperationResult(OperationStatus.FAILED, str(e))

    def undo(self, store) -> OperationResult:
        try:
            if store.exists(self.destination):
                store.delete(self.destination)
            return OperationResult(OperationStatus.OK)
        except Exception as e:
            return OperationResult(OperationStatus.FAILED, str(e))

    def to_json(self) -> dict:
        return {"op_type": self.op_type,
                "source": str(self.source),
                "destination": str(self.destination)}

    @classmethod
    def from_json(cls, data: dict) -> "CopyOperation":
        return cls(source=Path(data["source"]), destination=Path(data["destination"]))

    def describe(self) -> str:
        return f"copy {self.source.name} → {self.destination}"
