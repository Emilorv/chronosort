# chronosort

**Organize thousands of photos, videos and documents into clean `YYYY-MM` folders — automatically.**

You point chronosort at a messy pile of files. It reads each file's real date (from the photo's EXIF, the video's metadata, the document's creation date, or the filename itself) and places it in a tidy folder like `2021-08/`.

---

## For everyone

### What problem does it solve?

You probably have this:

```
D:\OldDrive\
  Whatsapp Backup 2023\
  Phone dump march\
  Photos tantie\
  DCIM_backup_final(2)\
  ...
```

Thousands of files, no order, the filesystem dates are wrong (because they were downloaded or restored recently), and scrolling through them is painful.

You want this:

```
E:\Sorted\
  2014-08/
  2017-07/
  2021-03/
  2024-01/
  _unknown/        ← files we couldn't date reliably
```

Files with the same name never overwrite each other: the second one becomes `IMG_1234_1.jpg`, the third `IMG_1234_2.jpg`, and so on.

### Separate folders for images, videos and documents

Off by default. Each type gets its own folder only when you ask for it, and you choose the name:

```bash
chronosort sort E:\Dump E:\Sorted --images-folder                  # images → images/
chronosort sort E:\Dump E:\Sorted --images-folder Bilder           # images → Bilder/
chronosort sort E:\Dump E:\Sorted --images-folder Bilder --videos-folder Videoer --documents-folder Dokumenter
```

```
E:\Sorted\
  Bilder/
    2021-03/
    _unknown/
  Videoer/
    2024-01/
  Dokumenter/      ← PDFs, Office files and anything else
    2021-03/
```

Types without a flag stay in the plain `YYYY-MM` folders. The type is decided by file extension. Put these flags **after** the source and destination: a bare `--images-folder` written before them would take the source path as the folder name.

### How does it figure out the real date?

For each file, chronosort tries these sources, in order. The first one that works wins:

1. **Inside the file** — EXIF for photos, container metadata for videos, `/CreationDate` for PDFs, `docProps/core.xml` for Word/Excel/PowerPoint.
2. **Google Takeout sidecar** — if a Google Takeout `.json` sits next to the media (e.g. `IMG_1234.jpg.json`), its `photoTakenTime` is used. The `.json` itself is **never** copied to your sorted folder — we only read it for the date.
3. **From the filename** — recognises common patterns like `IMG-20240121-WA0158.jpg` (WhatsApp), `20170713_141001.mp4` (Samsung), `Screenshot_20230602-001930_...` (Android), ISO dates, Unix timestamps.
4. **From the file system** — the oldest of modification date / creation date / birth date.
5. **Quarantine** — if the only thing we have is a "modified yesterday" date on an obviously old file (classic symptom of a recent download or sync), we don't trust it. The file goes to `_unknown/` instead of polluting the current month.

You can **change the order** for specific corpora:

- `--prefer-filename` → filename jumps to the top (before EXIF). Great for phone dumps where filenames are already reliable and opening every file is pure overhead.
- `--takeout` → sidecar jumps to the absolute top (before EXIF and filename). Use when you re-sort a Google Takeout export — the `.json` sidecars are Google's ground-truth dates.

These two flags are **mutually exclusive** (they'd contradict each other on the same file).

### Install it (Windows / macOS / Linux)

```bash
git clone https://github.com/hatimmrabet/chronosort.git
cd chronosort

# Install with everything: photos + videos + PDFs
python -m pip install ".[all]"
```

> **Windows tip:** if the `chronosort` command isn't recognised after install, use `python -m chronosort ...` instead. It works exactly the same.

### Use it

Always start with a **preview** (`--dry-run`). Nothing is touched, you just see what would happen:

```bash
chronosort sort "D:\Messy stuff" "E:\Sorted" --dry-run
```

Read the summary at the bottom. If a single month contains way more files than the others, chronosort flags it — it usually means those files had wrong filesystem dates. Decide whether to run for real.

Run for real (copy by default, nothing is deleted):

```bash
chronosort sort "D:\Messy stuff" "E:\Sorted"
```

Move instead of copy (frees space on the source drive):

```bash
chronosort sort "D:\Messy stuff" "E:\Sorted" --move --clean-empty
```

Speed things up with multiple workers:

```bash
chronosort sort "D:\Messy stuff" "E:\Sorted" --workers 8
```

### What you see while it runs

Every phase gives you live feedback — you can always tell the tool is working, never guessing whether it crashed:

```
📁 Source:       D:\Messy stuff
📂 Destination:  E:\Sorted
⚙️ Mode:         DÉPLACER
🧵 Workers:      8
🏷️ Noms fichier: activé
🗂️ Takeout:      sidecar JSON prioritaire
🛡️ Quarantaine:  activée (seuil 30j)
------------------------------------------------------------
✓ Scan du dossier source (53 296 fichiers, 4.2s)
✓ Détection des sidecars Takeout (26 296 sidecars, 27 000 médias à trier, 8.1s)
🔎 Extraction des dates: 27 000 / 27 000  (953 /s)
✓ Planification des opérations (27 000 opérations, 3.1s)
🚚 Exécution: 8 732 / 27 000  (462 /s, ETA 39s)
```

At the end, a `⏱️ PERFORMANCE` report summarises durations per phase, throughput, total volume moved, and which extractors were most expensive — useful to understand where time actually went.

### Safety net: the journal

Add `--journal-dir` to record everything the tool does. If anything goes wrong, you can undo:

```bash
# Run with a journal
chronosort sort "D:\Messy stuff" "E:\Sorted" --move --journal-dir ./journals

# If the run was interrupted (crash, Ctrl+C, power loss): pick up where it stopped
chronosort resume ./journals/run-20260412-173615.jsonl

# Don't like the result? Roll everything back
chronosort undo ./journals/run-20260412-173615.jsonl
```

Copy and move operations are fully reversible. Only `--delete-duplicates` is not — that one destroys data.

### Find duplicates

Scan a folder and find all files that have the same name and size (likely duplicates):

```bash
# Just list duplicates (nothing touched)
chronosort duplicates "E:\Sorted"

# Exclude heavy videos for a faster scan
chronosort duplicates "E:\Sorted" --no-videos

# Only check photos
chronosort duplicates "E:\Sorted" --ext jpg,png,heic

# Confirm with SHA-256 hash (slower, zero false positive)
chronosort duplicates "E:\Sorted" --verify

# Export as JSON for scripting
chronosort duplicates "E:\Sorted" --json

# Actually delete duplicates (keeps the original)
chronosort duplicates "E:\Sorted" --delete --dry-run   # preview first
chronosort duplicates "E:\Sorted" --delete              # for real

# Move duplicates to a separate folder instead of deleting
chronosort duplicates "E:\Sorted" --move-to "E:\Duplicates"
```

For each group of duplicates, chronosort guesses the "original" by preferring files without copy suffixes (`_1`, `(1)`, `_copy`, `-edited`), shorter filenames, and files in older-dated folders.

### Debug a single file

Wondering why a specific file ends up somewhere you didn't expect? Ask chronosort:

```bash
chronosort inspect "IMG-20240121-WA0158.jpg"
```

You get the output of every extractor for that file, and which one won.

### Save your favourite flags

Put a `~/.chronosortrc.toml` in your home folder:

```toml
[defaults]
workers = 8
quarantine_days = 60
verbose = true
journal_dir = "~/chronosort-journals"

# Separate folders per type: a name, true (= "images"/"videos"/"documents") or false
images_folder = "Bilder"
videos_folder = "Videoer"
documents_folder = true
```

From then on, every run uses these defaults. CLI flags still override the file when you pass them explicitly.

### All options

| Flag | Meaning |
|---|---|
| `--move` | Move files instead of copying |
| `--dry-run` | Preview only, don't touch anything |
| `--no-duplicates` | Skip files already present at the destination (same name + size + SHA-256) |
| `--delete-duplicates` | Delete source duplicates (non-reversible) |
| `--clean-empty` | Remove empty folders left in the source |
| `--verbose` | Print every file operation |
| `--no-filename-dates` | Don't try to read dates from filenames |
| `--no-quarantine` | Don't quarantine files with recent-only mtime |
| `--images-folder [NAME]` | Put images in their own folder: `images/`, or `NAME/` if given |
| `--videos-folder [NAME]` | Put videos in their own folder: `videos/`, or `NAME/` if given |
| `--documents-folder [NAME]` | Put everything else in its own folder: `documents/`, or `NAME/` if given |
| `--quarantine-days N` | Window considered "suspiciously recent" (default: 30) |
| `--workers N` | Threads for extraction + hashing (default: 1) |
| `--journal-dir DIR` | Record operations so they can be resumed or undone |
| `--prefer-filename` | Try filename patterns before EXIF/metadata (fast for phone dumps) |
| `--takeout` | Google Takeout mode: sidecar JSON takes absolute priority (mutex with `--prefer-filename`) |

**`duplicates` subcommand:**

| Flag | Meaning |
|---|---|
| `--verify` | Confirm with SHA-256 hash (slower but zero false positive) |
| `--no-videos` | Exclude video files from the scan |
| `--ext jpg,png` | Only include these extensions |
| `--exclude-ext mp4,mov` | Exclude these extensions |
| `--min-size N` | Skip files smaller than N (accepts K, M, G suffixes) |
| `--max-size N` | Skip files larger than N |
| `--delete` | Delete duplicates, keep the original |
| `--move-to DIR` | Move duplicates to a separate folder (mutex with `--delete`) |
| `--json` | Output as JSON instead of text |
| `--dry-run` | With `--delete` or `--move-to`: preview without touching |
| `--config PATH` | Use a specific config file instead of `~/.chronosortrc.toml` |
| `--debug` | Show internal library logs (hachoir, pypdf, Pillow) |

---

## For developers

### Requirements

- Python 3.10+
- Optional runtime deps, installed via extras:
  - `chronosort[exif]` → Pillow (JPEG/PNG/HEIC metadata)
  - `chronosort[video]` → hachoir (MP4/MOV/MKV/AVI metadata, no ffmpeg needed)
  - `chronosort[pdf]` → pypdf (PDF creation date)
  - `chronosort[all]` → the three above
  - `chronosort[dev]` → plus pytest and ruff

Office documents (`.docx`, `.xlsx`, `.pptx`, `.odt`, …) are parsed with the standard library only. No extra dependency.

### Design patterns in use

| Pattern | Where | Why |
|---|---|---|
| **Strategy** | `extractors/` | New date source = new file + `@register`. Zero change to the orchestrator. |
| **Command** | `operations/` | Each file op carries `execute()` + `undo()` + `to_json()`. Enables the journal, resume and undo. |
| **Observer / EventBus** | `events.py`, `reporter.py` | Orchestrator emits events; reporters subscribe. Adding a new reporter touches no core code. |
| **Dependency Injection** | `orchestrator.Sorter` | Takes `FileStore`, `Clock`, `Journal`, `EventBus`, `extractors` as constructor args → testable, `--dry-run` just swaps the store. |
| **Transaction Journal** | `journal/` | JSONL append-only log. `resume` re-executes `planned` entries, `undo` reverses `done` ones in reverse order. |
| **Abstract Factory** | `extractors.base.build_pipeline()` | Instantiates only the extractors allowed by the active config. |

### Adding a new date source

1. Create `chronosort/extractors/my_source.py`:

    ```python
    from chronosort.extractors.base import DateExtractor, register, is_valid_date
    from chronosort.core.models import Confidence, DateResult, DateSource

    @register
    class MySourceExtractor(DateExtractor):
        name = "my_source"
        priority = 17                        # lower = tried earlier
        supported_extensions = {".foo", ".bar"}

        def extract(self, file, clock):
            dt = ...                         # your parsing
            if dt and is_valid_date(dt, clock):
                return DateResult(dt=dt, source=DateSource.DOCUMENT,
                                  confidence=Confidence.HIGH)
            return None
    ```

2. Add it to the import list in `chronosort/extractors/__init__.py` so the `@register` decorator fires.

That's it. No other file needs to change.

### Running tests

```bash
python -m pip install ".[dev]"
python -m pytest
```

### Lint

```bash
python -m ruff check .
```

Config lives in `pyproject.toml` under `[tool.ruff]`.

### CLI vs programmatic API

CLI is the supported surface, but you can also drive the sorter from Python:

```python
from chronosort.config import SortConfig
from chronosort.orchestrator import Sorter

cfg = SortConfig(source="...", destination="...", dry_run=True, workers=4)
Sorter.from_config(cfg).run()
```

`Sorter` accepts injected `FileStore`, `Clock`, `EventBus`, `Journal`, and extractor list for tests and custom integrations.

### Noise from third-party libraries

`hachoir`, `pypdf` and `Pillow` emit warnings on malformed files. The CLI silences them by default (including hachoir's non-`logging` channel). Pass `--debug` to re-enable them.

---

## License

[MIT](LICENSE)
