from datetime import datetime
from pathlib import Path

import pytest

from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.filename import FilenameExtractor


@pytest.mark.parametrize("name, expected", [
    ("20170713_141001.mp4",                               datetime(2017, 7, 13, 14, 10, 1)),
    ("IMG-20240121-WA0158.jpg",                           datetime(2024, 1, 21, 12, 0, 0)),
    ("VID-20220720-WA0001.mp4",                           datetime(2022, 7, 20, 12, 0, 0)),
    ("Screenshot_20230602-001930_Instagram.jpg",          datetime(2023, 6, 2, 0, 19, 30)),
    ("Screenshot_20250418-095447_One UI Home.jpg",        datetime(2025, 4, 18, 9, 54, 47)),
    ("2 BAC SC PC INTER 20180221_225648.jpg",             datetime(2018, 2, 21, 22, 56, 48)),
    ("20140821_184334-SMILE-modifié.jpg",                 datetime(2014, 8, 21, 18, 43, 34)),
    ("story_vid_1_20171012_223721.mp4",                   datetime(2017, 10, 12, 22, 37, 21)),
    ("🎊🎊🎊🎊🎊 20180609_223825.jpg",                      datetime(2018, 6, 9, 22, 38, 25)),
])
def test_filename_extractor_recognizes_patterns(name, expected, clock):
    result = FilenameExtractor().extract(MediaFile(path=Path(name)), clock)
    assert result is not None
    assert result.dt == expected
    assert result.source == DateSource.FILENAME


@pytest.mark.parametrize("name", [
    "recouvrance.jpg",
    "snap-1.png",
    "14176F4D-1938-40B3-BC82-BBD622605B54.mp4",
    "1a83c07ef5e00ac6bc44e86898ea2d2930e6fdc0bac84fd.jpg",
])
def test_filename_extractor_returns_none_for_undateable_names(name, clock):
    result = FilenameExtractor().extract(MediaFile(path=Path(name)), clock)
    assert result is None


def test_filename_extractor_rejects_future_dates(clock):
    # L'année 2099 dépasse MAX_VALID_YEAR (clock+1 = 2027)
    result = FilenameExtractor().extract(MediaFile(path=Path("20991231_120000.jpg")), clock)
    assert result is None


def test_filename_extractor_parses_unix_ms(clock):
    # 1573230128735 = 2019-11-08 UTC
    result = FilenameExtractor().extract(MediaFile(path=Path("recorded-1573230128735.mp4")), clock)
    assert result is not None
    assert result.dt.year == 2019
    assert result.dt.month == 11
