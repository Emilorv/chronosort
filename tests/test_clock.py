from datetime import datetime

from chronosort.core.clock import FixedClock, SystemClock


def test_system_clock_returns_now():
    before = datetime.now()
    result = SystemClock().now()
    after = datetime.now()
    assert before <= result <= after


def test_fixed_clock_returns_fixed_instant():
    instant = datetime(2020, 1, 1, 12, 0, 0)
    clock = FixedClock(instant)
    assert clock.now() == instant
    assert clock.now() == instant  # stable across calls
