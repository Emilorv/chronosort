
from chronosort.events import EventBus, Events
from chronosort.reporter import ProgressReporter, StatsReporter, VerboseLogger


def _publish(bus, name, **payload):
    bus.publish(name, **payload)


def test_stats_reporter_counts_sources_and_status():
    bus = EventBus()
    stats = StatsReporter()
    stats.attach(bus)

    _publish(bus, Events.DATE_EXTRACTED, source="filename", folder="2020-01")
    _publish(bus, Events.DATE_EXTRACTED, source="filename", folder="2020-01")
    _publish(bus, Events.DATE_EXTRACTED, source="exif", folder="2019-05")
    _publish(bus, Events.OPERATION_DONE, status="ok")
    _publish(bus, Events.OPERATION_DONE, status="skipped")
    _publish(bus, Events.OPERATION_FAILED, message="boom")

    assert stats.total == 3
    assert stats.per_source["filename"] == 2
    assert stats.per_source["exif"] == 1
    assert stats.per_status["ok"] == 1
    assert stats.per_status["skipped"] == 1
    assert stats.per_status["failed"] == 1
    assert stats.errors == ["boom"]


def test_stats_reporter_detects_outlier_month(capsys):
    bus = EventBus()
    stats = StatsReporter()
    stats.attach(bus)
    # 3 small months (10 files each) + 1 outlier (2000 files)
    for month, count in [("2019-01", 10), ("2019-02", 10), ("2019-03", 10),
                         ("2026-03", 2000)]:
        for _ in range(count):
            _publish(bus, Events.DATE_EXTRACTED, source="filename", folder=month)

    stats.print_summary(dry_run=False)
    output = capsys.readouterr().out
    assert "UNUSUAL MONTHS" in output
    assert "2026-03" in output


def test_stats_reporter_does_not_flag_balanced_distribution(capsys):
    bus = EventBus()
    stats = StatsReporter()
    stats.attach(bus)
    for month in ["2019-01", "2019-02", "2019-03", "2019-04"]:
        for _ in range(20):
            _publish(bus, Events.DATE_EXTRACTED, source="filename", folder=month)
    stats.print_summary()
    assert "UNUSUAL MONTHS" not in capsys.readouterr().out


def test_stats_reporter_excludes_underscore_folders_from_outlier_check(capsys):
    bus = EventBus()
    stats = StatsReporter()
    stats.attach(bus)
    for _ in range(5000):
        _publish(bus, Events.DATE_EXTRACTED, source="quarantine", folder="_unknown")
    for month in ["2019-01", "2019-02", "2019-03"]:
        for _ in range(10):
            _publish(bus, Events.DATE_EXTRACTED, source="filename", folder=month)

    stats.print_summary()
    assert "UNUSUAL MONTHS" not in capsys.readouterr().out


def test_stats_reporter_dry_run_hint(capsys):
    bus = EventBus()
    stats = StatsReporter()
    stats.attach(bus)
    stats.print_summary(dry_run=True)
    assert "dry-run" in capsys.readouterr().out


def test_progress_reporter_updates_counter_during_execution(capsys):
    bus = EventBus()
    progress = ProgressReporter(verbose=False)
    progress.attach(bus)
    bus.publish(Events.EXECUTION_PHASE_STARTED, total=3)
    bus.publish(Events.OPERATION_DONE)
    bus.publish(Events.OPERATION_DONE)
    bus.publish(Events.OPERATION_DONE)
    bus.publish(Events.EXECUTION_PHASE_DONE)
    captured = capsys.readouterr()
    assert "3 / 3" in captured.out


def test_progress_reporter_updates_during_extraction(capsys):
    bus = EventBus()
    progress = ProgressReporter(verbose=False)
    progress.attach(bus)
    bus.publish(Events.EXTRACTION_PHASE_STARTED, total=2)
    bus.publish(Events.FILE_EXTRACTED, index=1, total=2, source="filename")
    bus.publish(Events.FILE_EXTRACTED, index=2, total=2, source="filename")
    bus.publish(Events.EXTRACTION_PHASE_DONE, total=2)
    captured = capsys.readouterr()
    assert "Extracting dates" in captured.out
    assert "2 / 2" in captured.out


def test_progress_reporter_silent_when_verbose(capsys):
    bus = EventBus()
    progress = ProgressReporter(verbose=True)
    progress.attach(bus)
    bus.publish(Events.EXECUTION_PHASE_STARTED, total=1)
    bus.publish(Events.OPERATION_DONE)
    captured = capsys.readouterr()
    # Verbose mode suppresses the counter
    assert "/" not in captured.out
    assert "⠋" not in captured.out


def test_verbose_logger_prints_each_operation(capsys):
    bus = EventBus()
    VerboseLogger().attach(bus)
    bus.publish(Events.OPERATION_DONE, description="copy a → b", source="filename")
    bus.publish(Events.OPERATION_FAILED, description="copy x → y", message="perm denied")
    captured = capsys.readouterr()
    assert "copy a" in captured.out
    assert "perm denied" in captured.err
