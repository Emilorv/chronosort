from datetime import timedelta

from chronosort.core.clock import Clock
from chronosort.core.models import DateResult, MediaFile
from chronosort.extractors.base import DateExtractor, register
from chronosort.extractors.filesystem import oldest_filesystem_date


@register
class QuarantineExtractor(DateExtractor):
    """Détecte les mtimes récents/suspects. Placé après EXIF et filename dans la priorité
    pour n'intervenir que si les sources fiables ont échoué. Renvoie un DateResult vide
    (unknown) pour router vers _unknown/."""

    name = "quarantine"
    priority = 50

    def __init__(self, quarantine_days: int = 30):
        self.quarantine_days = quarantine_days

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        _best, mtime_dt = oldest_filesystem_date(file.path)
        suspicious_since = clock.now() - timedelta(days=self.quarantine_days)
        if mtime_dt >= suspicious_since:
            return DateResult.unknown()
        return None
