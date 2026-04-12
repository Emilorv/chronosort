import os
import shutil
from pathlib import Path

from chronosort.storage.base import FileStore


class LocalFileStore(FileStore):
    def exists(self, path: Path) -> bool:
        return path.exists()

    def size(self, path: Path) -> int:
        return path.stat().st_size

    def mkdir(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def copy(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(source), str(destination))

    def move(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))

    def delete(self, path: Path) -> None:
        path.unlink()

    def unique_destination(self, destination: Path) -> Path:
        if not destination.exists():
            return destination
        stem = destination.stem
        suffix = destination.suffix
        parent = destination.parent
        counter = 1
        while True:
            candidate = parent / f"{stem}_{counter}{suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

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
    """Lecture réelle, écriture simulée. Les destinations "créées" pendant le run
    sont mémorisées pour que unique_destination() les voie."""

    def __init__(self):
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

    def unique_destination(self, destination: Path) -> Path:
        # Utilise self.exists() pour voir les chemins virtuellement créés
        # pendant le dry-run, sinon deux fichiers pourraient sembler vouloir
        # atterrir au même endroit.
        if not self.exists(destination):
            return destination
        stem = destination.stem
        suffix = destination.suffix
        parent = destination.parent
        counter = 1
        while True:
            candidate = parent / f"{stem}_{counter}{suffix}"
            if not self.exists(candidate):
                return candidate
            counter += 1
