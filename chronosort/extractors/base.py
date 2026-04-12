from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from chronosort.core.clock import Clock
from chronosort.core.models import DateResult, MediaFile

MIN_VALID_YEAR = 1995


class DateExtractor(ABC):
    """Source de date pour un fichier. Les instances plus prioritaires sont consultées
    en premier. La première qui retourne un DateResult non-None gagne."""

    name: str = ""
    priority: int = 100
    supported_extensions: set[str] | None = None  # None = toutes extensions

    def supports(self, file: MediaFile) -> bool:
        if self.supported_extensions is None:
            return True
        return file.suffix in self.supported_extensions

    @abstractmethod
    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        """Retourne un DateResult si l'extracteur trouve une date, sinon None
        pour passer la main à l'extracteur suivant."""


EXTRACTOR_REGISTRY: list[type[DateExtractor]] = []


def register(cls: type[DateExtractor]) -> type[DateExtractor]:
    EXTRACTOR_REGISTRY.append(cls)
    return cls


def is_valid_date(dt: datetime | None, clock: Clock) -> bool:
    if dt is None:
        return False
    now = clock.now()
    if dt.year < MIN_VALID_YEAR or dt.year > now.year + 1:
        return False
    if dt > now + timedelta(days=1):
        return False
    return True


def build_pipeline(
    use_filename_dates: bool = True,
    quarantine_enabled: bool = True,
    quarantine_days: int = 30,
    prefer_filename: bool = False,
    takeout: bool = False,
) -> list[DateExtractor]:
    """Instancie et ordonne les extracteurs actifs selon la config.

    Modes (mutuellement exclusifs):
      - `prefer_filename`: filename passe de 20 à 5 (avant EXIF) — utile pour
        des dumps phone où le nom contient déjà la date et l'ouverture du
        fichier serait du gaspillage.
      - `takeout`: sidecar passe de 12 à 3 (avant tout) — optimisé pour
        Google Takeout où `photoTakenTime` du JSON est la vérité-terrain.
    """
    if prefer_filename and takeout:
        raise ValueError("prefer_filename and takeout are mutually exclusive")

    from chronosort.extractors.exif import ExifExtractor
    from chronosort.extractors.filename import FilenameExtractor
    from chronosort.extractors.filesystem import FilesystemExtractor
    from chronosort.extractors.office import OfficeMetadataExtractor
    from chronosort.extractors.pdf import PdfMetadataExtractor
    from chronosort.extractors.quarantine import QuarantineExtractor
    from chronosort.extractors.sidecar import GoogleTakeoutSidecarExtractor
    from chronosort.extractors.video import VideoMetadataExtractor

    exif = ExifExtractor()
    sidecar = GoogleTakeoutSidecarExtractor()
    video = VideoMetadataExtractor()
    pdf = PdfMetadataExtractor()
    office = OfficeMetadataExtractor()
    filename = FilenameExtractor()

    if takeout:
        sidecar.priority = 3
    if prefer_filename:
        filename.priority = 5

    pipeline: list[DateExtractor] = [exif, sidecar, video, pdf, office]
    if use_filename_dates:
        pipeline.append(filename)
    if quarantine_enabled:
        pipeline.append(QuarantineExtractor(quarantine_days=quarantine_days))
    pipeline.append(FilesystemExtractor())
    pipeline.sort(key=lambda e: e.priority)
    return pipeline
