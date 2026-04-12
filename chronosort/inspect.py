from pathlib import Path

from chronosort.core.clock import SystemClock
from chronosort.core.models import MediaFile
from chronosort.extractors.base import build_pipeline


def inspect(paths: list[Path]) -> int:
    """Affiche pour chaque chemin la date détectée et sa source, en testant tous
    les extracteurs actifs (et pas juste le premier qui match), afin d'aider
    au debug."""
    clock = SystemClock()
    pipeline = build_pipeline()

    missing = [p for p in paths if not p.exists()]
    for p in missing:
        print(f"❌ Introuvable: {p}")
    targets = [p for p in paths if p.exists() and p.is_file()]
    if not targets:
        return 1

    for path in targets:
        mf = MediaFile(path=path)
        print(f"\n📄 {path}")
        print(f"   Extension: {mf.suffix or '(aucune)'}")
        winner = None
        for extractor in pipeline:
            if not extractor.supports(mf):
                status = "skip (ext non supportée)"
                print(f"   {extractor.priority:3d} {extractor.name:12s} → {status}")
                continue
            try:
                result = extractor.extract(mf, clock)
            except Exception as e:  # pragma: no cover - safety net
                print(f"   {extractor.priority:3d} {extractor.name:12s} → error: {e}")
                continue
            if result is None:
                print(f"   {extractor.priority:3d} {extractor.name:12s} → (pas de date)")
            elif result.dt is None:
                print(f"   {extractor.priority:3d} {extractor.name:12s} → quarantaine")
                if winner is None:
                    winner = (extractor, result)
            else:
                print(f"   {extractor.priority:3d} {extractor.name:12s} → {result.dt.isoformat()}  "
                      f"[confidence={result.confidence.name}]")
                if winner is None:
                    winner = (extractor, result)

        if winner:
            ex, res = winner
            if res.dt is None:
                print(f"   ✅ Retenu: {ex.name} → _unknown/")
            else:
                folder = f"{res.dt.year}-{res.dt.month:02d}"
                print(f"   ✅ Retenu: {ex.name} → {folder}/")
        else:
            print("   ⚠️  Aucun extracteur n'a renvoyé de date.")
    return 0
