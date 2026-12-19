# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Optional folders per file type** — `--images-folder`, `--videos-folder` and `--documents-folder` (everything that is not an image or video) put that type under its own folder, e.g. `images/2024-03/IMG.jpg`. Pass a name to choose it: `--images-folder Bilder` → `Bilder/2024-03/IMG.jpg`. Off by default; types without a flag stay in the plain `YYYY-MM` folders. Config-file keys `images_folder` / `videos_folder` / `documents_folder` take a name, `true` (default name) or `false`.
- `sort` now reports an invalid configuration (e.g. a folder name containing `/`) as a one-line error instead of a traceback.

### Changed
- All CLI output (summary, progress, help, prompts) is now in English. Confirmation prompts accept `yes`/`y`.

### Fixed
- **Same-named files overwrote each other** in real (non dry-run) runs: destinations were picked during planning, before anything was written, so every `IMG_1234.jpg` got the same target and only the last copy survived. Planned destinations are now reserved (case-insensitively), so copies become `IMG_1234_1.jpg`, `IMG_1234_2.jpg`, … `LocalFileStore.copy`/`move` also refuse to overwrite an existing file.

## [0.6.0] - 2026-04-16

### Added
- **`chronosort duplicates <folder>`** subcommand — scans a folder for duplicate files by name + size (no I/O reading by default, instant on large volumes). Optional `--verify` confirms with SHA-256 hash. Identifies the "original" via heuristic scoring (no copy suffixes, shorter name, older folder). Actions: `--delete` (remove duplicates, keep original), `--move-to DIR` (isolate duplicates). Filters: `--no-videos`, `--ext`, `--exclude-ext`, `--min-size`, `--max-size`. Output: text report or `--json`.

## [0.5.0] - 2026-04-12

### Added
- **`--prefer-filename` flag** — promotes the filename extractor to priority 5 (before EXIF) for the duration of the run. Strict regex patterns make filename matches reliable; non-matches fall through to the normal metadata extractors. Main benefit: on phone dumps where filenames already carry the date, no file is opened just to read EXIF/hachoir/pypdf. 10–40× speedup on video-heavy corpora.
- **`--takeout` flag** — promotes the Google Takeout sidecar extractor to priority 3 (before EXIF). Optimised for Google Takeout exports where `photoTakenTime` in the `.json` is the authoritative date; EXIF is often stripped or altered by Google's pipeline.
- The two flags are **mutually exclusive**, enforced both in `SortConfig.__post_init__` and via `argparse.add_mutually_exclusive_group()`.

### Unchanged
- Default pipeline priorities stay as in 0.4.x: EXIF → Sidecar → Video → PDF/Office → Filename → Quarantine → Filesystem. Add a flag only if your corpus benefits from it.

### Fixed — Google Takeout robustness
- **Truncated sidecars** — Google shortens long filenames and `.supplemental-metadata.json` becomes `.supple.json` or similar. `find_takeout_sidecar` now falls back to a (cached) directory scan for `<media>.*.json` patterns, and `is_takeout_sidecar_for_peer` strips suffix segments progressively. On a real 53k-file Takeout this recovered 1127 previously-orphaned sidecars.
- **Album-level JSONs** — files like `métadonnées.json`, `metadata.json`, or any `.json` containing `photoTakenTime`/`albumData` are now identified and excluded from the destination. The new `is_takeout_json()` wraps peer matching + known-name detection + a 4KB content sniff.
- **Per-directory scan cache** in `GoogleTakeoutSidecarExtractor` so large Takeouts with thousands of photos per album don't re-scan the same folder per photo.

### Added — Live feedback and phase-aware UX
- **Spinner** during silent phases (scan, sidecar filtering, planning) so the terminal never looks frozen. Five distinct phases are now visible: Scan → Sidecar filter → Extraction → Planning → Execution.
- **Live counter with ETA** during extraction and execution, with a sliding-window throughput calculation (files/s, ETA in seconds/minutes).
- New `chronosort/progress.py` with `Spinner` context manager + `format_duration`, `format_bytes`, `format_count` helpers.
- New events on the bus: `SCAN_PHASE_STARTED/DONE`, `SIDECAR_FILTER_STARTED/DONE`, `EXTRACTION_PHASE_STARTED/DONE`, `PLANNING_PHASE_STARTED/DONE`, `EXECUTION_PHASE_STARTED/DONE`, `FILE_EXTRACTED`, `EXTRACTOR_TIMED`.
- `ProgressReporter` rewritten to handle multi-phase counters (old constructor `total=...` removed; total is now derived from phase events).

### Added — Performance report after the run
- New `PerformanceReporter` prints an `⏱️ PERFORMANCE` block after the `RÉSUMÉ`:
  - Wall-clock duration per phase + throughput (files/s, MB/s during execution)
  - Total data volume and average file size
  - Top 5 most expensive extractors (total time + ms/call + call count)
- Each `extractor.extract()` call is timed in `Sorter._extract_one` and published via `EXTRACTOR_TIMED`.

### Added — Sidecar cleanup in `--move` mode
- When `--move` is active and a media has a Google Takeout sidecar, the sidecar is deleted from the source after the move succeeds. This unblocks `--clean-empty` on Takeout album folders.
- In `--copy` mode (default), the sidecar is preserved with the original.
- If the move fails, the sidecar is preserved so a retry still has the date information available.
- `LocalFileStore.clean_empty_dirs` accepts `ignorable_names={"métadonnées.json", "metadata.json"}` and removes those album descriptors if they're the only thing left before attempting `rmdir`.

### Changed
- Header output uses a consistent label-colon-value format with aligned columns (`Source`, `Destination`, `Mode`, `Workers`, `Noms fichier`, `Takeout`, `Quarantaine`, `Dry-run`, `Journal`).
- `DryRunFileStore.unique_destination` already honoured virtual state (0.4.0 fix); no change here.

## [0.4.1] - 2026-04-12

### Fixed
- CI: bumped `actions/checkout@v4→v6`, `actions/setup-python@v5→v6`, `actions/upload-artifact@v4→v7` so the workflow runs natively on Node.js 24 instead of the deprecated Node.js 20. Silences the five deprecation warnings that appeared on every build.

## [0.4.0] - 2026-04-12

### Added
- **Google Takeout sidecar extractor** — reads `photoTakenTime` from the `.json` shipped alongside each media in Google Takeout exports. Handles the three naming conventions (`<media>.json`, `<media>.supplemental-metadata.json`, `<stem>.json`). Sidecar `.json` files themselves are detected and excluded from the destination — only the media is sorted.
- **Test suite expanded from 29 to 176 tests** across 20 files, with `pytest-cov` reaching 91% coverage.
- **GitHub Actions CI** — Ubuntu/Windows/macOS matrix (reduced to stay affordable on private repos), ruff + pytest, `concurrency` cancels obsolete builds.
- `.gitattributes` to normalise line endings and silence CRLF warnings.

### Fixed
- `__version__` in `chronosort/__init__.py` was out of sync with `pyproject.toml`. The project version is now declared as `dynamic` in `pyproject.toml` and read from `__init__.py` by hatchling — a single source of truth.
- `_collect_files` no longer filters out every file when the source is nested inside the destination (e.g., re-sorting `sorted/2026-03` into `sorted/`).
- Files already at their correct destination folder are now marked as `SkipOperation` with reason `already-sorted` instead of failing with `SameFileError`.
- `DryRunFileStore.unique_destination` now honours its virtual state so dry-run output matches what a real run would produce (two files with the same name no longer collide silently).
- Third-party library noise (`hachoir` autofix warnings on stdout, `pypdf`, `Pillow`) is silenced by default. Use `--debug` to re-enable.


## [0.3.0]

### Added
- **Video metadata extractor** (`hachoir`) — reads creation date from MP4, MOV, MKV, AVI, WebM, and more. No `ffmpeg` dependency.
- **PDF extractor** (`pypdf`) — reads `/CreationDate` from PDF metadata.
- **Office documents extractor** — pure stdlib (`zipfile` + `xml.etree`) reads creation date from `.docx`, `.xlsx`, `.pptx` and OpenDocument `.odt`, `.ods`, `.odp`.
- **`chronosort inspect <path>`** subcommand — shows which date each extractor would return for a given file, useful for debugging.
- **User config file** `~/.chronosortrc.toml` — preset `workers`, `quarantine_days`, `verbose`, etc. CLI flags override the file.
- **`pyproject.toml`** with `hatchling` build backend, `[project.scripts] chronosort = "chronosort.cli:main"` entry point, and `[project.optional-dependencies]` for `exif`, `video`, `pdf`, `all`, `dev`.
- **Test suite** (`tests/`) covering filename parsing, Office extractor, operation serialization, journal I/O, and end-to-end sorter integration.

### Changed
- Installation is now `pip install .` (or `pip install .[all]`) instead of `pip install -r requirements.txt`.
- Invocation is now `chronosort sort ...` after install, or `python -m chronosort sort ...`.
- `requirements.txt` removed — dependencies live in `pyproject.toml`.

## [0.2.0]

### Added
- Package `chronosort/` refactor with Strategy, Command, Observer and Transaction Journal patterns.
- `resume` and `undo` subcommands backed by an append-only JSONL journal.
- `--workers N` for parallel date extraction and hashing.
- `_unknown/` quarantine for files whose only available date is a suspicious recent mtime.
- Filename date parsing (Samsung, WhatsApp, Screenshot, ISO, Unix ms).

## [0.1.0]

### Added
- Initial script `sort_files_by_date.py` with EXIF + filesystem date sources, duplicate detection, dry-run, move/copy.
