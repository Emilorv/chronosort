import re
from datetime import datetime

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


def _dt(y, m, d, H=12, M=0, S=0) -> datetime | None:
    try:
        return datetime(int(y), int(m), int(d), int(H), int(M), int(S))
    except (ValueError, TypeError):
        return None


def _from_unix_ms(s: str) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(s) / 1000)
    except (ValueError, OSError, OverflowError):
        return None


FILENAME_DATE_PATTERNS: list[tuple[re.Pattern, object]] = [
    (re.compile(r'(?:IMG|VID)[-_](\d{4})(\d{2})(\d{2})[-_]WA', re.IGNORECASE),
     lambda m: _dt(m.group(1), m.group(2), m.group(3))),

    (re.compile(r'Screenshot[-_](\d{4})(\d{2})(\d{2})[-_](\d{2})(\d{2})(\d{2})', re.IGNORECASE),
     lambda m: _dt(*m.groups())),

    (re.compile(r'(?<!\d)(\d{4})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})(?!\d)'),
     lambda m: _dt(*m.groups())),

    (re.compile(r'(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)'),
     lambda m: _dt(m.group(1), m.group(2), m.group(3))),

    (re.compile(r'(?<!\d)(1\d{12})(?!\d)'),
     lambda m: _from_unix_ms(m.group(1))),

    (re.compile(r'(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)'),
     lambda m: _dt(m.group(1), m.group(2), m.group(3))),
]


@register
class FilenameExtractor(DateExtractor):
    name = "filename"
    # Priorité 20 par défaut (après EXIF/sidecar/video/pdf/office). `--prefer-filename`
    # ou `--takeout` dans le CLI promeuvent ce classement via build_pipeline().
    priority = 20

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        for pattern, builder in FILENAME_DATE_PATTERNS:
            match = pattern.search(file.name)
            if match:
                dt = builder(match)
                if is_valid_date(dt, clock):
                    return DateResult(dt=dt, source=DateSource.FILENAME,
                                      confidence=Confidence.MEDIUM)
        return None
