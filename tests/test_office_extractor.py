import zipfile
from pathlib import Path

from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.office import OfficeMetadataExtractor


CORE_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties
 xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:dcterms="http://purl.org/dc/terms/">
<dcterms:created xsi:type="dcterms:W3CDTF"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">2021-08-15T14:30:55Z</dcterms:created>
</cp:coreProperties>"""


def _make_docx(path: Path, core_xml: str = CORE_XML) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("docProps/core.xml", core_xml)


def test_office_extractor_reads_docx_creation_date(tmp_path, clock):
    docx = tmp_path / "doc.docx"
    _make_docx(docx)
    result = OfficeMetadataExtractor().extract(MediaFile(path=docx), clock)
    assert result is not None
    assert result.dt.year == 2021 and result.dt.month == 8 and result.dt.day == 15
    assert result.source == DateSource.DOCUMENT


def test_office_extractor_ignores_unsupported_extension(tmp_path, clock):
    jpg = tmp_path / "img.jpg"
    jpg.write_bytes(b"not a docx")
    extractor = OfficeMetadataExtractor()
    assert not extractor.supports(MediaFile(path=jpg))


def test_office_extractor_returns_none_on_corrupt_archive(tmp_path, clock):
    bad = tmp_path / "broken.docx"
    bad.write_bytes(b"this is not a zip file at all")
    result = OfficeMetadataExtractor().extract(MediaFile(path=bad), clock)
    assert result is None
