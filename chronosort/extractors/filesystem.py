import os
import platform
from datetime import datetime

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, register


def oldest_filesystem_date(path) -> tuple[datetime, datetime]:
    """Retourne (plus_ancienne_date, mtime) parmi mtime/ctime/birthtime."""
    mtime = os.path.getmtime(path)
    if platform.system() == "Windows":
        ctime = os.path.getctime(path)
        best = min(mtime, ctime)
    else:
        stat = os.stat(path)
        if hasattr(stat, "st_birthtime"):
            best = min(mtime, stat.st_birthtime)
        else:
            best = mtime
    return datetime.fromtimestamp(best), datetime.fromtimestamp(mtime)


@register
class FilesystemExtractor(DateExtractor):
    name = "filesystem"
    priority = 100  # dernier recours

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        best, _mtime = oldest_filesystem_date(file.path)
        return DateResult(dt=best, source=DateSource.FILESYSTEM, confidence=Confidence.LOW)
