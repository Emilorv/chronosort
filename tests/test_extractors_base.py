from datetime import datetime

from chronosort.core.clock import FixedClock
from chronosort.extractors.base import build_pipeline, is_valid_date


def test_is_valid_date_accepts_reasonable():
    clock = FixedClock(datetime(2026, 4, 12))
    assert is_valid_date(datetime(2020, 1, 1), clock) is True


def test_is_valid_date_rejects_too_old():
    clock = FixedClock(datetime(2026, 4, 12))
    assert is_valid_date(datetime(1980, 1, 1), clock) is False


def test_is_valid_date_rejects_future():
    clock = FixedClock(datetime(2026, 4, 12))
    assert is_valid_date(datetime(2030, 1, 1), clock) is False


def test_is_valid_date_rejects_none():
    clock = FixedClock(datetime(2026, 4, 12))
    assert is_valid_date(None, clock) is False


def test_is_valid_date_tolerates_one_day_future_for_timezones():
    clock = FixedClock(datetime(2026, 4, 12, 12, 0))
    # Just under 24h in the future should be accepted (tz tolerance)
    assert is_valid_date(datetime(2026, 4, 13, 11, 0), clock) is True


def test_build_pipeline_default_order():
    pipeline = build_pipeline()
    priorities = [e.priority for e in pipeline]
    assert priorities == sorted(priorities)
    names = [e.name for e in pipeline]
    assert "exif" in names and "filename" in names and "filesystem" in names


def test_build_pipeline_without_filename():
    pipeline = build_pipeline(use_filename_dates=False)
    assert "filename" not in [e.name for e in pipeline]


def test_build_pipeline_without_quarantine():
    pipeline = build_pipeline(quarantine_enabled=False)
    assert "quarantine" not in [e.name for e in pipeline]


def test_build_pipeline_quarantine_days_respected():
    pipeline = build_pipeline(quarantine_days=90)
    quarantine = next(e for e in pipeline if e.name == "quarantine")
    assert quarantine.quarantine_days == 90
