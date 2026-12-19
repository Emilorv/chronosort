import sys
import time
from collections import Counter, deque

from chronosort.events import Event, EventBus, Events
from chronosort.progress import format_bytes, format_count, format_duration

_CLEAR = "\r\x1b[K"


class StatsReporter:
    """Accumule les compteurs via le bus d'événements et imprime le résumé final
    avec détection des mois anormaux."""

    def __init__(self):
        self.per_source = Counter()
        self.per_status = Counter()
        self.per_folder = Counter()
        self.total = 0
        self.errors: list[str] = []

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(Events.DATE_EXTRACTED, self._on_date)
        bus.subscribe(Events.OPERATION_DONE, self._on_done)
        bus.subscribe(Events.OPERATION_FAILED, self._on_failed)

    def _on_date(self, event: Event) -> None:
        self.per_source[event.payload.get("source", "unknown")] += 1
        self.total += 1
        folder = event.payload.get("folder")
        if folder:
            self.per_folder[folder] += 1

    def _on_done(self, event: Event) -> None:
        self.per_status[event.payload.get("status", "ok")] += 1

    def _on_failed(self, event: Event) -> None:
        self.per_status["failed"] += 1
        msg = event.payload.get("message", "")
        if msg:
            self.errors.append(msg)

    def print_summary(self, dry_run: bool = False) -> None:
        print("\n" + "=" * 60)
        print("📋 SUMMARY")
        print("=" * 60)
        print(f"  Files examined:      {self.total}")
        for source, count in sorted(self.per_source.items(), key=lambda x: -x[1]):
            print(f"    {source:20s} {count}")
        print(f"  Operations OK:       {self.per_status.get('ok', 0)}")
        print(f"  Operations skipped:  {self.per_status.get('skipped', 0)}")
        print(f"  Operations failed:   {self.per_status.get('failed', 0)}")

        real = {k: v for k, v in self.per_folder.items()
                if not k.rsplit("/", 1)[-1].startswith("_")}
        if len(real) >= 3:
            counts_sorted = sorted(real.values())
            median = counts_sorted[len(counts_sorted) // 2]
            outliers = [(m, c) for m, c in real.items() if c > max(10 * median, 100)]
            if outliers:
                print("\n⚠️  UNUSUAL MONTHS (volume >10x median, possibly misleading mtimes):")
                for month, count in sorted(outliers, key=lambda x: -x[1]):
                    print(f"     {month}: {count} files (median for this run: {median})")

        if dry_run:
            print("\n💡 This was a dry run. Run again without --dry-run to apply.")


class ProgressReporter:
    """Compteur live avec ETA pour les phases d'extraction et d'exécution.

    Silencieux en mode --verbose (VerboseLogger prend le relais, ligne par ligne).
    Écrit sur stdout avec `\\r` pour rester sur une ligne unique.
    """

    _ETA_WINDOW = 100  # dernières opérations considérées pour le throughput

    def __init__(self, verbose: bool = False, stream=None):
        self.verbose = verbose
        self.stream = stream if stream is not None else sys.stdout
        self._phase: str | None = None
        self._phase_icon: str = ""
        self._phase_label: str = ""
        self._total: int = 0
        self._done: int = 0
        self._recent: deque[tuple[float, int]] = deque(maxlen=self._ETA_WINDOW)

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(Events.EXTRACTION_PHASE_STARTED, self._on_extraction_started)
        bus.subscribe(Events.FILE_EXTRACTED, self._on_file_extracted)
        bus.subscribe(Events.EXTRACTION_PHASE_DONE, self._on_extraction_done)
        bus.subscribe(Events.EXECUTION_PHASE_STARTED, self._on_execution_started)
        bus.subscribe(Events.OPERATION_DONE, self._on_op)
        bus.subscribe(Events.OPERATION_FAILED, self._on_op)
        bus.subscribe(Events.EXECUTION_PHASE_DONE, self._on_execution_done)

    # ---------- Extraction phase ----------

    def _on_extraction_started(self, event: Event) -> None:
        self._start_phase("extraction", "🔎", "Extracting dates",
                          int(event.payload.get("total", 0)))

    def _on_file_extracted(self, event: Event) -> None:
        if self._phase != "extraction":
            return
        self._done = int(event.payload.get("index", self._done + 1))
        self._record_throughput()
        self._render()

    def _on_extraction_done(self, event: Event) -> None:
        if self._phase != "extraction":
            return
        self._finish_phase()

    # ---------- Execution phase ----------

    def _on_execution_started(self, event: Event) -> None:
        self._start_phase("execution", "🚚", "Executing",
                          int(event.payload.get("total", 0)))

    def _on_op(self, event: Event) -> None:
        if self._phase != "execution":
            return
        self._done += 1
        self._record_throughput()
        self._render()

    def _on_execution_done(self, event: Event) -> None:
        if self._phase != "execution":
            return
        self._finish_phase()

    # ---------- Internals ----------

    def _start_phase(self, phase: str, icon: str, label: str, total: int) -> None:
        self._phase = phase
        self._phase_icon = icon
        self._phase_label = label
        self._total = total
        self._done = 0
        self._recent.clear()
        self._recent.append((time.perf_counter(), 0))

    def _finish_phase(self) -> None:
        if self.verbose or self._phase is None:
            self._phase = None
            return
        # On laisse la ligne finale visible, puis saut de ligne
        self._render()
        try:
            self.stream.write("\n")
            self.stream.flush()
        except (OSError, ValueError):
            pass
        self._phase = None

    def _record_throughput(self) -> None:
        self._recent.append((time.perf_counter(), self._done))

    def _throughput(self) -> float:
        """Fichiers par seconde, basé sur la fenêtre glissante."""
        if len(self._recent) < 2:
            return 0.0
        t_old, n_old = self._recent[0]
        t_new, n_new = self._recent[-1]
        dt = t_new - t_old
        return (n_new - n_old) / dt if dt > 0 else 0.0

    def _render(self) -> None:
        if self.verbose or self._phase is None:
            return
        total_s = format_count(self._total) if self._total else "?"
        done_s = format_count(self._done)
        line = f"{_CLEAR}{self._phase_icon} {self._phase_label}: {done_s} / {total_s}"
        thr = self._throughput()
        if thr > 0:
            line += f"  ({thr:.0f} /s"
            if self._total and self._done < self._total:
                remaining = (self._total - self._done) / thr
                line += f", ETA {format_duration(remaining)}"
            line += ")"
        try:
            self.stream.write(line)
            self.stream.flush()
        except (OSError, ValueError):
            pass


class PerformanceReporter:
    """Chronomètre chaque phase, accumule durées par extracteur et volume traité."""

    _PHASE_LABELS = {
        "scan": "Scan folder",
        "sidecar": "Detect sidecars",
        "extraction": "Extract dates",
        "planning": "Planning",
        "execution": "Execution",
    }

    def __init__(self):
        self._phase_start: dict[str, float] = {}
        self._phase_duration: dict[str, float] = {}
        self._phase_total: dict[str, int] = {}
        self._extractor_total_ms: Counter = Counter()
        self._extractor_calls: Counter = Counter()
        self._total_bytes: int = 0
        self._operations_ok: int = 0
        self._run_start: float = 0.0
        self._run_end: float = 0.0

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(Events.SCAN_PHASE_STARTED, lambda e: self._start("scan"))
        bus.subscribe(Events.SCAN_PHASE_DONE,
                      lambda e: self._end("scan", int(e.payload.get("count", 0))))
        bus.subscribe(Events.SIDECAR_FILTER_STARTED, lambda e: self._start("sidecar"))
        bus.subscribe(Events.SIDECAR_FILTER_DONE,
                      lambda e: self._end("sidecar", int(e.payload.get("media", 0))))
        bus.subscribe(Events.EXTRACTION_PHASE_STARTED,
                      lambda e: self._start("extraction",
                                            total=int(e.payload.get("total", 0))))
        bus.subscribe(Events.EXTRACTION_PHASE_DONE,
                      lambda e: self._end("extraction", int(e.payload.get("total", 0))))
        bus.subscribe(Events.PLANNING_PHASE_STARTED,
                      lambda e: self._start("planning",
                                            total=int(e.payload.get("total", 0))))
        bus.subscribe(Events.PLANNING_PHASE_DONE,
                      lambda e: self._end("planning", int(e.payload.get("total", 0))))
        bus.subscribe(Events.EXECUTION_PHASE_STARTED,
                      lambda e: self._start("execution",
                                            total=int(e.payload.get("total", 0))))
        bus.subscribe(Events.EXECUTION_PHASE_DONE, lambda e: self._end("execution"))

        bus.subscribe(Events.OPERATION_DONE, self._on_op_done)
        bus.subscribe(Events.EXTRACTOR_TIMED, self._on_extractor_timed)

    def _start(self, phase: str, total: int = 0) -> None:
        now = time.perf_counter()
        if self._run_start == 0.0:
            self._run_start = now
        self._phase_start[phase] = now
        if total:
            self._phase_total[phase] = total

    def _end(self, phase: str, total: int = 0) -> None:
        start = self._phase_start.get(phase)
        if start is None:
            return
        now = time.perf_counter()
        self._phase_duration[phase] = now - start
        self._run_end = now
        if total and phase not in self._phase_total:
            self._phase_total[phase] = total

    def _on_op_done(self, event: Event) -> None:
        self._operations_ok += 1
        self._total_bytes += int(event.payload.get("size_bytes", 0))

    def _on_extractor_timed(self, event: Event) -> None:
        name = event.payload.get("extractor_name", "?")
        self._extractor_total_ms[name] += float(event.payload.get("duration_ms", 0.0))
        self._extractor_calls[name] += 1

    def print_summary(self) -> None:
        if not self._phase_duration:
            return
        print("\n⏱️  PERFORMANCE")
        print("-" * 60)
        print(f"  {'Phase':<22} {'Duration':>10}   Throughput")
        for phase in ("scan", "sidecar", "extraction", "planning", "execution"):
            if phase not in self._phase_duration:
                continue
            label = self._PHASE_LABELS[phase]
            dur = self._phase_duration[phase]
            throughput_s = ""
            total = self._phase_total.get(phase, 0)
            if total and dur > 0:
                rate = total / dur
                throughput_s = f"{rate:>8,.0f} /s".replace(",", "\u202f")
                if phase == "execution" and self._total_bytes > 0:
                    bps = self._total_bytes / dur
                    throughput_s += f"  ({format_bytes(int(bps))}/s)"
            print(f"  {label:<22} {format_duration(dur):>10}   {throughput_s}")

        total_dur = self._run_end - self._run_start if self._run_end else 0.0
        print(f"  {'─' * 40}")
        print(f"  {'Total':<22} {format_duration(total_dur):>10}")

        exec_total = self._phase_total.get("execution", 0)
        if self._total_bytes and exec_total:
            avg = self._total_bytes // max(exec_total, 1)
            print(f"\n  Volume processed: {format_bytes(self._total_bytes)} "
                  f"across {format_count(exec_total)} files "
                  f"(avg {format_bytes(avg)}/file)")

        if self._extractor_total_ms:
            print("\n  Slowest extractors:")
            ranked = sorted(self._extractor_total_ms.items(),
                            key=lambda kv: -kv[1])[:5]
            for name, total_ms in ranked:
                calls = self._extractor_calls[name]
                per_call = total_ms / calls if calls else 0.0
                print(f"    {name:<12} {format_duration(total_ms / 1000):>8} total  "
                      f"{per_call:>5.1f} ms/file  ({format_count(calls)} calls)")


class VerboseLogger:
    """Imprime chaque opération quand --verbose."""

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(Events.OPERATION_DONE, self._on_done)
        bus.subscribe(Events.OPERATION_FAILED, self._on_failed)

    def _on_done(self, event: Event) -> None:
        op_desc = event.payload.get("description", "")
        source = event.payload.get("source", "")
        print(f"  ✅ {op_desc}  [{source}]")

    def _on_failed(self, event: Event) -> None:
        op_desc = event.payload.get("description", "")
        msg = event.payload.get("message", "")
        print(f"  ❌ {op_desc}  {msg}", file=sys.stderr)
