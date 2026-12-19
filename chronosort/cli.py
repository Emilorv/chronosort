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
        description="Sort files by date into a YYYY-MM folder tree.",
    )
    parser.add_argument("--version", action="version", version=f"chronosort {__version__}")
    parser.add_argument("--config", type=Path, default=None,
                        help=f"Config file (default: {default_config_path()})")
    parser.add_argument("--debug", action="store_true",
                        help="Show third-party library logs (hachoir, pypdf, Pillow)")

    sub = parser.add_subparsers(dest="command")

    sort_p = sub.add_parser("sort", help="Sort files from a source into a destination")
    sort_p.add_argument("source", type=Path)
    sort_p.add_argument("destination", type=Path)
    sort_p.add_argument("--move", action="store_true", default=None,
                        help="Move instead of copy")
    sort_p.add_argument("--dry-run", action="store_true", default=None,
                        help="Change nothing, only show what would happen")
    sort_p.add_argument("--no-duplicates", dest="no_duplicates", action="store_true", default=None,
                        help="Skip duplicates (name + size + hash)")
    sort_p.add_argument("--delete-duplicates", dest="delete_duplicates",
                        action="store_true", default=None,
                        help="Delete duplicates from the source")
    sort_p.add_argument("--clean-empty", dest="clean_empty", action="store_true", default=None,
                        help="Remove empty folders after sorting")
    sort_p.add_argument("--verbose", action="store_true", default=None,
                        help="Show details for every file")
    sort_p.add_argument("--no-filename-dates", dest="use_filename_dates",
                        action="store_false", default=None,
                        help="Disable date extraction from filenames")
    sort_p.add_argument("--no-quarantine", dest="quarantine_enabled",
                        action="store_false", default=None,
                        help="Disable the suspicious-mtime quarantine")
    sort_p.add_argument("--quarantine-days", dest="quarantine_days", type=int, default=None,
                        help="Threshold in days for a suspicious mtime (default: 30)")
    sort_p.add_argument("--workers", type=int, default=None,
                        help="Number of threads for date extraction (default: 1)")
    sort_p.add_argument("--journal-dir", dest="journal_dir", type=Path, default=None,
                        help="Folder to write the transaction journal to")

    for kind, what in (("images", "images"), ("videos", "videos"),
                       ("documents", "everything that is not an image or video")):
        sort_p.add_argument(f"--{kind}-folder", dest=f"{kind}_folder", metavar="NAME",
                            nargs="?", const=kind, default=None,
                            help=f"Put {what} in their own folder: '{kind}', or NAME if "
                                 f"given (e.g. --images-folder Bilder). Off by default.")

    mode_group = sort_p.add_mutually_exclusive_group()
    mode_group.add_argument("--prefer-filename", dest="prefer_filename",
                            action="store_true", default=None,
                            help="Try the filename before EXIF/metadata. "
                                 "Fast for phone dumps (Samsung/WhatsApp).")
    mode_group.add_argument("--takeout", dest="takeout",
                            action="store_true", default=None,
                            help="Google Takeout mode: the JSON sidecar takes "
                                 "top priority (before EXIF, filename, etc.).")

    resume_p = sub.add_parser("resume", help="Resume an interrupted run from a journal")
    resume_p.add_argument("journal", type=Path)

    undo_p = sub.add_parser("undo", help="Undo the operations of a run")
    undo_p.add_argument("journal", type=Path)

    inspect_p = sub.add_parser("inspect", help="Show the detected date for one or more files")
    inspect_p.add_argument("paths", type=Path, nargs="+")

    dup_p = sub.add_parser("duplicates",
                           help="Find duplicates in a folder")
    dup_p.add_argument("folder", type=Path)
    dup_p.add_argument("--verify", action="store_true",
                       help="Confirm with SHA-256 hash (slower, no false positives)")
    dup_p.add_argument("--name-only", dest="name_only", action="store_true",
                       help="Compare by name only, ignore size "
                            "(useful when a file was compressed/re-encoded)")
    dup_p.add_argument("--no-videos", dest="no_videos", action="store_true",
                       help="Exclude videos from the scan")
    ext_group = dup_p.add_mutually_exclusive_group()
    ext_group.add_argument("--ext", type=str, default=None,
                           help="Only include these extensions (e.g. jpg,png)")
    ext_group.add_argument("--exclude-ext", dest="exclude_ext", type=str, default=None,
                           help="Exclude these extensions (e.g. mp4,mov)")
    dup_p.add_argument("--min-size", dest="min_size", type=str, default="0",
                       help="Minimum size (e.g. 1K, 5M)")
    dup_p.add_argument("--max-size", dest="max_size", type=str, default="0",
                       help="Maximum size (e.g. 500M, 2G)")
    dup_p.add_argument("--workers", type=int, default=1,
                       help="Threads for hashing (used with --verify)")
    dup_p.add_argument("--verbose", action="store_true")
    dup_p.add_argument("--json", dest="output_json", action="store_true",
                       help="Output the report as JSON")
    dup_p.add_argument("--dry-run", action="store_true",
                       help="With --delete or --move-to: show without acting")
    action_group = dup_p.add_mutually_exclusive_group()
    action_group.add_argument("--delete", action="store_true",
                              help="Delete duplicates (keep the original)")
    action_group.add_argument("--move-to", dest="move_to", type=Path, default=None,
                              help="Move duplicates to this folder")

    return parser


_DEFAULTS = {
    "move": False, "dry_run": False, "no_duplicates": False, "delete_duplicates": False,
    "clean_empty": False, "verbose": False, "use_filename_dates": True,
    "quarantine_enabled": True, "quarantine_days": 30, "workers": 1, "journal_dir": None,
    "prefer_filename": False, "takeout": False,
    "images_folder": None, "videos_folder": None, "documents_folder": None,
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
        images_folder=pick("images_folder"),
        videos_folder=pick("videos_folder"),
        documents_folder=pick("documents_folder"),
    )


def _confirm_move(source: Path, destination: Path) -> bool:
    print(f"⚠️  You are about to MOVE files from:\n   {source}\n   to:\n   {destination}")
    response = input("\nContinue? (yes/no): ").strip().lower()
    return response in ("yes", "y")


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
        try:
            config = _resolve(args, user_defaults)
        except ValueError as e:
            print(f"❌ Invalid configuration: {e}")
            return 1
        if not config.source.exists():
            print(f"❌ Source folder does not exist: {config.source}")
            return 1
        if config.move and not config.dry_run and not _confirm_move(config.source, config.destination):
            print("Cancelled.")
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
        from chronosort.core.categories import VIDEO_EXTENSIONS
        from chronosort.scanner import (
            execute_delete,
            execute_move,
            format_json,
            format_report,
            parse_size,
            scan_duplicates,
        )

        folder = Path(args.folder).resolve()
        if not folder.exists():
            print(f"❌ Folder does not exist: {folder}")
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
            print("✓ No duplicates found.")
            return 0

        if args.output_json:
            print(format_json(groups, folder))
        else:
            print(format_report(groups, folder))

        if args.delete:
            total_dups = sum(len(g.duplicates) for g in groups)
            if total_dups > 100 and not args.dry_run:
                resp = input(f"\n⚠️  {total_dups} files to delete. Continue? (yes/no): ")
                if resp.strip().lower() not in ("yes", "y"):
                    print("Cancelled.")
                    return 0
            deleted = execute_delete(groups, dry_run=args.dry_run)
            if not args.dry_run:
                print(f"\n✓ {deleted} duplicate(s) deleted.")
        elif args.move_to:
            moved = execute_move(groups, args.move_to, dry_run=args.dry_run)
            if not args.dry_run:
                print(f"\n✓ {moved} duplicate(s) moved to {args.move_to}.")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
