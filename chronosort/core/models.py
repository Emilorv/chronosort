from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path


class DateSource(str, Enum):
    EXIF = "exif"
    FILENAME = "filename"
    VIDEO = "video"
    DOCUMENT = "document"
    SIDECAR = "sidecar"
    FILESYSTEM = "filesystem"
    QUARANTINE = "quarantine"


class Confidence(int, Enum):
    HIGH = 3        # EXIF, vidéo metadata
    MEDIUM = 2      # nom de fichier matché, sidecar
    LOW = 1         # filesystem (mtime/ctime)
    NONE = 0        # quarantaine / inconnu


@dataclass(frozen=True)
class MediaFile:
    path: Path

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower()


@dataclass(frozen=True)
class DateResult:
    dt: datetime | None
    source: DateSource
    confidence: Confidence

    @classmethod
    def unknown(cls) -> "DateResult":
        return cls(dt=None, source=DateSource.QUARANTINE, confidence=Confidence.NONE)

    @property
    def is_known(self) -> bool:
        return self.dt is not None
