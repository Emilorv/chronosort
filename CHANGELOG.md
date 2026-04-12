# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
