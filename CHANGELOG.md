# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
