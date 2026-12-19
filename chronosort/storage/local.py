import os
import shutil
from pathlib import Path

from chronosort.storage.base import FileStore


def _reservation_key(path: Path) -> str:
    # Case-insensitive on purpose: Windows and macOS filesystems treat
    # IMG.jpg and img.JPG as the same file, so they must not share a target.
    return str(path).casefold()


class LocalFileStore(FileStore):
    def __init__(self):
        # Destinations handed out by unique_destination() during this run.
        # Planning happens before execution, so the disk alone cannot tell us
        # that two same-named sources are headed for the same folder.
        self._reserved: set[str] = set()

    def exists(self, path: Path) -> bool:
        return path.exists()

    def size(self, path: Path) -> int:
        return path.stat().st_size

    def mkdir(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def copy(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise FileExistsError(f"Refusing to overwrite existing file: {destination}")
        shutil.copy2(str(source), str(destination))

    def move(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise FileExistsError(f"Refusing to overwrite existing file: {destination}")
        shutil.move(str(source), str(destination))

    def delete(self, path: Path) -> None:
        path.unlink()

    def _is_taken(self, path: Path) -> bool:
        return _reservation_key(path) in self._reserved or self.exists(path)

    def unique_destination(self, destination: Path) -> Path:
        """Return a free path for `destination`, appending _1, _2, ... to the stem
        if needed, and reserve it so later calls in the same run skip it."""
        candidate = destination
        counter = 1
        while self._is_taken(candidate):
            candidate = destination.parent / f"{destination.stem}_{counter}{destination.suffix}"
            counter += 1
        self._reserved.add(_reservation_key(candidate))
        return candidate

    def clean_empty_dirs(
        self, root: Path, ignorable_names: frozenset[str] | set[str] | None = None
    ) -> tuple[int, int]:
        removed = 0
        skipped = 0
        ignorable = set(ignorable_names) if ignorable_names else set()
        for dirpath, _, _ in os.walk(str(root), topdown=False):
            if dirpath == str(root):
                continue
            try:
                entries = os.listdir(dirpath)
            except OSError:
                skipped += 1
                continue

            # Si toutes les entrées restantes sont des fichiers ignorables, on les
            # supprime pour libérer le dossier.
            if entries and ignorable and all(e in ignorable for e in entries):
                try:
                    for entry in entries:
                        os.remove(os.path.join(dirpath, entry))
                    entries = []
                except OSError:
                    pass  # on laissera le rmdir échouer plus bas

            if not entries:
                try:
                    os.rmdir(dirpath)
                    removed += 1
                except OSError:
                    skipped += 1
        return removed, skipped


class DryRunFileStore(LocalFileStore):
    """Real reads, simulated writes. Destinations "created" during the run are
    remembered so exists() reports them."""

    def __init__(self):
        super().__init__()
        self._virtual_created: set[Path] = set()

    def exists(self, path: Path) -> bool:
        if path in self._virtual_created:
            return True
        return super().exists(path)

    def mkdir(self, path: Path) -> None:
        self._virtual_created.add(path)

    def copy(self, source: Path, destination: Path) -> None:
        self._virtual_created.add(destination)

    def move(self, source: Path, destination: Path) -> None:
        self._virtual_created.add(destination)

    def delete(self, path: Path) -> None:
        self._virtual_created.discard(path)

    def clean_empty_dirs(
        self, root: Path, ignorable_names: frozenset[str] | set[str] | None = None
    ) -> tuple[int, int]:
        return (0, 0)
