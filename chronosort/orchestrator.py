from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from chronosort.config import SortConfig
from chronosort.core.clock import Clock, SystemClock
from chronosort.core.models import DateResult, DateSource, MediaFile
from chronosort.dedup.index import DuplicateIndex
from chronosort.events import EventBus, Events
from chronosort.extractors.base import DateExtractor, build_pipeline
from chronosort.journal.store import Journal, NullJournal
from chronosort.operations import (
    CopyOperation,
    DeleteOperation,
    FileOperation,
    MoveOperation,
    SkipOperation,
)
from chronosort.operations.base import OperationStatus
from chronosort.reporter import ProgressReporter, StatsReporter, VerboseLogger
from chronosort.storage import DryRunFileStore, FileStore, LocalFileStore


@dataclass
class PlannedOp:
    file: MediaFile
    date: DateResult
    folder: str
    operation: FileOperation


class Sorter:
    """Orchestrateur. Compose extracteurs, storage, dedup, journal et event bus."""

    def __init__(
        self,
        config: SortConfig,
        store: FileStore,
        extractors: list[DateExtractor],
        dedup: DuplicateIndex,
        journal: Journal,
        bus: EventBus,
        clock: Clock,
    ):
        self.config = config
        self.store = store
        self.extractors = extractors
        self.dedup = dedup
        self.journal = journal
        self.bus = bus
        self.clock = clock

    @classmethod
    def from_config(cls, config: SortConfig) -> "Sorter":
        store: FileStore = DryRunFileStore() if config.dry_run else LocalFileStore()
        extractors = build_pipeline(
            use_filename_dates=config.use_filename_dates,
            quarantine_enabled=config.quarantine_enabled,
            quarantine_days=config.quarantine_days,
        )
        dedup = DuplicateIndex(store=store)
        bus = EventBus()
        clock = SystemClock()

        if config.journal_dir and not config.dry_run:
            journal: Journal = Journal.create(config.journal_dir)
        else:
            journal = NullJournal()

        return cls(
            config=config,
            store=store,
            extractors=extractors,
            dedup=dedup,
            journal=journal,
            bus=bus,
            clock=clock,
        )

    # ---------- Pipeline principal ----------

    def run(self) -> int:
        cfg = self.config
        files = self._collect_files(cfg.source, cfg.destination)
        if not files:
            print("⚠️  Aucun fichier trouvé dans le dossier source.")
            return 0

        stats = StatsReporter()
        stats.attach(self.bus)
        progress = ProgressReporter(total=len(files), verbose=cfg.verbose)
        progress.attach(self.bus)
        if cfg.verbose:
            VerboseLogger().attach(self.bus)

        self._print_header(len(files))

        dated = list(self._extract_dates(files))

        planned = [self._plan(mf, result) for mf, result in dated]

        try:
            for op in planned:
                self._execute(op)
        except KeyboardInterrupt:
            print("\n\n⛔ Interrompu par l'utilisateur.")

        self.bus.publish(Events.RUN_DONE)

        if cfg.clean_empty and not cfg.dry_run:
            removed, skipped = self.store.clean_empty_dirs(cfg.source)
            print(f"  🧹 Dossiers vides supprimés: {removed}")
            if skipped:
                print(f"  🚫 Dossiers ignorés (accès refusé): {skipped}")

        stats.print_summary(dry_run=cfg.dry_run)
        self.journal.close()
        return 0

    # ---------- Étapes ----------

    def _collect_files(self, source: Path, destination: Path) -> list[MediaFile]:
        """Collecte les fichiers sous `source`. Si destination est *en dehors*
        de source, on exclut les fichiers qui seraient déjà dans destination
        (cas: source == destination). Si destination est un parent de source
        (cas: re-tri d'un sous-dossier vers son parent), on ne filtre rien car
        rglob garantit déjà qu'on ne voit que les fichiers sous source.

        Les sidecars Google Takeout (.json adjacents à un média) sont détectés
        et exclus: leur contenu sert juste à dater le média via
        GoogleTakeoutSidecarExtractor, on ne les copie pas dans la destination.
        """
        from chronosort.extractors.sidecar import is_takeout_sidecar_for_peer

        src_resolved = source.resolve()
        dest_resolved = destination.resolve()
        destination_contains_source = (
            src_resolved == dest_resolved
            or dest_resolved in src_resolved.parents
        )
        dest_str = str(dest_resolved)

        all_paths: list[Path] = []
        for path in source.rglob("*"):
            if not path.is_file():
                continue
            if not destination_contains_source and str(path.resolve()).startswith(dest_str):
                continue
            all_paths.append(path)

        paths_set = set(all_paths)
        sidecars = {p for p in all_paths if is_takeout_sidecar_for_peer(p, paths_set)}
        if sidecars:
            print(f"🔗 {len(sidecars)} sidecar(s) Takeout détecté(s) et exclu(s) du tri")

        return [MediaFile(path=p) for p in all_paths if p not in sidecars]

    def _extract_dates(self, files: list[MediaFile]) -> Iterable[tuple[MediaFile, DateResult]]:
        workers = self.config.workers
        if workers <= 1:
            for mf in files:
                yield mf, self._extract_one(mf)
            return
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for mf, result in zip(files, ex.map(self._extract_one, files), strict=False):
                yield mf, result

    def _extract_one(self, file: MediaFile) -> DateResult:
        for extractor in self.extractors:
            if not extractor.supports(file):
                continue
            result = extractor.extract(file, self.clock)
            if result is not None:
                return result
        # Dernier fallback théorique si quelqu'un désactive filesystem
        return DateResult.unknown()

    def _plan(self, file: MediaFile, result: DateResult) -> PlannedOp:
        cfg = self.config
        if result.source == DateSource.QUARANTINE or result.dt is None:
            folder = cfg.quarantine_folder
        else:
            folder = cfg.folder_template.format(year=result.dt.year, month=result.dt.month)

        dest_dir = cfg.destination / folder

        # Fichier déjà au bon endroit (cas re-tri vers un parent) → no-op
        if file.path.parent.resolve() == dest_dir.resolve():
            op: FileOperation = SkipOperation(target=file.path, reason="already-sorted")
            return PlannedOp(file=file, date=result, folder=folder, operation=op)

        # Déduplication
        if (cfg.no_duplicates or cfg.delete_duplicates) and self.dedup.is_duplicate(file.path, dest_dir):
            if cfg.delete_duplicates:
                op = DeleteOperation(target=file.path)
            else:
                op = SkipOperation(target=file.path, reason="duplicate")
            return PlannedOp(file=file, date=result, folder=folder, operation=op)

        dest_path = self.store.unique_destination(dest_dir / file.path.name)
        if cfg.move:
            op = MoveOperation(source=file.path, destination=dest_path)
        else:
            op = CopyOperation(source=file.path, destination=dest_path)
        return PlannedOp(file=file, date=result, folder=folder, operation=op)

    def _execute(self, planned: PlannedOp) -> None:
        self.bus.publish(
            Events.DATE_EXTRACTED,
            source=planned.date.source.value,
            folder=planned.folder,
            path=str(planned.file.path),
        )
        self.journal.record_planned(planned.operation)
        result = planned.operation.execute(self.store)
        if result.status == OperationStatus.FAILED:
            self.bus.publish(
                Events.OPERATION_FAILED,
                description=planned.operation.describe(),
                message=result.message,
                source=planned.date.source.value,
            )
            self.journal.record_failed(planned.operation, result.message)
        else:
            self.bus.publish(
                Events.OPERATION_DONE,
                description=planned.operation.describe(),
                status=result.status.value,
                source=planned.date.source.value,
            )
            self.journal.record_done(planned.operation)

    def _print_header(self, total: int) -> None:
        cfg = self.config
        print(f"📁 Source:      {cfg.source}")
        print(f"📂 Destination: {cfg.destination}")
        print(f"📊 Fichiers:    {total}")
        print(f"⚙️ Mode:        {'DÉPLACER' if cfg.move else 'COPIER'}")
        print(f"🧵 Workers:     {cfg.workers}")
        if cfg.use_filename_dates:
            print("🏷️ Dates via noms de fichiers: activé")
        if cfg.quarantine_enabled:
            print(f"🛡️ Quarantaine mtime suspect: activée (seuil {cfg.quarantine_days}j)")
        if cfg.dry_run:
            print("🔍 MODE DRY-RUN: Aucun fichier ne sera touché")
        if isinstance(self.journal, Journal):
            print(f"📝 Journal:     {self.journal.path}")
        print("-" * 60)
