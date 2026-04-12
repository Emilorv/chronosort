import json
from datetime import datetime
from pathlib import Path

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


def find_takeout_sidecar(
    media_path: Path,
    dir_cache: dict[Path, list[str]] | None = None,
) -> Path | None:
    """Retourne le chemin du sidecar Google Takeout associé au média, s'il existe.

    Variantes de nommage couvertes:
      - IMG_1234.jpg.json                                (ancien format)
      - IMG_1234.jpg.supplemental-metadata.json          (format 2023+)
      - IMG_1234.json                                    (extension remplacée)
      - IMG_1234.jpg.supple.json / .suppleme.json / ...  (troncature Google
        quand le nom dépasse ~51 caractères)

    `dir_cache` (optionnel): mapping parent → liste des noms de fichiers pour
    éviter de rescanner le même dossier 27k fois sur un gros Takeout.
    """
    name = media_path.name
    parent = media_path.parent

    # Candidats directs (rapides, pas de scan du dossier)
    direct_candidates = [
        parent / f"{name}.json",
        parent / f"{name}.supplemental-metadata.json",
        media_path.with_suffix(".json"),
    ]
    for candidate in direct_candidates:
        if candidate != media_path and candidate.exists():
            return candidate

    # Fallback: scan du dossier pour capturer les troncatures `<name>.*.json`
    if dir_cache is None:
        try:
            siblings = [p.name for p in parent.iterdir() if p.is_file()]
        except OSError:
            return None
    else:
        if parent not in dir_cache:
            try:
                dir_cache[parent] = [p.name for p in parent.iterdir() if p.is_file()]
            except OSError:
                dir_cache[parent] = []
        siblings = dir_cache[parent]

    prefix = name + "."
    for fname in siblings:
        if fname.startswith(prefix) and fname.lower().endswith(".json"):
            return parent / fname
    return None


def is_takeout_sidecar_for_peer(sidecar: Path, candidate_peers: set[Path]) -> bool:
    """Détermine si un fichier .json est un sidecar Takeout en vérifiant
    qu'un média peer existe dans le set fourni. Ne lit pas le contenu.

    Gère les noms tronqués: on retire `.json` puis on retire progressivement
    chaque suffixe `.xxx` jusqu'à trouver un média peer.
    """
    if sidecar.suffix.lower() != ".json":
        return False
    parent = sidecar.parent
    stem = sidecar.name[:-5]  # strip ".json"

    # Essai direct: le nom complet moins .json correspond à un média
    peer = parent / stem
    if peer in candidate_peers:
        return True

    # Troncature: retire récursivement `.suffixe` jusqu'à trouver un peer
    while "." in stem:
        stem = stem.rsplit(".", 1)[0]
        peer = parent / stem
        if peer in candidate_peers:
            return True
    return False


# Noms connus de fichiers Takeout album-level (pas liés à un média)
_ALBUM_METADATA_STEMS = {"métadonnées", "metadata", "enregistrements_automatiques"}


def is_takeout_json(path: Path, candidate_peers: set[Path]) -> bool:
    """Heuristique large pour identifier un .json Takeout (à exclure du tri) :
    1) appairé à un média (via is_takeout_sidecar_for_peer, troncature incluse),
    2) nom d'album-descripteur connu (métadonnées.json, metadata.json…),
    3) contenu contenant `photoTakenTime` ou `albumData` (sniff des 4 premiers Ko).
    """
    if path.suffix.lower() != ".json":
        return False
    if is_takeout_sidecar_for_peer(path, candidate_peers):
        return True
    if path.stem.lower() in _ALBUM_METADATA_STEMS:
        return True
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(4096)
    except (OSError, UnicodeDecodeError):
        return False
    return '"photoTakenTime"' in head or '"albumData"' in head


@register
class GoogleTakeoutSidecarExtractor(DateExtractor):
    """Lit la date depuis le JSON Google Takeout voisin du média.

    Le JSON contient `photoTakenTime.timestamp` (Unix seconds) qui est la
    date ground-truth, conservée par Google même quand l'EXIF du média a été
    scrubé à l'export.
    """

    name = "sidecar"
    priority = 12  # après EXIF (10), avant vidéo (15)

    def __init__(self):
        # Cache per-dossier: évite de re-scanner le même album 27k fois quand
        # certaines photos tombent dans le fallback (noms tronqués).
        self._dir_cache: dict[Path, list[str]] = {}

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        sidecar = find_takeout_sidecar(file.path, dir_cache=self._dir_cache)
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
