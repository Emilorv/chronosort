import os
from datetime import datetime, timedelta

from chronosort.core.clock import FixedClock
from chronosort.core.models import MediaFile
from chronosort.extractors.quarantine import QuarantineExtractor


def test_quarantine_fires_on_recent_mtime(tmp_path):
    path = tmp_path / "fresh.bin"
    path.write_bytes(b"x")
    clock = FixedClock(datetime.now())
    result = QuarantineExtractor(quarantine_days=30).extract(
        MediaFile(path=path), clock
    )
    assert result is not None
    assert result.dt is None  # unknown result → routes to _unknown/


def test_quarantine_skips_old_mtime(tmp_path):
    path = tmp_path / "old.bin"
    path.write_bytes(b"x")
    old_ts = (datetime.now() - timedelta(days=365)).timestamp()
    os.utime(path, (old_ts, old_ts))
    clock = FixedClock(datetime.now())
    result = QuarantineExtractor(quarantine_days=30).extract(
        MediaFile(path=path), clock
    )
    assert result is None  # pass to next extractor


def test_quarantine_custom_window(tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"x")
    # Set mtime to exactly 60 days ago
    ts = (datetime.now() - timedelta(days=60)).timestamp()
    os.utime(path, (ts, ts))
    clock = FixedClock(datetime.now())
    # With a 90-day window this file IS suspicious
    assert QuarantineExtractor(quarantine_days=90).extract(
        MediaFile(path=path), clock
    ) is not None
    # With a 30-day window it is not
    assert QuarantineExtractor(quarantine_days=30).extract(
        MediaFile(path=path), clock
    ) is None
