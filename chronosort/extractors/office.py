import zipfile
from datetime import datetime
from xml.etree import ElementTree as ET

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


_CORE_XML_PATH = "docProps/core.xml"
_NS = {
    "dcterms": "http://purl.org/dc/terms/",
    "dc": "http://purl.org/dc/elements/1.1/",
}


def _parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    # Les fichiers Office utilisent souvent "2021-08-15T14:30:55Z"
    try:
        cleaned = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        return None


@register
class OfficeMetadataExtractor(DateExtractor):
    """Extrait la date de création des documents OOXML (docx/xlsx/pptx).
    Pas de dépendance externe: c'est du ZIP + XML standard."""

    name = "office"
    priority = 18
    supported_extensions = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        try:
            with zipfile.ZipFile(file.path) as archive:
                if _CORE_XML_PATH not in archive.namelist():
                    # LibreOffice/ODF utilise meta.xml
                    if "meta.xml" in archive.namelist():
                        return self._extract_odf(archive, clock)
                    return None
                with archive.open(_CORE_XML_PATH) as raw:
                    tree = ET.parse(raw)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError):
            return None

        created_el = tree.find(".//dcterms:created", _NS)
        if created_el is not None and created_el.text:
            dt = _parse_iso(created_el.text)
            if dt and is_valid_date(dt, clock):
                return DateResult(dt=dt, source=DateSource.DOCUMENT,
                                  confidence=Confidence.HIGH)
        return None

    def _extract_odf(self, archive: zipfile.ZipFile, clock: Clock) -> DateResult | None:
        try:
            with archive.open("meta.xml") as raw:
                tree = ET.parse(raw)
        except (KeyError, ET.ParseError, OSError):
            return None
        ns = {"meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0"}
        el = tree.find(".//meta:creation-date", ns)
        if el is not None and el.text:
            dt = _parse_iso(el.text)
            if dt and is_valid_date(dt, clock):
                return DateResult(dt=dt, source=DateSource.DOCUMENT,
                                  confidence=Confidence.HIGH)
        return None
