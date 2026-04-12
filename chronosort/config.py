from dataclasses import dataclass
from pathlib import Path


@dataclass
class SortConfig:
    source: Path
    destination: Path
    move: bool = False
    dry_run: bool = False
    no_duplicates: bool = False
    delete_duplicates: bool = False
    clean_empty: bool = False
    verbose: bool = False
    use_filename_dates: bool = True
    quarantine_enabled: bool = True
    quarantine_days: int = 30
    workers: int = 1
    journal_dir: Path | None = None
    folder_template: str = "{year}-{month:02d}"
    quarantine_folder: str = "_unknown"
    prefer_filename: bool = False
    takeout: bool = False

    def __post_init__(self):
        self.source = Path(self.source).resolve()
        self.destination = Path(self.destination).resolve()
        if self.journal_dir is not None:
            self.journal_dir = Path(self.journal_dir).resolve()
        if self.quarantine_days < 0:
            raise ValueError("quarantine_days must be >= 0")
        if self.workers < 1:
            raise ValueError("workers must be >= 1")
        if self.prefer_filename and self.takeout:
            raise ValueError("prefer_filename and takeout are mutually exclusive")


@dataclass
class ResumeConfig:
    journal_path: Path

    def __post_init__(self):
        self.journal_path = Path(self.journal_path).resolve()


@dataclass
class UndoConfig:
    journal_path: Path

    def __post_init__(self):
        self.journal_path = Path(self.journal_path).resolve()
