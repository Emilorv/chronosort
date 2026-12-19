# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

### Install (editable, recommended for development)

```bash
python -m pip install -e ".[dev]"
```

This brings in pytest, ruff, Pillow, hachoir, pypdf. Use `.[all]` instead if you only want runtime deps.

### Run the CLI

```bash
# Via module (always works, even when `chronosort` is not on PATH)
python -m chronosort sort <source> <destination>
python -m chronosort resume <journal.jsonl>
python -m chronosort undo <journal.jsonl>
python -m chronosort inspect <file...>
```

On Windows the `chronosort` entry-point binary is installed in `Scripts/` which is rarely on PATH by default — prefer `python -m chronosort` during dev.

### Tests

```bash
python -m pytest                                  # full suite
python -m pytest tests/test_filename_extractor.py # one file
python -m pytest -k quarantine                    # by keyword
python -m pytest --cov=chronosort --cov-report=term-missing   # with coverage
```

Config lives in `pyproject.toml` under `[tool.pytest.ini_options]` and `[tool.coverage.*]`. `tests/conftest.py` provides a `clock` fixture (FixedClock at 2026-04-12) and a `sample_files` fixture that writes a curated set of filenames into `tmp_path/src`. Target coverage is ≥90%; the only uncovered code is ABC method stubs and `__main__.py` guard blocks.

### CI

GitHub Actions workflow at `.github/workflows/ci.yml` runs on push/PR to `master`. It exercises the matrix Ubuntu/Windows/macOS × Python 3.10/3.11/3.12 and fails on ruff errors or any failing test. Coverage XML is uploaded as an artifact on the Ubuntu+3.12 leg.

### Lint

```bash
python -m ruff check .
```

Config in `pyproject.toml` under `[tool.ruff]`. Line length 100, target 3.10, rule groups E/F/W/I/UP/B.

## Architecture

### Data flow of a `sort` run

`cli.main()` → parses args, loads `~/.chronosortrc.toml` (via `user_config.load`), merges with flags in `cli._resolve()` to build a `SortConfig`, then calls `Sorter.from_config(config).run()`.

Inside `Sorter.run()`, five explicit phases each emit a `*_PHASE_STARTED` / `*_PHASE_DONE` pair on the EventBus:

1. **Scan** — `_scan_source` does `source.rglob("*")` with a subtle guard: it only filters out paths under `destination` when `destination` is **not** an ancestor of `source`. Keeps the common "re-sort a messy subfolder into its parent" case working (e.g., source = `/sorted/2026-03`, destination = `/sorted`). Wrapped in a `Spinner` because the total is not known upfront.
2. **Sidecar filter** — `_filter_sidecars` separates Takeout `.json` sidecars (to exclude from the destination) from media (to sort). Also builds `self._sidecar_map: dict[media_path, sidecar_path]`, used later for cleanup in `--move` mode. Uses a shared `dir_cache` and `is_takeout_json()` which covers truncated names, album-level descriptors, and a 4 KB content sniff. Wrapped in a `Spinner`.
3. **Extract dates** — `_extract_dates` optionally parallelises through a `ThreadPoolExecutor` when `config.workers > 1`. The extractor pipeline is built by `extractors.base.build_pipeline()` from the registry, sorted by `priority` (lower = earlier). First extractor to return a non-None `DateResult` wins. Each call is timed (`EXTRACTOR_TIMED` event) and the phase emits `FILE_EXTRACTED` per file so `ProgressReporter` can show a live counter with ETA.
4. **Plan** — the target folder is `{folder_template}` (or `quarantine_folder`), prefixed with `{type_folder}/` when `SortConfig.type_folder()` returns a name. It maps `core/categories.category_for()` (images/videos/documents, by extension) to `images_folder`/`videos_folder`/`documents_folder`: `None` by default (no prefix), otherwise a folder name. `__post_init__` normalizes `True` → default name and `False` → `None` (TOML values) and validates names. The CLI flags use `nargs="?"` with `const=<default name>`, so a bare `--images-folder` means `images`. `_plan` turns each `(file, date)` into a `FileOperation` subclass: `CopyOperation`, `MoveOperation`, `DeleteOperation`, or `SkipOperation` (duplicates, "already-sorted" cases). In `--move` mode, if the media has an entry in `_sidecar_map`, `planned.sidecar_cleanup` stores the sidecar path for post-move deletion. Wrapped in a `Spinner`.
5. **Execute** — each operation is journaled as `planned` → executed → journaled as `done` or `failed`. On success in `--move` mode, any `sidecar_cleanup` path triggers a follow-up `DeleteOperation` (also journaled). `ProgressReporter` shows a live counter with sliding-window throughput and ETA. `PerformanceReporter` accumulates timings per phase and size-bytes per operation.

After execution, if `--clean-empty` is set, `LocalFileStore.clean_empty_dirs(source, ignorable_names={"métadonnées.json", "metadata.json"})` removes album descriptors before attempting `rmdir`, so Takeout album folders become empty and get cleaned up.

### The four core abstractions

| Abstraction | Location | Purpose |
|---|---|---|
| `DateExtractor` (ABC + `@register`) | `chronosort/extractors/base.py` | Strategy pattern for date sources. Adding a source = new file decorated with `@register`, imported from `chronosort/extractors/__init__.py`. |
| `FileOperation` (ABC + `register_op`) | `chronosort/operations/base.py` | Command pattern. Each op implements `execute(store)`, `undo(store)`, `to_json()`, `from_json()`. `deserialize()` looks up the op class by `op_type`. |
| `FileStore` (ABC) | `chronosort/storage/base.py` | Filesystem I/O abstraction. `LocalFileStore` for real runs, `DryRunFileStore` for previews (simulates writes, tracks virtual paths so `unique_destination` stays correct across the run). |
| `Journal` | `chronosort/journal/store.py` | Append-only JSONL. Each line is `{status, op, message}`. `journal/replay.py` indexes entries by op key, keeps the latest status per op, and implements `resume` (replay `planned` entries) and `undo` (reverse `done` entries in reverse order). `NullJournal` is used when no `--journal-dir` is provided. |

### Extractor priorities (lower = earlier)

Default priorities: EXIF=10, Sidecar=12, Video=15, PDF=18, Office=18, Filename=20, Quarantine=50, Filesystem=100.

Two mutually exclusive CLI flags re-order the pipeline for specific corpora:

- `--prefer-filename` → `FilenameExtractor.priority = 5` (before EXIF). For phone dumps where the filename already carries the date; skips opening each file via hachoir/pypdf/PIL.
- `--takeout` → `GoogleTakeoutSidecarExtractor.priority = 3` (before everything). For Google Takeout exports where `photoTakenTime` in the `.json` is ground truth.

`build_pipeline()` instantiates extractors fresh each call and only mutates the instance's `priority` attribute — the class-level defaults are not touched. `SortConfig.__post_init__` rejects both flags together; the CLI enforces the same via `argparse.add_mutually_exclusive_group()`.

The **Sidecar** extractor reads Google Takeout `.json` files neighbouring a media (`IMG.jpg.json`, `IMG.jpg.supplemental-metadata.json`, `IMG.json`). These `.json` files are also detected as sidecars in `Sorter._collect_files` (via `is_takeout_sidecar_for_peer`) and excluded from the operations list — they never appear in the destination.

The **Quarantine** extractor is deliberately placed after the reliable sources but before the filesystem fallback. It returns `DateResult.unknown()` (no datetime) when `mtime` is within `quarantine_days` (default 30) — this routes the file to `_unknown/` instead of dumping it in the current month. This is the central feature that makes chronosort robust against freshly-downloaded batches with stale-looking mtimes.

### Config resolution order

CLI flag (if provided) > user config file (`~/.chronosortrc.toml` or `--config PATH`) > hardcoded `_DEFAULTS` in `cli.py`. `argparse` defaults are all set to `None` on purpose so that `cli._resolve()` can tell "flag not provided" from "flag set to False".

### Phase events and reporters

Events declared in `chronosort/events.py::Events`:

| Event | Payload | Fired by |
|---|---|---|
| `SCAN_PHASE_STARTED` / `_DONE` | `count` on DONE | `Sorter.run` before/after `_scan_source` |
| `SIDECAR_FILTER_STARTED` / `_DONE` | `sidecars`, `media` on DONE | `Sorter.run` around `_filter_sidecars` |
| `EXTRACTION_PHASE_STARTED` / `_DONE` | `total` | `Sorter.run` around the extraction loop |
| `PLANNING_PHASE_STARTED` / `_DONE` | `total` | `Sorter.run` around the planning list-comp |
| `EXECUTION_PHASE_STARTED` / `_DONE` | `total` | `Sorter.run` around the execution loop |
| `FILE_EXTRACTED` | `index`, `total`, `source` | per-file during extraction |
| `EXTRACTOR_TIMED` | `extractor_name`, `duration_ms` | per `extractor.extract()` call in `_extract_one` |
| `DATE_EXTRACTED` | `source`, `folder`, `path` | `_execute` before each operation |
| `OPERATION_DONE` / `_FAILED` | `description`, `source`, `size_bytes`, `message` | `_execute` after each operation |

The **payload key `extractor_name`** (not `name`) avoids collision with `EventBus.publish(name, **payload)` where `name` is the event name itself.

Reporters in `chronosort/reporter.py`, all attached by `Sorter.run()`:

- `StatsReporter` — per-source counter, per-status counter, outlier-month detection. Prints the `📋 RÉSUMÉ` block.
- `ProgressReporter` — multi-phase live counter. Uses `\r\x1b[K` to refresh a single line. Maintains a 100-item `deque` of `(timestamp, done_count)` for throughput/ETA. Silent in `--verbose` mode.
- `PerformanceReporter` — wall-clock per phase + volume + top-5 extractors. Prints `⏱️ PERFORMANCE` after `StatsReporter`.
- `VerboseLogger` — per-file lines, only attached when `config.verbose`.

### Reporters attach to the EventBus

`orchestrator.Sorter` always instantiates `StatsReporter` and `ProgressReporter`; `VerboseLogger` is only attached when `config.verbose`. Adding a new reporter means: write a class with an `attach(bus)` method that subscribes to events from `chronosort.events.Events`, then instantiate it in `Sorter.run()`. No core code needs to change.

### Silencing third-party logs

`hachoir`, `pypdf`, `Pillow` emit noise by default. `cli._silence_third_party_logs()` is called before any extractor runs: it sets the stdlib `logging` level for those loggers to `ERROR`, and **additionally** disables hachoir's own channel (`hachoir.core.config.quiet = True`, `hachoir.core.log.log.use_print = False`, and replaces its `on_new_message` callback with a no-op) since hachoir does not use the standard logging module. The `--debug` flag re-enables everything.

## Gotchas

- **Do not mutate `mtime` in tests.** The `sample_files` fixture creates files with `tmp_path.write_bytes(...)` so their mtime is "now" — which falls into the quarantine window at the default `quarantine_days=30`. Integration tests rely on this to validate the quarantine behaviour (see `test_sorter_disables_filename_dates`). When adding tests that need a specific mtime source, either disable quarantine via `quarantine_enabled=False` or `os.utime` the files to an older date.
- **`unique_destination()` reserves what it returns.** Planning runs before execution, so the disk can't reveal that two same-named sources target the same folder; `LocalFileStore` keeps a case-folded `_reserved` set. Call it exactly once per planned file. `copy`/`move` raise `FileExistsError` rather than overwrite.
- **`Sorter.from_config` picks the FileStore based on `dry_run`.** Dry-run uses `DryRunFileStore` which keeps a `_virtual_created` set so subsequent `unique_destination` calls correctly avoid collisions even though nothing is written to disk.
- **Paths in operations are stored as absolute.** `SortConfig.__post_init__` resolves source/destination early. Journal entries roundtrip via `str(Path)` → `Path(...)` which is platform-dependent — journals produced on Windows won't undo on Linux and vice-versa.
- **Commit style.** Terse, imperative subject line. Do **not** add `Co-Authored-By: Claude` or similar trailers — the repo owner explicitly does not want them.
