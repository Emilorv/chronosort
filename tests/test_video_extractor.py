from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from chronosort.core.clock import FixedClock
from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.video import VideoMetadataExtractor


def test_supports_common_video_extensions():
    extractor = VideoMetadataExtractor()
    for ext in (".mp4", ".mov", ".mkv", ".avi", ".webm"):
        assert extractor.supports(MediaFile(path=Path(f"/a/b{ext}"))) is True


def test_skips_non_video_extension():
    extractor = VideoMetadataExtractor()
    assert extractor.supports(MediaFile(path=Path("/a/b.jpg"))) is False


def test_returns_creation_date_from_hachoir(tmp_path):
    pytest.importorskip("hachoir")
    path = tmp_path / "v.mp4"
    path.write_bytes(b"fake")

    fake_metadata = MagicMock()
    fake_metadata.has = lambda key: key == "creation_date"
    fake_metadata.get = lambda key: datetime(2021, 3, 14, 9, 30)

    fake_parser = MagicMock()
    fake_parser.__enter__ = MagicMock(return_value=fake_parser)
    fake_parser.__exit__ = MagicMock(return_value=False)

    with patch("hachoir.parser.createParser", return_value=fake_parser), \
         patch("hachoir.metadata.extractMetadata", return_value=fake_metadata):
        result = VideoMetadataExtractor().extract(
            MediaFile(path=path), FixedClock(datetime(2026, 4, 12))
        )
    assert result is not None
    assert result.source == DateSource.VIDEO
    assert result.dt == datetime(2021, 3, 14, 9, 30)


def test_returns_none_when_parser_cannot_open(tmp_path):
    pytest.importorskip("hachoir")
    path = tmp_path / "broken.mp4"
    path.write_bytes(b"x")
    with patch("hachoir.parser.createParser", return_value=None):
        result = VideoMetadataExtractor().extract(
            MediaFile(path=path), FixedClock(datetime(2026, 4, 12))
        )
    assert result is None


def test_returns_none_when_metadata_absent(tmp_path):
    pytest.importorskip("hachoir")
    path = tmp_path / "v.mp4"
    path.write_bytes(b"x")

    fake_parser = MagicMock()
    fake_parser.__enter__ = MagicMock(return_value=fake_parser)
    fake_parser.__exit__ = MagicMock(return_value=False)

    with patch("hachoir.parser.createParser", return_value=fake_parser), \
         patch("hachoir.metadata.extractMetadata", return_value=None):
        result = VideoMetadataExtractor().extract(
            MediaFile(path=path), FixedClock(datetime(2026, 4, 12))
        )
    assert result is None


def test_returns_none_when_hachoir_missing(tmp_path):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("hachoir"):
            raise ImportError("hachoir not installed")
        return real_import(name, *args, **kwargs)

    path = tmp_path / "v.mp4"
    path.write_bytes(b"x")
    with patch("builtins.__import__", side_effect=fake_import):
        result = VideoMetadataExtractor().extract(
            MediaFile(path=path), FixedClock(datetime(2026, 4, 12))
        )
    assert result is None
