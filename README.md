# chronosort

Sort files from any folder into a clean `YYYY-MM` date-based structure. Ideal for organizing years of photos, videos, and documents scattered across drives.

## How it works

For each file, the best available date is used (in priority order):

1. **EXIF date** (photos) -- requires [Pillow](https://pypi.org/project/Pillow/)
2. **Modification date**
3. **Creation date** (Windows) / metadata change date (Linux/macOS)

Files are then sorted into folders like:

```
destination/
  2019-03/
  2021-08/
  2024-12/
```

## Installation

```bash
git clone https://github.com/hatimmrabet/chronosort.git
cd chronosort
pip install -r requirements.txt
```

> Pillow is optional. Without it, EXIF dates won't be read and the script will fall back to filesystem dates.

## Usage

```bash
# Copy files (default)
python sort_files_by_date.py <source> <destination>

# Move files instead of copying
python sort_files_by_date.py <source> <destination> --move

# Preview without touching anything
python sort_files_by_date.py <source> <destination> --dry-run

# Skip duplicate files (same name + size + SHA-256)
python sort_files_by_date.py <source> <destination> --no-duplicates

# Delete duplicate source files when a copy already exists at destination
python sort_files_by_date.py <source> <destination> --delete-duplicates

# Remove empty folders in source after sorting
python sort_files_by_date.py <source> <destination> --clean-empty

# Show per-file details
python sort_files_by_date.py <source> <destination> --verbose
```

Flags can be combined:

```bash
python sort_files_by_date.py "D:\Photos" "E:\Sorted" --move --no-duplicates --clean-empty --verbose
```

> **Tip:** Paths with spaces must be wrapped in quotes.

## Options

| Flag | Description |
|---|---|
| `--move` | Move files instead of copying (default: copy) |
| `--dry-run` | Show what would happen without making changes |
| `--no-duplicates` | Skip files that already exist at destination (name + size + SHA-256) |
| `--delete-duplicates` | Delete source duplicates (keeps the destination version) |
| `--clean-empty` | Remove empty directories left in source after sorting |
| `--verbose` | Print every file operation (default: progress counter only) |

## Duplicate detection

Duplicates are detected in 3 steps for performance:

1. **Filename** match
2. **File size** match
3. **SHA-256 hash** -- partial (first 1 MB) then full if needed

This avoids hashing large files unnecessarily.

## License

[MIT](LICENSE)
