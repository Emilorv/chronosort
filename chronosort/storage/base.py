from abc import ABC, abstractmethod
from pathlib import Path


class FileStore(ABC):
    """Abstraction des opérations filesystem. Permet une implémentation réelle
    (LocalFileStore), un dry-run (DryRunFileStore) ou un mock pour les tests."""

    @abstractmethod
    def exists(self, path: Path) -> bool: ...

    @abstractmethod
    def size(self, path: Path) -> int: ...

    @abstractmethod
    def mkdir(self, path: Path) -> None: ...

    @abstractmethod
    def copy(self, source: Path, destination: Path) -> None: ...

    @abstractmethod
    def move(self, source: Path, destination: Path) -> None: ...

    @abstractmethod
    def delete(self, path: Path) -> None: ...

    @abstractmethod
    def unique_destination(self, destination: Path) -> Path:
        """Si `destination` existe, retourne un chemin libre avec suffixe _1, _2, ..."""

    @abstractmethod
    def clean_empty_dirs(
        self, root: Path, ignorable_names: frozenset[str] | set[str] | None = None
    ) -> tuple[int, int]:
        """Supprime les dossiers vides sous `root`.

        Si `ignorable_names` est fourni, un dossier est considéré vide même s'il
        ne contient que des fichiers dont le nom est dans ce set (ex: album-level
        `métadonnées.json` des Takeout). Ces fichiers sont supprimés avant le dossier.

        Retourne (removed, skipped).
        """
