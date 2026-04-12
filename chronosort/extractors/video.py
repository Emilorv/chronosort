from datetime import datetime

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


@register
class VideoMetadataExtractor(DateExtractor):
    """Lit la date de création depuis les métadonnées du container vidéo via hachoir.
    Couvre MP4, MOV, MKV, AVI, WebM et d'autres formats sans dépendance à ffmpeg."""

    name = "video"
    priority = 15
    supported_extensions = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".wmv", ".flv", ".3gp"}

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        try:
            from hachoir.parser import createParser
            from hachoir.metadata import extractMetadata
        except ImportError:
            return None

        parser = None
        try:
            parser = createParser(str(file.path))
            if not parser:
                return None
            with parser:
                metadata = extractMetadata(parser)
            if not metadata:
                return None
            for key in ("creation_date", "last_modification", "date"):
                if not metadata.has(key):
                    continue
                value = metadata.get(key)
                if isinstance(value, datetime) and is_valid_date(value, clock):
                    return DateResult(dt=value, source=DateSource.VIDEO,
                                      confidence=Confidence.HIGH)
        except Exception:
            return None
        return None
