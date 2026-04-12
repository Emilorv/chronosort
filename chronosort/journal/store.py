import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import IO

from chronosort.operations.base import FileOperation, deserialize


class JournalStatus(str, Enum):
    PLANNED = "planned"
    DONE = "done"
    FAILED = "failed"


@dataclass
class JournalEntry:
    status: JournalStatus
    op: FileOperation
    message: str = ""

    def to_line(self) -> str:
        return json.dumps({
            "status": self.status.value,
            "op": self.op.to_json(),
            "message": self.message,
        }, ensure_ascii=False)

    @classmethod
    def from_line(cls, line: str) -> "JournalEntry":
        data = json.loads(line)
        return cls(
            status=JournalStatus(data["status"]),
            op=deserialize(data["op"]),
            message=data.get("message", ""),
        )


class Journal:
    """Journal append-only en JSONL. Une ligne = un événement (planned/done/failed)."""

    def __init__(self, path: Path, stream: IO[str]):
        self.path = path
        self._stream = stream

    @classmethod
    def create(cls, directory: Path) -> "Journal":
        directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = directory / f"run-{timestamp}.jsonl"
        stream = open(path, "a", encoding="utf-8")
        return cls(path=path, stream=stream)

    @classmethod
    def open_existing(cls, path: Path) -> "Journal":
        stream = open(path, "a", encoding="utf-8")
        return cls(path=path, stream=stream)

    def _write(self, entry: JournalEntry) -> None:
        self._stream.write(entry.to_line() + "\n")
        self._stream.flush()

    def record_planned(self, op: FileOperation) -> None:
        self._write(JournalEntry(status=JournalStatus.PLANNED, op=op))

    def record_done(self, op: FileOperation) -> None:
        self._write(JournalEntry(status=JournalStatus.DONE, op=op))

    def record_failed(self, op: FileOperation, message: str = "") -> None:
        self._write(JournalEntry(status=JournalStatus.FAILED, op=op, message=message))

    def close(self) -> None:
        try:
            self._stream.close()
        except Exception:
            pass

    @staticmethod
    def read(path: Path) -> Iterator[JournalEntry]:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield JournalEntry.from_line(line)


class NullJournal:
    """Journal no-op pour les runs sans persistance."""

    path: Path | None = None

    def record_planned(self, op: FileOperation) -> None: ...
    def record_done(self, op: FileOperation) -> None: ...
    def record_failed(self, op: FileOperation, message: str = "") -> None: ...
    def close(self) -> None: ...
