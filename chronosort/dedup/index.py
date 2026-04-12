import threading
from pathlib import Path

from chronosort.dedup.hasher import ChunkedHasher
from chronosort.storage.base import FileStore


PARTIAL_HASH_BYTES = 1048576  # 1 Mo


class DuplicateIndex:
    """Vérifie si un fichier source existe déjà à la destination (même nom, même
    taille, même hash partiel puis complet). Thread-safe pour usage parallèle."""

    def __init__(self, store: FileStore, hasher: ChunkedHasher | None = None):
        self._store = store
        self._hasher = hasher or ChunkedHasher()
        self._lock = threading.Lock()
        self._partial_cache: dict[Path, str] = {}
        self._full_cache: dict[Path, str] = {}

    def _partial(self, path: Path) -> str:
        with self._lock:
            cached = self._partial_cache.get(path)
            if cached is not None:
                return cached
        h = self._hasher.hash(path, max_bytes=PARTIAL_HASH_BYTES)
        with self._lock:
            self._partial_cache[path] = h
        return h

    def _full(self, path: Path) -> str:
        with self._lock:
            cached = self._full_cache.get(path)
            if cached is not None:
                return cached
        h = self._hasher.hash(path)
        with self._lock:
            self._full_cache[path] = h
        return h

    def is_duplicate(self, source: Path, dest_dir: Path) -> bool:
        candidate = dest_dir / source.name
        if not self._store.exists(candidate):
            return False
        if self._store.size(candidate) != self._store.size(source):
            return False
        if self._partial(source) != self._partial(candidate):
            return False
        if self._store.size(source) > PARTIAL_HASH_BYTES:
            return self._full(source) == self._full(candidate)
        return True
