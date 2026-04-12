import json
from datetime import datetime
from pathlib import Path

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


def find_takeout_sidecar(media_path: Path) -> Path | None:
    """Retourne le chemin du sidecar Google Takeout associé au média, s'il existe.

    Variantes de nommage couvertes:
      - IMG_1234.jpg.json                                (ancien format)
      - IMG_1234.jpg.supplemental-metadata.json          (format 2023+)
      - IMG_1234.json                                    (extension remplacée)
    """
    candidates = [
        media_path.with_name(media_path.name + ".json"),
        media_path.with_name(media_path.name + ".supplemental-metadata.json"),
        media_path.with_suffix(".json"),
    ]
    for candidate in candidates:
        if candidate.exists() and candidate != media_path:
            return candidate
    return None


def is_takeout_sidecar_for_peer(sidecar: Path, candidate_peers: set[Path]) -> bool:
    """Détermine si un fichier .json est un sidecar Takeout en vérifiant
    qu'un média peer existe dans le set fourni. Ne lit pas le contenu."""
    if sidecar.suffix.lower() != ".json":
        return False
    # Pattern A: <media>.<ext>.json → strip final .json
    base = sidecar.with_suffix("")
    if base in candidate_peers:
        return True
    # Pattern B: <media>.<ext>.supplemental-metadata.json
    name = sidecar.name
    suffix = ".supplemental-metadata.json"
    if name.endswith(suffix):
        trimmed = name[: -len(suffix)]
        peer = sidecar.parent / trimmed
        if peer in candidate_peers:
            return True
    return False


@register
class GoogleTakeoutSidecarExtractor(DateExtractor):
    """Lit la date depuis le JSON Google Takeout voisin du média.

    Le JSON contient `photoTakenTime.timestamp` (Unix seconds) qui est la
    date ground-truth, conservée par Google même quand l'EXIF du média a été
    scrubé à l'export.
    """

    name = "sidecar"
    priority = 12  # après EXIF (10), avant vidéo (15)

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        sidecar = find_takeout_sidecar(file.path)
        if sidecar is None:
            return None
        try:
            with open(sidecar, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return None

        for key in ("photoTakenTime", "creationTime"):
            node = data.get(key)
            if not isinstance(node, dict):
                continue
            ts = node.get("timestamp")
            if ts is None:
                continue
            try:
                dt = datetime.fromtimestamp(int(ts))
            except (ValueError, OSError, TypeError):
                continue
            if is_valid_date(dt, clock):
                return DateResult(dt=dt, source=DateSource.SIDECAR,
                                  confidence=Confidence.HIGH)
        return None
