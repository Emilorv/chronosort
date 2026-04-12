from collections import OrderedDict

from chronosort.config import ResumeConfig, UndoConfig
from chronosort.journal.store import Journal, JournalStatus
from chronosort.operations.base import OperationStatus
from chronosort.storage import LocalFileStore


def _index_latest_status(journal_path):
    """Parcourt le journal et renvoie, pour chaque op (clé = sa repr JSON sérialisée),
    son dernier status connu. Préserve l'ordre d'apparition."""
    latest = OrderedDict()
    for entry in Journal.read(journal_path):
        key = str(sorted(entry.op.to_json().items()))
        latest[key] = entry
    return latest


def resume(config: ResumeConfig) -> int:
    """Rejoue les opérations restées en 'planned' (jamais 'done' ni 'failed')."""
    if not config.journal_path.exists():
        print(f"❌ Journal introuvable: {config.journal_path}")
        return 1

    latest = _index_latest_status(config.journal_path)
    store = LocalFileStore()
    journal = Journal.open_existing(config.journal_path)

    pending = [e for e in latest.values() if e.status == JournalStatus.PLANNED]
    print(f"📝 {len(pending)} opération(s) à reprendre depuis {config.journal_path}")

    done_count = 0
    failed_count = 0
    for entry in pending:
        result = entry.op.execute(store)
        if result.status == OperationStatus.FAILED:
            journal.record_failed(entry.op, result.message)
            failed_count += 1
            print(f"  ❌ {entry.op.describe()}: {result.message}")
        else:
            journal.record_done(entry.op)
            done_count += 1

    journal.close()
    print(f"\n✅ {done_count} reprises réussies, ❌ {failed_count} échecs.")
    return 0 if failed_count == 0 else 2


def undo(config: UndoConfig) -> int:
    """Annule en ordre inverse toutes les opérations dont le dernier status est 'done'."""
    if not config.journal_path.exists():
        print(f"❌ Journal introuvable: {config.journal_path}")
        return 1

    latest = _index_latest_status(config.journal_path)
    to_undo = [e for e in latest.values() if e.status == JournalStatus.DONE]
    if not to_undo:
        print("ℹ️  Aucune opération à annuler.")
        return 0

    store = LocalFileStore()
    journal = Journal.open_existing(config.journal_path)

    print(f"⏪ Annulation de {len(to_undo)} opération(s) (ordre inverse)...")
    ok_count = 0
    skipped_count = 0
    failed_count = 0
    for entry in reversed(to_undo):
        result = entry.op.undo(store)
        if result.status == OperationStatus.OK:
            ok_count += 1
        elif result.status == OperationStatus.SKIPPED:
            skipped_count += 1
            print(f"  ⚠️  {entry.op.describe()}: {result.message}")
        else:
            failed_count += 1
            print(f"  ❌ {entry.op.describe()}: {result.message}")

    journal.close()
    print(f"\n✅ {ok_count} annulées, ⚠️  {skipped_count} ignorées, ❌ {failed_count} échecs.")
    return 0 if failed_count == 0 else 2
