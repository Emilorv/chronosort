"""Détection de doublons par nom + taille, avec scoring d'originalité."""

import json as _json
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from chronosort.dedup.hasher import ChunkedHasher
from chronosort.progress import Spinner, format_bytes, format_count

_COPY_SUFFIX_RE = re.compile(
    r"[_\- ]?\(?\d+\)?$"    # _1, (1), -2, (copy) stripped below
    r"|[_\- ]copy$"
    r"|[_\- ]copie$"
    r"|[_\- ]edited$"
    r"|[_\- ]modifi[ée]$",
    re.IGNORECASE,
)

_COPY_INDICATORS = re.compile(
    r"(_\d+|\(\d+\)|[_\- ](copy|copie|edited|modifi[ée]))$",
    re.IGNORECASE,
)

_MONTH_FOLDER_RE = re.compile(r"^(\d{4})-(\d{2})$")

VIDEO_EXTENSIONS = frozenset({
    ".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".wmv", ".flv", ".3gp",
})


def parse_size(value: str) -> int:
    """Parse '500', '10K', '5M', '2G' into bytes."""
    value = value.strip().upper()
    multipliers = {"K": 1024, "M": 1024**2, "G": 1024**3}
    if value and value[-1] in multipliers:
        return int(float(value[:-1]) * multipliers[value[-1]])
    return int(value)


@dataclass
class DuplicateGroup:
    name: str
    size: int
    original: Path
    duplicates: list[Path] = field(default_factory=list)

    @property
    def reclaimable(self) -> int:
        return self.size * len(self.duplicates)

    def to_dict(self, root: Path) -> dict:
        return {
            "name": self.name,
            "size": self.size,
            "original": str(self.original.relative_to(root)),
            "duplicates": [str(p.relative_to(root)) for p in self.duplicates],
        }


def score_originality(path: Path) -> tuple[int, int, str]:
    """Retourne un tuple triable (desc) — meilleur score = "plus original".

    Critères:
    1. Pas de suffixe de copie → +100
    2. Nom court → tiebreaker (négatif de la longueur)
    3. Dossier au mois le plus ancien → tiebreaker
    """
    stem = path.stem
    has_copy_suffix = bool(_COPY_INDICATORS.search(stem))
    base_score = 0 if has_copy_suffix else 100

    # Dossier parent au format YYYY-MM? Plus ancien = mieux.
    parent_name = path.parent.name
    m = _MONTH_FOLDER_RE.match(parent_name)
    folder_score = -(int(m.group(1)) * 100 + int(m.group(2))) if m else 0

    return (base_score, folder_score, -len(path.name))


def scan_duplicates(
    root: Path,
    *,
    verify: bool = False,
    name_only: bool = False,
    include_ext: set[str] | None = None,
    exclude_ext: set[str] | None = None,
    min_size: int = 0,
    max_size: int = 0,
    workers: int = 1,
    verbose: bool = False,
) -> list[DuplicateGroup]:
    """Scan `root` et retourne les groupes de doublons (≥ 2 fichiers par groupe)."""
    root = root.resolve()
    use_spinner = not verbose

    # Phase 1: collecte
    with Spinner("Scan du dossier", enabled=use_spinner) as sp:
        all_files: list[Path] = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            ext = path.suffix.lower()
            if include_ext and ext not in include_ext:
                continue
            if exclude_ext and ext in exclude_ext:
                continue
            try:
                sz = path.stat().st_size
            except OSError:
                continue
            if min_size and sz < min_size:
                continue
            if max_size and sz > max_size:
                continue
            all_files.append(path)
        sp.update(f"{format_count(len(all_files))} fichiers")

    if not all_files:
        return []

    # Phase 2: groupement par nom (+ taille sauf si --name-only)
    buckets: dict[tuple, list[Path]] = defaultdict(list)
    for path in all_files:
        try:
            if name_only:
                key: tuple = (path.name.lower(),)
            else:
                key = (path.name.lower(), path.stat().st_size)
        except OSError:
            continue
        buckets[key].append(path)

    # Garder uniquement les groupes ≥ 2
    candidates = {k: v for k, v in buckets.items() if len(v) >= 2}

    if not candidates:
        return []

    # Phase 3 (optionnelle): vérification par hash
    if verify:
        hasher = ChunkedHasher()

        def _hash_group(paths: list[Path]) -> list[list[Path]]:
            by_hash: dict[str, list[Path]] = defaultdict(list)
            for p in paths:
                h = hasher.hash(p)
                by_hash[h].append(p)
            return [grp for grp in by_hash.values() if len(grp) >= 2]

        verified: dict[tuple[str, int], list[list[Path]]] = {}
        total_to_verify = sum(len(v) for v in candidates.values())
        with Spinner("Vérification par hash", enabled=use_spinner) as sp:
            for key, paths in candidates.items():
                sub_groups = _hash_group(paths)
                if sub_groups:
                    verified[key] = sub_groups
            sp.update(f"{format_count(total_to_verify)} fichiers hashés")

        # Flatten: chaque sub_group devient un DuplicateGroup
        groups: list[DuplicateGroup] = []
        for key, sub_groups in verified.items():
            gname = key[0]
            gsize = key[1] if len(key) > 1 else 0
            for grp in sub_groups:
                sorted_grp = sorted(grp, key=score_originality, reverse=True)
                groups.append(DuplicateGroup(
                    name=gname,
                    size=gsize,
                    original=sorted_grp[0],
                    duplicates=sorted_grp[1:],
                ))
    else:
        groups = []
        for key, paths in candidates.items():
            gname = key[0]
            gsize = key[1] if len(key) > 1 else 0
            sorted_paths = sorted(paths, key=score_originality, reverse=True)
            groups.append(DuplicateGroup(
                name=gname,
                size=gsize,
                original=sorted_paths[0],
                duplicates=sorted_paths[1:],
            ))

    groups.sort(key=lambda g: -g.reclaimable)
    return groups


def format_report(groups: list[DuplicateGroup], root: Path) -> str:
    """Rapport texte lisible."""
    lines: list[str] = []
    total_dup_files = sum(len(g.duplicates) for g in groups)
    total_reclaimable = sum(g.reclaimable for g in groups)

    lines.append(f"✓ {format_count(len(groups))} groupe(s) de doublons "
                 f"({format_bytes(total_reclaimable)} récupérables)\n")

    for i, group in enumerate(groups, 1):
        copies = len(group.duplicates) + 1
        lines.append(f"[{i}] {group.name} ({format_bytes(group.size)}) "
                     f"— {copies} copies")
        try:
            rel = group.original.relative_to(root)
        except ValueError:
            rel = group.original
        lines.append(f"  ★ {rel}")
        for dup in group.duplicates:
            try:
                rel_d = dup.relative_to(root)
            except ValueError:
                rel_d = dup
            lines.append(f"    {rel_d}")
        lines.append("")

    lines.append("=" * 40)
    lines.append("RÉSUMÉ")
    lines.append("=" * 40)
    lines.append(f"  Groupes:            {format_count(len(groups))}")
    lines.append(f"  Fichiers doublons:  {format_count(total_dup_files)}")
    lines.append(f"  Espace récupérable: {format_bytes(total_reclaimable)}")

    if groups:
        most = max(groups, key=lambda g: len(g.duplicates))
        lines.append(f"  Plus dupliqué:      {most.name} "
                     f"({len(most.duplicates) + 1} copies)")

    return "\n".join(lines)


def format_json(groups: list[DuplicateGroup], root: Path) -> str:
    total_dup_files = sum(len(g.duplicates) for g in groups)
    total_reclaimable = sum(g.reclaimable for g in groups)
    data = {
        "scanned_root": str(root),
        "groups": [g.to_dict(root) for g in groups],
        "summary": {
            "groups": len(groups),
            "duplicate_files": total_dup_files,
            "reclaimable_bytes": total_reclaimable,
        },
    }
    return _json.dumps(data, indent=2, ensure_ascii=False)


def execute_delete(groups: list[DuplicateGroup], *, dry_run: bool = False) -> int:
    """Supprime les doublons (garde l'original). Retourne le nombre supprimé."""
    deleted = 0
    for group in groups:
        for dup in group.duplicates:
            if dry_run:
                print(f"  [dry-run] rm {dup}")
            else:
                try:
                    dup.unlink()
                    deleted += 1
                except OSError as e:
                    print(f"  ❌ {dup}: {e}")
    return deleted


def execute_move(
    groups: list[DuplicateGroup], dest: Path, *, dry_run: bool = False
) -> int:
    """Déplace les doublons vers `dest`. Retourne le nombre déplacé."""
    moved = 0
    if not dry_run:
        dest.mkdir(parents=True, exist_ok=True)
    for group in groups:
        for dup in group.duplicates:
            target = dest / dup.name
            if dry_run:
                print(f"  [dry-run] mv {dup} → {target}")
            else:
                try:
                    shutil.move(str(dup), str(target))
                    moved += 1
                except OSError as e:
                    print(f"  ❌ {dup}: {e}")
    return moved
