# Sorting a mixed external drive

An old external drive with 20+ years of photos, videos, phone dumps, scanned PDFs, Office docs — everything in a messy tree.

## Recommended invocation

```bash
chronosort sort "E:\Archive" "F:\Sorted" \
  --move \
  --no-duplicates \
  --clean-empty \
  --workers 8 \
  --journal-dir ./journals
```

Flags:
- `--move` — free space on the source drive as files are placed.
- `--no-duplicates` — identical files already in `F:\Sorted` are skipped (same name + size + SHA-256).
- `--clean-empty` — removes the now-empty directory tree in `E:\Archive` after sorting.
- `--workers 8` — parallelises EXIF / video / PDF metadata reading and hashing.
- `--journal-dir` — writes a `run-YYYYMMDD-HHMMSS.jsonl` transaction log. Enables `resume` and `undo`.

## If something goes wrong mid-run

The process is interrupted (power outage, crash, `Ctrl+C`). Re-launch with:

```bash
chronosort resume ./journals/run-20260412-173615.jsonl
```

Only the operations that never completed are replayed.

## Rolling back a botched sort

```bash
chronosort undo ./journals/run-20260412-173615.jsonl
```

Copy and move operations are reversed in order. `--delete-duplicates` operations are non-reversible and reported as skipped.

## A persistent setup

Put your common flags in `~/.chronosortrc.toml`:

```toml
[defaults]
workers = 8
quarantine_days = 60
verbose = true
journal_dir = "~/chronosort-journals"
```

Then each invocation is just:

```bash
chronosort sort <source> <destination> --move --no-duplicates --clean-empty
```
