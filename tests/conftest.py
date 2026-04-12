from datetime import datetime
from pathlib import Path

import pytest

from chronosort.core.clock import FixedClock


@pytest.fixture
def clock():
    return FixedClock(datetime(2026, 4, 12, 12, 0, 0))


@pytest.fixture
def sample_files(tmp_path: Path) -> Path:
    source = tmp_path / "src"
    source.mkdir()
    names = [
        "20170713_141001.mp4",
        "IMG-20240121-WA0158.jpg",
        "Screenshot_20230602-001930_Instagram.jpg",
        "story_vid_1_20171012_223721.mp4",
        "recouvrance.jpg",
        "snap-1.png",
        "14176F4D-1938-40B3-BC82-BBD622605B54.mp4",
    ]
    for name in names:
        (source / name).write_bytes(b"fake content")
    return source
