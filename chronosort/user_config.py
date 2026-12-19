"""Lecture d'un fichier de config utilisateur optionnel.

Emplacement par défaut:
    ~/.chronosortrc.toml

Format (toutes les clés sont optionnelles):

    [defaults]
    workers = 8
    quarantine_days = 60
    journal_dir = "/home/me/chronosort-journals"
    verbose = true

Les flags CLI l'emportent toujours sur les valeurs du fichier.
"""

from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover - fallback Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]


_ALLOWED_KEYS = {
    "move", "dry_run", "no_duplicates", "delete_duplicates", "clean_empty",
    "verbose", "use_filename_dates", "quarantine_enabled", "quarantine_days",
    "workers", "journal_dir", "prefer_filename", "takeout",
    "images_folder", "videos_folder", "documents_folder",
}


def default_config_path() -> Path:
    return Path.home() / ".chronosortrc.toml"


def load(path: Path | None = None) -> dict:
    """Retourne un dict des defaults utilisateur, ou {} si aucun fichier."""
    path = path or default_config_path()
    if not path.exists():
        return {}
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    raw = data.get("defaults", {})
    return {k: v for k, v in raw.items() if k in _ALLOWED_KEYS}
