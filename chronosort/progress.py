"""Feedback visuel: spinner pour phases sans total connu + helpers de formatage."""

import sys
import threading
import time
from contextlib import AbstractContextManager

_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
_CLEAR = "\r\x1b[K"  # retour chariot + efface jusqu'en fin de ligne


def format_duration(seconds: float) -> str:
    """Format human-friendly: 520ms, 4.2s, 1m 12s, 2h 5m."""
    if seconds < 1:
        return f"{int(seconds * 1000)}ms"
    if seconds < 60:
        return f"{seconds:.1f}s"
    if seconds < 3600:
        mins, secs = divmod(int(seconds), 60)
        return f"{mins}m {secs}s"
    hours, rem = divmod(int(seconds), 3600)
    mins = rem // 60
    return f"{hours}h {mins}m"


def format_bytes(n: int) -> str:
    """Format human-friendly: 523 B, 1.2 KB, 45.6 MB, 2.1 GB."""
    if n < 1024:
        return f"{n} B"
    for unit, threshold in (("KB", 1024), ("MB", 1024**2), ("GB", 1024**3), ("TB", 1024**4)):
        if n < threshold * 1024:
            return f"{n / threshold:.1f} {unit}"
    return f"{n / 1024**4:.1f} TB"


def format_count(n: int) -> str:
    """Add thin space thousand separators: 1 234 567."""
    return f"{n:,}".replace(",", "\u202f")


class Spinner(AbstractContextManager):
    """Animation rotative pour les phases sans total connu.

    Tourne dans un thread daemon, refresh toutes les 100 ms. À la sortie du
    `with`, affiche un check-mark avec la durée écoulée.

    Usage:
        with Spinner("Scanning source") as sp:
            files = do_scan()
            sp.update(f"found {len(files)} files so far")  # optionnel
    """

    def __init__(self, message: str, *, stream=None, enabled: bool = True, interval: float = 0.1):
        self.message = message
        self.stream = stream if stream is not None else sys.stdout
        self.enabled = enabled
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._start_time: float = 0.0
        self._suffix: str = ""
        self._lock = threading.Lock()

    def __enter__(self) -> "Spinner":
        self._start_time = time.perf_counter()
        if self.enabled:
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        elapsed = time.perf_counter() - self._start_time
        if self.enabled:
            marker = "✗" if exc_type is not None else "✓"
            line = f"{_CLEAR}{marker} {self.message}"
            suffix = self._suffix
            if suffix:
                line += f" ({suffix}, {format_duration(elapsed)})"
            else:
                line += f" ({format_duration(elapsed)})"
            try:
                self.stream.write(line + "\n")
                self.stream.flush()
            except (OSError, ValueError):
                pass

    def update(self, suffix: str) -> None:
        """Change the detail line displayed next to the spinner (thread-safe)."""
        with self._lock:
            self._suffix = suffix

    def _spin(self) -> None:
        i = 0
        while not self._stop.is_set():
            with self._lock:
                suffix = self._suffix
            frame = _FRAMES[i % len(_FRAMES)]
            line = f"{_CLEAR}{frame} {self.message}"
            if suffix:
                line += f" — {suffix}"
            try:
                self.stream.write(line)
                self.stream.flush()
            except (OSError, ValueError):
                return
            i += 1
            self._stop.wait(self.interval)
