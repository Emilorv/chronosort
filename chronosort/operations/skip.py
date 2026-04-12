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
class SkipOperation(FileOperation):
    """No-op pour les doublons ignorés. Sert surtout à apparaître dans le journal."""

    target: Path
    reason: str = ""
    op_type: str = "skip"

    def execute(self, store) -> OperationResult:
        return OperationResult(OperationStatus.SKIPPED, self.reason)

    def undo(self, store) -> OperationResult:
        return OperationResult(OperationStatus.OK)

    def to_json(self) -> dict:
        return {"op_type": self.op_type, "target": str(self.target), "reason": self.reason}

    @classmethod
    def from_json(cls, data: dict) -> "SkipOperation":
        return cls(target=Path(data["target"]), reason=data.get("reason", ""))

    def describe(self) -> str:
        return f"skip {self.target.name} ({self.reason})"
