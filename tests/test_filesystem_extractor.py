import os
from datetime import datetime

from chronosort.core.clock import SystemClock
from chronosort.core.models import DateSource, MediaFile
from chronosort.extractors.filesystem import (
    FilesystemExtractor,
    oldest_filesystem_date,
)


def test_filesystem_extractor_always_returns_result(tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"hi")
    result = FilesystemExtractor().extract(MediaFile(path=path), SystemClock())
    assert result is not None
    assert result.source == DateSource.FILESYSTEM
    assert isinstance(result.dt, datetime)


def test_oldest_returns_min_of_mtime_and_ctime(tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"hi")
    # Set mtime to a specific old value; ctime is when the file was created (now)
    old_ts = datetime(2015, 6, 1).timestamp()
    os.utime(path, (old_ts, old_ts))
    best, mtime_dt = oldest_filesystem_date(path)
    # best should take the older of mtime (2015) and ctime (now) → 2015
    assert best.year == 2015
    assert mtime_dt.year == 2015
