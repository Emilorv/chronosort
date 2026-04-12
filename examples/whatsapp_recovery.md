# Recovering a WhatsApp media dump

## Problem

WhatsApp backups and exports strip EXIF data. The media files (`IMG-YYYYMMDD-WAxxxx.jpg`, `VID-YYYYMMDD-WAxxxx.mp4`) have all their modification times set to "now" after the export, so a naive sort would dump everything into the current month.

## Solution

`chronosort` parses the date from the filename itself — the `YYYYMMDD` segment in the WhatsApp naming convention is ground truth.

```bash
chronosort sort "~/Downloads/WhatsApp Media" "~/Pictures/Sorted" --no-duplicates --workers 8
```

## What happens

- `IMG-20240121-WA0158.jpg` → `2024-01/IMG-20240121-WA0158.jpg` (via `filename` extractor)
- `VID-20220720-WA0001.mp4` → `2022-07/VID-20220720-WA0001.mp4`
- Any file whose name can't be parsed and whose mtime is recent (< 30 days) → `_unknown/` for manual review.

## Inspect a single file first

```bash
chronosort inspect "~/Downloads/WhatsApp Media/IMG-20240121-WA0158.jpg"
```

Output shows which extractor wins and what folder the file would land in.
