import time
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
from chronosort.progress import Spinner, format_count
from chronosort.reporter import (
    PerformanceReporter,
    ProgressReporter,
    StatsReporter,
    VerboseLogger,
)
from chronosort.storage import DryRunFileStore, FileStore, LocalFileStore

# Fichiers Google Takeout album-level qu'on supprime en fin de run quand
# --clean-empty est actif : ils bloquent la suppression de dossiers sinon vides.
_ALBUM_LEVEL_JSONS = frozenset({"métadonnées.json", "metadata.json"})


@dataclass
class PlannedOp:
    file: MediaFile
    date: DateResult
    folder: str
    operation: FileOperation
    sidecar_cleanup: Path | None = None  # defined only in --move mode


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
        self._sidecar_map: dict[Path, Path] = {}

    @classmethod
    def from_config(cls, config: SortConfig) -> "Sorter":
        store: FileStore = DryRunFileStore() if config.dry_run else LocalFileStore()
        extractors = build_pipeline(
            use_filename_dates=config.use_filename_dates,
            quarantine_enabled=config.quarantine_enabled,
            quarantine_days=config.quarantine_days,
            prefer_filename=config.prefer_filename,
            takeout=config.takeout,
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
        self._print_header()

        # Phase 1: scan + sidecar filter (avec spinners pour phases sans total)
        use_spinner = not cfg.verbose
        self.bus.publish(Events.SCAN_PHASE_STARTED)
        with Spinner("Scanning source folder", enabled=use_spinner) as sp:
            raw_paths = self._scan_source(cfg.source, cfg.destination)
            sp.update(f"{format_count(len(raw_paths))} files")
        self.bus.publish(Events.SCAN_PHASE_DONE, count=len(raw_paths))

        if not raw_paths:
            print("⚠️  No files found in the source folder.")
            return 0

        self.bus.publish(Events.SIDECAR_FILTER_STARTED)
        with Spinner("Detecting Takeout sidecars", enabled=use_spinner) as sp:
            files, sidecar_map = self._filter_sidecars(raw_paths)
            sp.update(f"{format_count(len(sidecar_map))} sidecars, "
                      f"{format_count(len(files))} files to sort")
        self.bus.publish(Events.SIDECAR_FILTER_DONE,
                         sidecars=len(sidecar_map), media=len(files))
        self._sidecar_map = sidecar_map

        if not files:
            print("⚠️  Nothing left to sort after filtering.")
            return 0

        # Reporters (on les attache AVANT les phases qui publient des events)
        stats = StatsReporter()
        stats.attach(self.bus)
        perf = PerformanceReporter()
        perf.attach(self.bus)
        progress = ProgressReporter(verbose=cfg.verbose)
        progress.attach(self.bus)
        if cfg.verbose:
            VerboseLogger().attach(self.bus)

        total = len(files)

        # Phase 2: extraction avec compteur live
        self.bus.publish(Events.EXTRACTION_PHASE_STARTED, total=total)
        dated: list[tuple[MediaFile, DateResult]] = []
        for i, (mf, result) in enumerate(self._extract_dates(files), 1):
            dated.append((mf, result))
            self.bus.publish(Events.FILE_EXTRACTED, index=i, total=total,
                             source=result.source.value)
        self.bus.publish(Events.EXTRACTION_PHASE_DONE, total=total)

        # Phase 3: planification (rapide mais pas instantanée sur gros volumes)
        self.bus.publish(Events.PLANNING_PHASE_STARTED, total=total)
        with Spinner("Planning operations", enabled=use_spinner) as sp:
            planned = [self._plan(mf, result) for mf, result in dated]
            sp.update(f"{format_count(len(planned))} operations")
        self.bus.publish(Events.PLANNING_PHASE_DONE, total=len(planned))

        # Phase 4: exécution avec compteur live + ETA
        self.bus.publish(Events.EXECUTION_PHASE_STARTED, total=len(planned))
        try:
            for op in planned:
                self._execute(op)
        except KeyboardInterrupt:
            print("\n\n⛔ Interrupted by user.")
        self.bus.publish(Events.EXECUTION_PHASE_DONE)

        self.bus.publish(Events.RUN_DONE)

        # Phase 5: cleanup final
        if cfg.clean_empty and not cfg.dry_run:
            with Spinner("Removing empty folders", enabled=use_spinner) as sp:
                removed, skipped = self.store.clean_empty_dirs(
                    cfg.source, ignorable_names=_ALBUM_LEVEL_JSONS,
                )
                sp.update(f"{removed} removed, {skipped} skipped")

        stats.print_summary(dry_run=cfg.dry_run)
        perf.print_summary()
        self.journal.close()
        return 0

    # ---------- Étapes ----------

    def _scan_source(self, source: Path, destination: Path) -> list[Path]:
        """Liste les fichiers sous `source`. Si `destination` n'est ni `source`
        ni un ancêtre de `source`, on exclut les fichiers tombant dans `destination`
        (évite de re-traiter le résultat d'un run précédent)."""
        src_resolved = source.resolve()
        dest_resolved = destination.resolve()
        destination_contains_source = (
            src_resolved == dest_resolved
            or dest_resolved in src_resolved.parents
        )
        dest_str = str(dest_resolved)

        paths: list[Path] = []
        for path in source.rglob("*"):
            if not path.is_file():
                continue
            if not destination_contains_source and str(path.resolve()).startswith(dest_str):
                continue
            paths.append(path)
        return paths

    def _filter_sidecars(
        self, all_paths: list[Path]
    ) -> tuple[list[MediaFile], dict[Path, Path]]:
        """Sépare sidecars Takeout (à exclure du tri) des médias (à trier).
        Retourne aussi un mapping media_path → sidecar_path pour le cleanup en mode
        `--move`.
        """
        from chronosort.extractors.sidecar import (
            find_takeout_sidecar,
            is_takeout_json,
        )

        paths_set = set(all_paths)
        sidecars = {p for p in all_paths if is_takeout_json(p, paths_set)}

        media_paths = [p for p in all_paths if p not in sidecars]
        # Build media→sidecar mapping (uses a shared dir_cache for performance)
        dir_cache: dict[Path, list[str]] = {}
        sidecar_map: dict[Path, Path] = {}
        for media_path in media_paths:
            sc = find_takeout_sidecar(media_path, dir_cache=dir_cache)
            if sc is not None and sc in sidecars:
                sidecar_map[media_path] = sc

        return [MediaFile(path=p) for p in media_paths], sidecar_map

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
            start = time.perf_counter()
            result = extractor.extract(file, self.clock)
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.bus.publish(Events.EXTRACTOR_TIMED, extractor_name=extractor.name,
                             duration_ms=elapsed_ms)
            if result is not None:
                return result
        return DateResult.unknown()

    def _plan(self, file: MediaFile, result: DateResult) -> PlannedOp:
        cfg = self.config
        if result.source == DateSource.QUARANTINE or result.dt is None:
            folder = cfg.quarantine_folder
        else:
            folder = cfg.folder_template.format(year=result.dt.year, month=result.dt.month)
        type_folder = cfg.type_folder(file.path)
        if type_folder is not None:
            folder = f"{type_folder}/{folder}"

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
            sidecar_cleanup = self._sidecar_map.get(file.path)
        else:
            op = CopyOperation(source=file.path, destination=dest_path)
            sidecar_cleanup = None
        return PlannedOp(file=file, date=result, folder=folder,
                         operation=op, sidecar_cleanup=sidecar_cleanup)

    def _execute(self, planned: PlannedOp) -> None:
        self.bus.publish(
            Events.DATE_EXTRACTED,
            source=planned.date.source.value,
            folder=planned.folder,
            path=str(planned.file.path),
        )
        # Tenter de lire la taille pour les stats/perf avant exécution
        size_bytes = 0
        try:
            size_bytes = self.store.size(planned.file.path)
        except OSError:
            pass

        self.journal.record_planned(planned.operation)
        result = planned.operation.execute(self.store)
        if result.status == OperationStatus.FAILED:
            self.bus.publish(
                Events.OPERATION_FAILED,
                description=planned.operation.describe(),
                message=result.message,
                source=planned.date.source.value,
                size_bytes=size_bytes,
            )
            self.journal.record_failed(planned.operation, result.message)
            return

        self.bus.publish(
            Events.OPERATION_DONE,
            description=planned.operation.describe(),
            status=result.status.value,
            source=planned.date.source.value,
            size_bytes=size_bytes,
        )
        self.journal.record_done(planned.operation)

        # Cleanup sidecar après move réussi
        if planned.sidecar_cleanup is not None and result.status == OperationStatus.OK:
            cleanup_op = DeleteOperation(target=planned.sidecar_cleanup)
            self.journal.record_planned(cleanup_op)
            cleanup_result = cleanup_op.execute(self.store)
            if cleanup_result.status == OperationStatus.FAILED:
                self.journal.record_failed(cleanup_op, cleanup_result.message)
                # On ne remonte pas d'OPERATION_FAILED pour ne pas polluer les stats;
                # c'est un nettoyage best-effort.
            else:
                self.journal.record_done(cleanup_op)

    def _print_header(self) -> None:
        cfg = self.config

        def line(icon: str, label: str, value: object) -> None:
            # Label (with `:`) padded to 13 columns, then a space, then the value.
            print(f"{icon} {label:<13} {value}")

        line("📁", "Source:", cfg.source)
        line("📂", "Destination:", cfg.destination)
        line("⚙️", "Mode:", "MOVE" if cfg.move else "COPY")
        line("🧵", "Workers:", cfg.workers)
        if cfg.use_filename_dates:
            line("🏷️", "Filenames:", "enabled")
        if cfg.prefer_filename:
            line("⚡", "Filename 1st:", "before EXIF/metadata")
        if cfg.takeout:
            line("🗂️", "Takeout:", "JSON sidecar takes priority")
        if cfg.quarantine_enabled:
            line("🛡️", "Quarantine:", f"enabled (threshold {cfg.quarantine_days}d)")
        if cfg.dry_run:
            line("🔍", "Dry-run:", "no files will be touched")
        type_folders = [
            f"{kind} → {name}/"
            for kind, name in (("images", cfg.images_folder), ("videos", cfg.videos_folder),
                               ("documents", cfg.documents_folder))
            if name is not None
        ]
        if type_folders:
            line("🗃️", "By type:", ", ".join(type_folders))
        if isinstance(self.journal, Journal):
            line("📝", "Journal:", self.journal.path)
        print("-" * 60)
