import argparse
import logging
import sys
from pathlib import Path

from chronosort import __version__
from chronosort.config import ResumeConfig, SortConfig, UndoConfig
from chronosort.user_config import default_config_path
from chronosort.user_config import load as load_user_config

_NOISY_LOGGERS = ("hachoir", "pypdf", "PIL")


def _silence_hachoir_internal_log() -> None:
    """Hachoir n'utilise pas logging de Python: il écrit sur stdout via son propre
    module hachoir.core.log (messages type `[warn] [/atom[4]] Autofix ...`).
    On désactive les 2 canaux: config.quiet + remplace on_new_message par un no-op."""
    try:
        import hachoir.core.config as hachoir_config
        hachoir_config.quiet = True
    except ImportError:
        return
    try:
        from hachoir.core.log import log as hachoir_log
        hachoir_log.use_print = False
        hachoir_log.on_new_message = lambda *_args, **_kwargs: None
    except ImportError:
        pass


def _silence_third_party_logs() -> None:
    """Coupe les logs des deps: hachoir (son canal propre), pypdf, Pillow (via
    le module logging standard)."""
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.ERROR)
    _silence_hachoir_internal_log()


def _enable_debug_logs() -> None:
    logging.basicConfig(
        level=logging.DEBUG,
        format="[%(levelname)s %(name)s] %(message)s",
    )
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.DEBUG)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chronosort",
        description="Trie les fichiers par date dans une arborescence YYYY-MM.",
    )
    parser.add_argument("--version", action="version", version=f"chronosort {__version__}")
    parser.add_argument("--config", type=Path, default=None,
                        help=f"Fichier de config (défaut: {default_config_path()})")
    parser.add_argument("--debug", action="store_true",
                        help="Affiche les logs des bibliothèques (hachoir, pypdf, Pillow)")

    sub = parser.add_subparsers(dest="command")

    sort_p = sub.add_parser("sort", help="Trie les fichiers d'une source vers une destination")
    sort_p.add_argument("source", type=Path)
    sort_p.add_argument("destination", type=Path)
    sort_p.add_argument("--move", action="store_true", default=None,
                        help="Déplacer plutôt que copier")
    sort_p.add_argument("--dry-run", action="store_true", default=None,
                        help="Ne rien toucher, juste afficher")
    sort_p.add_argument("--no-duplicates", dest="no_duplicates", action="store_true", default=None,
                        help="Ignorer les doublons (nom + taille + hash)")
    sort_p.add_argument("--delete-duplicates", dest="delete_duplicates",
                        action="store_true", default=None,
                        help="Supprimer les doublons de la source")
    sort_p.add_argument("--clean-empty", dest="clean_empty", action="store_true", default=None,
                        help="Supprimer les dossiers vides après le tri")
    sort_p.add_argument("--verbose", action="store_true", default=None,
                        help="Afficher le détail de chaque fichier")
    sort_p.add_argument("--no-filename-dates", dest="use_filename_dates",
                        action="store_false", default=None,
                        help="Désactive l'extraction de date depuis le nom de fichier")
    sort_p.add_argument("--no-quarantine", dest="quarantine_enabled",
                        action="store_false", default=None,
                        help="Désactive la quarantaine mtime suspect")
    sort_p.add_argument("--quarantine-days", dest="quarantine_days", type=int, default=None,
                        help="Seuil en jours pour mtime suspect (défaut: 30)")
    sort_p.add_argument("--workers", type=int, default=None,
                        help="Nombre de threads pour l'extraction (défaut: 1)")
    sort_p.add_argument("--journal-dir", dest="journal_dir", type=Path, default=None,
                        help="Dossier où écrire le journal transactionnel")

    mode_group = sort_p.add_mutually_exclusive_group()
    mode_group.add_argument("--prefer-filename", dest="prefer_filename",
                            action="store_true", default=None,
                            help="Teste le nom de fichier avant EXIF/metadata. "
                                 "Rapide pour les dumps phone (Samsung/WhatsApp).")
    mode_group.add_argument("--takeout", dest="takeout",
                            action="store_true", default=None,
                            help="Mode Google Takeout: le sidecar JSON passe en "
                                 "priorité absolue (avant EXIF, filename, etc.).")

    resume_p = sub.add_parser("resume", help="Reprend un run interrompu depuis un journal")
    resume_p.add_argument("journal", type=Path)

    undo_p = sub.add_parser("undo", help="Annule les opérations d'un run")
    undo_p.add_argument("journal", type=Path)

    inspect_p = sub.add_parser("inspect", help="Affiche la date détectée pour un/des fichiers")
    inspect_p.add_argument("paths", type=Path, nargs="+")

    dup_p = sub.add_parser("duplicates",
                           help="Trouve les doublons dans un dossier")
    dup_p.add_argument("folder", type=Path)
    dup_p.add_argument("--verify", action="store_true",
                       help="Confirmer par hash SHA-256 (plus lent, zéro faux positif)")
    dup_p.add_argument("--name-only", dest="name_only", action="store_true",
                       help="Comparer par nom seul, ignorer la taille "
                            "(utile quand un fichier a été compressé/ré-encodé)")
    dup_p.add_argument("--no-videos", dest="no_videos", action="store_true",
                       help="Exclure les vidéos du scan")
    ext_group = dup_p.add_mutually_exclusive_group()
    ext_group.add_argument("--ext", type=str, default=None,
                           help="N'inclure que ces extensions (ex: jpg,png)")
    ext_group.add_argument("--exclude-ext", dest="exclude_ext", type=str, default=None,
                           help="Exclure ces extensions (ex: mp4,mov)")
    dup_p.add_argument("--min-size", dest="min_size", type=str, default="0",
                       help="Taille minimale (ex: 1K, 5M)")
    dup_p.add_argument("--max-size", dest="max_size", type=str, default="0",
                       help="Taille maximale (ex: 500M, 2G)")
    dup_p.add_argument("--workers", type=int, default=1,
                       help="Threads pour le hash (utilisé avec --verify)")
    dup_p.add_argument("--verbose", action="store_true")
    dup_p.add_argument("--json", dest="output_json", action="store_true",
                       help="Exporter le rapport en JSON")
    dup_p.add_argument("--dry-run", action="store_true",
                       help="Avec --delete ou --move-to: montrer sans agir")
    action_group = dup_p.add_mutually_exclusive_group()
    action_group.add_argument("--delete", action="store_true",
                              help="Supprimer les doublons (garder l'original)")
    action_group.add_argument("--move-to", dest="move_to", type=Path, default=None,
                              help="Déplacer les doublons vers ce dossier")

    return parser


_DEFAULTS = {
    "move": False, "dry_run": False, "no_duplicates": False, "delete_duplicates": False,
    "clean_empty": False, "verbose": False, "use_filename_dates": True,
    "quarantine_enabled": True, "quarantine_days": 30, "workers": 1, "journal_dir": None,
    "prefer_filename": False, "takeout": False,
}


def _resolve(args_namespace, user_defaults: dict) -> SortConfig:
    """Fusionne: defaults < fichier user < flags CLI."""
    def pick(attr: str):
        cli_val = getattr(args_namespace, attr, None)
        if cli_val is not None:
            return cli_val
        if attr in user_defaults:
            return user_defaults[attr]
        return _DEFAULTS[attr]

    return SortConfig(
        source=args_namespace.source,
        destination=args_namespace.destination,
        move=pick("move"),
        dry_run=pick("dry_run"),
        no_duplicates=pick("no_duplicates"),
        delete_duplicates=pick("delete_duplicates"),
        clean_empty=pick("clean_empty"),
        verbose=pick("verbose"),
        use_filename_dates=pick("use_filename_dates"),
        quarantine_enabled=pick("quarantine_enabled"),
        quarantine_days=pick("quarantine_days"),
        workers=pick("workers"),
        journal_dir=pick("journal_dir"),
        prefer_filename=pick("prefer_filename"),
        takeout=pick("takeout"),
    )


def _confirm_move(source: Path, destination: Path) -> bool:
    print(f"⚠️  Tu vas DÉPLACER les fichiers de:\n   {source}\n   vers:\n   {destination}")
    response = input("\nContinuer? (oui/non): ").strip().lower()
    return response in ("oui", "o", "yes", "y")


def main(argv: list[str] | None = None) -> int:
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.stderr and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = _build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "debug", False):
        _enable_debug_logs()
    else:
        _silence_third_party_logs()

    if args.command is None:
        parser.print_help()
        return 1

    user_defaults = load_user_config(args.config) if args.command == "sort" else {}

    if args.command == "sort":
        config = _resolve(args, user_defaults)
        if not config.source.exists():
            print(f"❌ Le dossier source n'existe pas: {config.source}")
            return 1
        if config.move and not config.dry_run and not _confirm_move(config.source, config.destination):
            print("Annulé.")
            return 0
        from chronosort.orchestrator import Sorter
        return Sorter.from_config(config).run()

    if args.command == "resume":
        from chronosort.journal.replay import resume
        return resume(ResumeConfig(journal_path=args.journal))

    if args.command == "undo":
        from chronosort.journal.replay import undo
        return undo(UndoConfig(journal_path=args.journal))

    if args.command == "inspect":
        from chronosort.inspect import inspect
        return inspect([Path(p) for p in args.paths])

    if args.command == "duplicates":
        from chronosort.scanner import (
            VIDEO_EXTENSIONS,
            execute_delete,
            execute_move,
            format_json,
            format_report,
            parse_size,
            scan_duplicates,
        )

        folder = Path(args.folder).resolve()
        if not folder.exists():
            print(f"❌ Le dossier n'existe pas: {folder}")
            return 1

        include_ext: set[str] | None = None
        exclude_ext: set[str] | None = None
        if args.ext:
            include_ext = {f".{e.strip().lower().lstrip('.')}" for e in args.ext.split(",")}
        if args.exclude_ext:
            exclude_ext = {f".{e.strip().lower().lstrip('.')}" for e in args.exclude_ext.split(",")}
        if args.no_videos:
            exclude_ext = (exclude_ext or set()) | VIDEO_EXTENSIONS

        groups = scan_duplicates(
            folder,
            verify=args.verify,
            name_only=args.name_only,
            include_ext=include_ext,
            exclude_ext=exclude_ext,
            min_size=parse_size(args.min_size),
            max_size=parse_size(args.max_size),
            workers=args.workers,
            verbose=args.verbose or args.output_json,
        )

        if not groups:
            print("✓ Aucun doublon trouvé.")
            return 0

        if args.output_json:
            print(format_json(groups, folder))
        else:
            print(format_report(groups, folder))

        if args.delete:
            total_dups = sum(len(g.duplicates) for g in groups)
            if total_dups > 100 and not args.dry_run:
                resp = input(f"\n⚠️  {total_dups} fichiers à supprimer. Continuer? (oui/non): ")
                if resp.strip().lower() not in ("oui", "o", "yes", "y"):
                    print("Annulé.")
                    return 0
            deleted = execute_delete(groups, dry_run=args.dry_run)
            if not args.dry_run:
                print(f"\n✓ {deleted} doublon(s) supprimé(s).")
        elif args.move_to:
            moved = execute_move(groups, args.move_to, dry_run=args.dry_run)
            if not args.dry_run:
                print(f"\n✓ {moved} doublon(s) déplacé(s) vers {args.move_to}.")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
