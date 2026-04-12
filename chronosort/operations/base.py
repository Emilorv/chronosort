from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from chronosort.storage.base import FileStore


class OperationStatus(str, Enum):
    OK = "ok"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass
class OperationResult:
    status: OperationStatus
    message: str = ""


_OPERATION_TYPES: dict[str, type["FileOperation"]] = {}


class FileOperation(ABC):
    """Une opération atomique sur un fichier. Sérialisable pour le journal.
    Les sous-classes doivent appeler `register_op(cls)` pour être désérialisables."""

    op_type: str = ""

    @abstractmethod
    def execute(self, store: "FileStore") -> OperationResult: ...

    @abstractmethod
    def undo(self, store: "FileStore") -> OperationResult: ...

    @abstractmethod
    def to_json(self) -> dict: ...

    @classmethod
    @abstractmethod
    def from_json(cls, data: dict) -> "FileOperation": ...

    def describe(self) -> str:
        return f"{self.op_type}"


def register_op(cls: type[FileOperation]) -> type[FileOperation]:
    if not cls.op_type:
        raise ValueError(f"{cls.__name__} must define op_type")
    _OPERATION_TYPES[cls.op_type] = cls
    return cls


def deserialize(data: dict) -> FileOperation:
    op_type = data.get("op_type")
    cls = _OPERATION_TYPES.get(op_type)
    if cls is None:
        raise ValueError(f"Unknown operation type: {op_type}")
    return cls.from_json(data)
