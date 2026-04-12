import sys
from collections import Counter

from chronosort.events import Event, EventBus, Events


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
        print("📋 RÉSUMÉ")
        print("=" * 60)
        print(f"  Fichiers examinés:   {self.total}")
        for source, count in sorted(self.per_source.items(), key=lambda x: -x[1]):
            print(f"    {source:20s} {count}")
        print(f"  Opérations OK:       {self.per_status.get('ok', 0)}")
        print(f"  Opérations skipped:  {self.per_status.get('skipped', 0)}")
        print(f"  Opérations failed:   {self.per_status.get('failed', 0)}")

        # Détection des mois anormaux (hors _unknown)
        real = {k: v for k, v in self.per_folder.items() if not k.startswith("_")}
        if len(real) >= 3:
            counts_sorted = sorted(real.values())
            median = counts_sorted[len(counts_sorted) // 2]
            outliers = [(m, c) for m, c in real.items() if c > max(10 * median, 100)]
            if outliers:
                print("\n⚠️  MOIS ANORMAUX (volume >10x médiane, potentiels mtime menteurs):")
                for month, count in sorted(outliers, key=lambda x: -x[1]):
                    print(f"     {month}: {count} fichiers (médiane du tri: {median})")

        if dry_run:
            print("\n💡 C'était un dry-run. Relance sans --dry-run pour exécuter.")


class ProgressReporter:
    """Barre de progression simple (compatible sans tqdm)."""

    def __init__(self, total: int, verbose: bool = False):
        self.total = total
        self.verbose = verbose
        self.done = 0

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(Events.OPERATION_DONE, self._on_op)
        bus.subscribe(Events.OPERATION_FAILED, self._on_op)
        bus.subscribe(Events.RUN_DONE, self._on_end)

    def _on_op(self, event: Event) -> None:
        self.done += 1
        if not self.verbose:
            print(f"\r  Progression: {self.done}/{self.total}", end="", flush=True)

    def _on_end(self, event: Event) -> None:
        if not self.verbose:
            print()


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
