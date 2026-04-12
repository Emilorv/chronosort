import io
import time

import pytest

from chronosort.progress import Spinner, format_bytes, format_count, format_duration


def test_format_duration_under_one_second():
    assert format_duration(0.523) == "523ms"
    assert format_duration(0.001) == "1ms"


def test_format_duration_seconds():
    assert format_duration(4.2) == "4.2s"


def test_format_duration_minutes():
    assert format_duration(72) == "1m 12s"


def test_format_duration_hours():
    assert format_duration(7500) == "2h 5m"


def test_format_bytes():
    assert format_bytes(500) == "500 B"
    assert format_bytes(1536) == "1.5 KB"
    assert format_bytes(5 * 1024 * 1024) == "5.0 MB"
    assert format_bytes(2 * 1024**3) == "2.0 GB"


def test_format_count_uses_thin_space():
    # Thin space U+202F between thousands
    assert format_count(1234567) == "1\u202f234\u202f567"
    assert format_count(42) == "42"


def test_spinner_context_manager_writes_start_and_end():
    stream = io.StringIO()
    with Spinner("Doing work", stream=stream, interval=0.01):
        time.sleep(0.05)
    output = stream.getvalue()
    assert "Doing work" in output
    assert "✓" in output


def test_spinner_marks_failure_on_exception():
    stream = io.StringIO()
    with pytest.raises(ValueError):
        with Spinner("Risky op", stream=stream, interval=0.01):
            raise ValueError("boom")
    assert "✗" in stream.getvalue()


def test_spinner_disabled_mode_is_silent():
    stream = io.StringIO()
    with Spinner("Silent op", stream=stream, enabled=False):
        time.sleep(0.02)
    # Nothing should have been written in disabled mode
    assert stream.getvalue() == ""


def test_spinner_update_changes_suffix():
    stream = io.StringIO()
    with Spinner("Scan", stream=stream, interval=0.01) as sp:
        sp.update("123 files")
        time.sleep(0.05)
    output = stream.getvalue()
    assert "123 files" in output


def test_spinner_thread_stops_cleanly():
    """Le thread daemon doit se terminer proprement à la sortie du with."""
    stream = io.StringIO()
    sp = Spinner("Test", stream=stream, interval=0.01)
    with sp:
        time.sleep(0.05)
    # After __exit__, the thread should not be alive
    assert sp._thread is None or not sp._thread.is_alive()
