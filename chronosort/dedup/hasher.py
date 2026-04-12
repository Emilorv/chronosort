import hashlib
from pathlib import Path


class ChunkedHasher:
    """SHA-256 par chunks. max_bytes=0 signifie fichier complet."""

    def __init__(self, buf_size: int = 65536):
        self.buf_size = buf_size

    def hash(self, path: Path, max_bytes: int = 0) -> str:
        h = hashlib.sha256()
        read_total = 0
        with open(path, "rb") as f:
            while True:
                to_read = self.buf_size if max_bytes == 0 else min(self.buf_size, max_bytes - read_total)
                if to_read <= 0:
                    break
                data = f.read(to_read)
                if not data:
                    break
                h.update(data)
                read_total += len(data)
                if max_bytes and read_total >= max_bytes:
                    break
        return h.hexdigest()
