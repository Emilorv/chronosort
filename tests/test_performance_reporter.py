import time

from chronosort.events import EventBus, Events
from chronosort.reporter import PerformanceReporter


def test_captures_phase_durations():
    bus = EventBus()
    perf = PerformanceReporter()
    perf.attach(bus)

    bus.publish(Events.SCAN_PHASE_STARTED)
    time.sleep(0.02)
    bus.publish(Events.SCAN_PHASE_DONE, count=10)

    assert "scan" in perf._phase_duration
    assert perf._phase_duration["scan"] >= 0.02


def test_captures_volume_from_operations():
    bus = EventBus()
    perf = PerformanceReporter()
    perf.attach(bus)

    bus.publish(Events.EXECUTION_PHASE_STARTED, total=2)
    bus.publish(Events.OPERATION_DONE, size_bytes=1024)
    bus.publish(Events.OPERATION_DONE, size_bytes=2048)
    bus.publish(Events.EXECUTION_PHASE_DONE)

    assert perf._total_bytes == 3072
    assert perf._operations_ok == 2


def test_captures_extractor_timings():
    bus = EventBus()
    perf = PerformanceReporter()
    perf.attach(bus)

    bus.publish(Events.EXTRACTOR_TIMED, extractor_name="exif", duration_ms=5.0)
    bus.publish(Events.EXTRACTOR_TIMED, extractor_name="exif", duration_ms=3.0)
    bus.publish(Events.EXTRACTOR_TIMED, extractor_name="filename", duration_ms=1.0)

    assert perf._extractor_total_ms["exif"] == 8.0
    assert perf._extractor_calls["exif"] == 2
    assert perf._extractor_total_ms["filename"] == 1.0


def test_print_summary_produces_expected_sections(capsys):
    bus = EventBus()
    perf = PerformanceReporter()
    perf.attach(bus)

    bus.publish(Events.SCAN_PHASE_STARTED)
    time.sleep(0.01)
    bus.publish(Events.SCAN_PHASE_DONE, count=5)
    bus.publish(Events.EXECUTION_PHASE_STARTED, total=5)
    for _ in range(5):
        bus.publish(Events.OPERATION_DONE, size_bytes=2048)
    bus.publish(Events.EXECUTION_PHASE_DONE)
    bus.publish(Events.EXTRACTOR_TIMED, extractor_name="video", duration_ms=50.0)

    perf.print_summary()
    output = capsys.readouterr().out
    assert "PERFORMANCE" in output
    assert "Scan" in output
    assert "Execution" in output
    assert "Volume processed" in output
    assert "video" in output


def test_print_summary_skipped_if_no_phases(capsys):
    perf = PerformanceReporter()
    perf.print_summary()
    assert capsys.readouterr().out == ""
