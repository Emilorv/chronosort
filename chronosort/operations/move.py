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
class MoveOperation(FileOperation):
    source: Path
    destination: Path
    op_type: str = "move"

    def execute(self, store) -> OperationResult:
        try:
            store.move(self.source, self.destination)
            return OperationResult(OperationStatus.OK)
        except Exception as e:
            return OperationResult(OperationStatus.FAILED, str(e))

    def undo(self, store) -> OperationResult:
        try:
            if store.exists(self.destination):
                store.move(self.destination, self.source)
            return OperationResult(OperationStatus.OK)
        except Exception as e:
            return OperationResult(OperationStatus.FAILED, str(e))

    def to_json(self) -> dict:
        return {"op_type": self.op_type,
                "source": str(self.source),
                "destination": str(self.destination)}

    @classmethod
    def from_json(cls, data: dict) -> "MoveOperation":
        return cls(source=Path(data["source"]), destination=Path(data["destination"]))

    def describe(self) -> str:
        return f"move {self.source.name} → {self.destination}"
