import re
from datetime import datetime

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


_PDF_DATE_RE = re.compile(
    r"D?:?(?P<Y>\d{4})(?P<m>\d{2})?(?P<d>\d{2})?(?P<H>\d{2})?(?P<M>\d{2})?(?P<S>\d{2})?"
)


def _parse_pdf_date(value) -> datetime | None:
    """Accepte un datetime direct (pypdf récent) ou une chaîne PDF brute
    du type D:20210815143055+02'00'."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    if not isinstance(value, str):
        return None
    match = _PDF_DATE_RE.match(value)
    if not match:
        return None
    parts = {k: int(v) if v else 1 for k, v in match.groupdict().items() if k in ("Y", "m", "d")}
    time_parts = {k: int(v) if v else 0 for k, v in match.groupdict().items() if k in ("H", "M", "S")}
    try:
        return datetime(parts["Y"], parts["m"], parts["d"],
                        time_parts["H"], time_parts["M"], time_parts["S"])
    except (ValueError, KeyError):
        return None


@register
class PdfMetadataExtractor(DateExtractor):
    name = "pdf"
    priority = 18
    supported_extensions = {".pdf"}

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        try:
            from pypdf import PdfReader
        except ImportError:
            return None

        try:
            reader = PdfReader(str(file.path))
            info = reader.metadata
            if not info:
                return None
            for key in ("/CreationDate", "/ModDate"):
                raw = info.get(key)
                if not raw:
                    continue
                dt = _parse_pdf_date(raw)
                if dt and is_valid_date(dt, clock):
                    return DateResult(dt=dt, source=DateSource.DOCUMENT,
                                      confidence=Confidence.HIGH)
        except Exception:
            return None
        return None
