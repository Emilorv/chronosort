from datetime import datetime

import pytest

from chronosort.core.clock import FixedClock
from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.exif import ExifExtractor

pytestmark = pytest.mark.skipif(
    pytest.importorskip("PIL", reason="Pillow not installed") is None,
    reason="Pillow not installed",
)


def _write_jpeg_with_exif(path, date_str: str) -> None:
    from PIL import Image

    img = Image.new("RGB", (2, 2), color=(0, 0, 0))
    exif = img.getexif()
    # 36867 = DateTimeOriginal
    exif[36867] = date_str
    img.save(path, format="JPEG", exif=exif)


def test_exif_extractor_reads_datetimeoriginal(tmp_path):
    path = tmp_path / "photo.jpg"
    _write_jpeg_with_exif(path, "2020:06:15 10:30:00")
    clock = FixedClock(datetime(2026, 4, 12))
    result = ExifExtractor().extract(MediaFile(path=path), clock)
    assert result is not None
    assert result.source == DateSource.EXIF
    assert result.dt == datetime(2020, 6, 15, 10, 30, 0)


def test_exif_extractor_skips_non_image_extension(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("hi")
    assert ExifExtractor().supports(MediaFile(path=path)) is False


def test_exif_extractor_returns_none_on_image_without_exif(tmp_path):
    from PIL import Image

    path = tmp_path / "plain.jpg"
    Image.new("RGB", (2, 2)).save(path, format="JPEG")
    result = ExifExtractor().extract(MediaFile(path=path),
                                     FixedClock(datetime(2026, 4, 12)))
    assert result is None


def test_exif_extractor_rejects_invalid_date_string(tmp_path):
    path = tmp_path / "weird.jpg"
    _write_jpeg_with_exif(path, "not-a-valid-date")
    result = ExifExtractor().extract(MediaFile(path=path),
                                     FixedClock(datetime(2026, 4, 12)))
    assert result is None


def test_exif_extractor_returns_none_on_broken_file(tmp_path):
    path = tmp_path / "broken.jpg"
    path.write_bytes(b"this is not a jpeg")
    result = ExifExtractor().extract(MediaFile(path=path),
                                     FixedClock(datetime(2026, 4, 12)))
    assert result is None
