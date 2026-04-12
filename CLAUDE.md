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

Inside `Sorter.run()`:

1. **Collect** files via `source.rglob("*")`. `_collect_files` has a subtle guard: it only filters out paths under `destination` when `destination` is **not** an ancestor of `source`. This keeps the common "re-sort a messy subfolder into its parent" case working (e.g., source = `/sorted/2026-03`, destination = `/sorted`).
2. **Extract dates** via `_extract_dates`, which optionally parallelises through a `ThreadPoolExecutor` when `config.workers > 1`. The extractor pipeline is built by `extractors.base.build_pipeline()` from the registry, sorted by `priority` (lower = earlier). First extractor to return a non-None `DateResult` wins.
3. **Plan** (`_plan`) turns each `(file, date)` into a `FileOperation` subclass: `CopyOperation`, `MoveOperation`, `DeleteOperation`, or `SkipOperation` (used for duplicates and "already-sorted" cases). Quarantine date results route to `destination / config.quarantine_folder` (default `_unknown`).
4. **Execute** each operation. Before execution the op is written to the journal as `planned`; after success as `done`, or `failed` with the error message. Events are published to the `EventBus` so reporters can tally.

### The four core abstractions

| Abstraction | Location | Purpose |
|---|---|---|
| `DateExtractor` (ABC + `@register`) | `chronosort/extractors/base.py` | Strategy pattern for date sources. Adding a source = new file decorated with `@register`, imported from `chronosort/extractors/__init__.py`. |
| `FileOperation` (ABC + `register_op`) | `chronosort/operations/base.py` | Command pattern. Each op implements `execute(store)`, `undo(store)`, `to_json()`, `from_json()`. `deserialize()` looks up the op class by `op_type`. |
| `FileStore` (ABC) | `chronosort/storage/base.py` | Filesystem I/O abstraction. `LocalFileStore` for real runs, `DryRunFileStore` for previews (simulates writes, tracks virtual paths so `unique_destination` stays correct across the run). |
| `Journal` | `chronosort/journal/store.py` | Append-only JSONL. Each line is `{status, op, message}`. `journal/replay.py` indexes entries by op key, keeps the latest status per op, and implements `resume` (replay `planned` entries) and `undo` (reverse `done` entries in reverse order). `NullJournal` is used when no `--journal-dir` is provided. |

### Extractor priorities (lower = earlier)

EXIF=10, Sidecar=12, Video=15, PDF=18, Office=18, Filename=20, Quarantine=50, Filesystem=100.

The **Sidecar** extractor reads Google Takeout `.json` files neighbouring a media (`IMG.jpg.json`, `IMG.jpg.supplemental-metadata.json`, `IMG.json`). These `.json` files are also detected as sidecars in `Sorter._collect_files` (via `is_takeout_sidecar_for_peer`) and excluded from the operations list — they never appear in the destination.

The **Quarantine** extractor is deliberately placed after the reliable sources but before the filesystem fallback. It returns `DateResult.unknown()` (no datetime) when `mtime` is within `quarantine_days` (default 30) — this routes the file to `_unknown/` instead of dumping it in the current month. This is the central feature that makes chronosort robust against freshly-downloaded batches with stale-looking mtimes.

### Config resolution order

CLI flag (if provided) > user config file (`~/.chronosortrc.toml` or `--config PATH`) > hardcoded `_DEFAULTS` in `cli.py`. `argparse` defaults are all set to `None` on purpose so that `cli._resolve()` can tell "flag not provided" from "flag set to False".

### Reporters attach to the EventBus

`orchestrator.Sorter` always instantiates `StatsReporter` and `ProgressReporter`; `VerboseLogger` is only attached when `config.verbose`. Adding a new reporter means: write a class with an `attach(bus)` method that subscribes to events from `chronosort.events.Events`, then instantiate it in `Sorter.run()`. No core code needs to change.

### Silencing third-party logs

`hachoir`, `pypdf`, `Pillow` emit noise by default. `cli._silence_third_party_logs()` is called before any extractor runs: it sets the stdlib `logging` level for those loggers to `ERROR`, and **additionally** disables hachoir's own channel (`hachoir.core.config.quiet = True`, `hachoir.core.log.log.use_print = False`, and replaces its `on_new_message` callback with a no-op) since hachoir does not use the standard logging module. The `--debug` flag re-enables everything.

## Gotchas

- **Do not mutate `mtime` in tests.** The `sample_files` fixture creates files with `tmp_path.write_bytes(...)` so their mtime is "now" — which falls into the quarantine window at the default `quarantine_days=30`. Integration tests rely on this to validate the quarantine behaviour (see `test_sorter_disables_filename_dates`). When adding tests that need a specific mtime source, either disable quarantine via `quarantine_enabled=False` or `os.utime` the files to an older date.
- **`Sorter.from_config` picks the FileStore based on `dry_run`.** Dry-run uses `DryRunFileStore` which keeps a `_virtual_created` set so subsequent `unique_destination` calls correctly avoid collisions even though nothing is written to disk.
- **Paths in operations are stored as absolute.** `SortConfig.__post_init__` resolves source/destination early. Journal entries roundtrip via `str(Path)` → `Path(...)` which is platform-dependent — journals produced on Windows won't undo on Linux and vice-versa.
- **Commit style.** Terse, imperative subject line. Do **not** add `Co-Authored-By: Claude` or similar trailers — the repo owner explicitly does not want them.
