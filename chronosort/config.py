from dataclasses import dataclass
from pathlib import Path

from chronosort.core.categories import DOCUMENTS, IMAGES, VIDEOS, category_for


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
    # Type folders: None = file goes straight into the date folder (default);
    # a name = file goes into <destination>/<name>/<date folder>.
    images_folder: str | None = None
    videos_folder: str | None = None
    documents_folder: str | None = None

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
        for attr, default_name in _TYPE_FOLDER_ATTRS.items():
            setattr(self, attr, _normalize_folder_name(attr, getattr(self, attr), default_name))

    def type_folder(self, path: Path) -> str | None:
        """Type folder for `path`, or None if its type is not given its own folder."""
        return {
            IMAGES: self.images_folder,
            VIDEOS: self.videos_folder,
            DOCUMENTS: self.documents_folder,
        }[category_for(path)]


_TYPE_FOLDER_ATTRS = {
    "images_folder": IMAGES,
    "videos_folder": VIDEOS,
    "documents_folder": DOCUMENTS,
}


def _normalize_folder_name(attr: str, value: object, default_name: str) -> str | None:
    """None/False = no type folder, True = default name, str = that name."""
    if value is None or value is False:
        return None
    if value is True:
        return default_name
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{attr} must be a non-empty folder name")
    if value in (".", "..") or "/" in value or "\\" in value:
        raise ValueError(f"{attr} must be a single folder name, got {value!r}")
    return value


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
