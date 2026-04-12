from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from chronosort.core.clock import FixedClock
from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.pdf import PdfMetadataExtractor, _parse_pdf_date


def test_parse_pdf_date_from_raw_string():
    dt = _parse_pdf_date("D:20210815143055+02'00'")
    assert dt == datetime(2021, 8, 15, 14, 30, 55)


def test_parse_pdf_date_without_time_component():
    dt = _parse_pdf_date("D:20210815")
    assert dt == datetime(2021, 8, 15, 0, 0, 0)


def test_parse_pdf_date_accepts_datetime_passthrough():
    existing = datetime(2020, 5, 10, 12, 0)
    assert _parse_pdf_date(existing) == existing


def test_parse_pdf_date_returns_none_on_garbage():
    assert _parse_pdf_date("not a date") is None
    assert _parse_pdf_date(None) is None
    assert _parse_pdf_date(42) is None


def test_extractor_skips_non_pdf(tmp_path):
    extractor = PdfMetadataExtractor()
    assert extractor.supports(MediaFile(path=tmp_path / "a.jpg")) is False


def test_extractor_returns_result_when_pypdf_available(tmp_path):
    pytest.importorskip("pypdf")
    from pypdf import PdfReader  # noqa: F401

    clock = FixedClock(datetime(2026, 4, 12))
    path = tmp_path / "doc.pdf"
    path.write_bytes(b"%PDF-1.4\n")  # minimal placeholder

    fake_reader = MagicMock()
    fake_reader.metadata = {"/CreationDate": "D:20210815143055"}
    with patch("chronosort.extractors.pdf.__import__", create=True):
        with patch("pypdf.PdfReader", return_value=fake_reader):
            result = PdfMetadataExtractor().extract(MediaFile(path=path), clock)
    assert result is not None
    assert result.source == DateSource.DOCUMENT
    assert result.dt.year == 2021 and result.dt.month == 8


def test_extractor_returns_none_when_pypdf_missing(tmp_path):
    clock = FixedClock(datetime(2026, 4, 12))
    # Simulate ImportError
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "pypdf":
            raise ImportError("pypdf not available")
        return real_import(name, *args, **kwargs)

    path = tmp_path / "doc.pdf"
    path.write_bytes(b"")

    with patch("builtins.__import__", side_effect=fake_import):
        result = PdfMetadataExtractor().extract(MediaFile(path=path), clock)
    assert result is None
