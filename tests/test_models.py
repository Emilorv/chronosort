from datetime import datetime
from pathlib import Path

from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile


def test_mediafile_exposes_name_and_suffix():
    mf = MediaFile(path=Path("/a/b/IMG_1234.JPG"))
    assert mf.name == "IMG_1234.JPG"
    assert mf.suffix == ".jpg"  # lowercased


def test_mediafile_no_suffix():
    mf = MediaFile(path=Path("/a/b/README"))
    assert mf.suffix == ""


def test_date_result_unknown():
    result = DateResult.unknown()
    assert result.dt is None
    assert result.source == DateSource.QUARANTINE
    assert result.confidence == Confidence.NONE
    assert result.is_known is False


def test_date_result_is_known_when_dt_set():
    result = DateResult(dt=datetime(2020, 1, 1),
                        source=DateSource.EXIF,
                        confidence=Confidence.HIGH)
    assert result.is_known is True


def test_confidence_ordering():
    assert Confidence.HIGH > Confidence.MEDIUM > Confidence.LOW > Confidence.NONE


def test_date_source_values():
    assert DateSource.EXIF.value == "exif"
    assert DateSource.FILENAME.value == "filename"
    assert DateSource.SIDECAR.value == "sidecar"
    assert DateSource.DOCUMENT.value == "document"
    assert DateSource.VIDEO.value == "video"
    assert DateSource.FILESYSTEM.value == "filesystem"
    assert DateSource.QUARANTINE.value == "quarantine"
