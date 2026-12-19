from unittest.mock import patch

from chronosort.cli import _build_parser, _resolve, main


def test_parser_has_all_subcommands():
    parser = _build_parser()
    # Trigger subparsers
    helps = parser.format_help()
    for name in ("sort", "resume", "undo", "inspect"):
        assert name in helps


def test_resolve_cli_overrides_user_defaults(tmp_path):
    parser = _build_parser()
    args = parser.parse_args([
        "sort", str(tmp_path), str(tmp_path),
        "--workers", "16",
    ])
    user_defaults = {"workers": 4, "verbose": True}
    cfg = _resolve(args, user_defaults)
    assert cfg.workers == 16  # CLI wins
    assert cfg.verbose is True  # user default kept when CLI absent


def test_resolve_user_defaults_kept_when_no_cli(tmp_path):
    parser = _build_parser()
    args = parser.parse_args(["sort", str(tmp_path), str(tmp_path)])
    cfg = _resolve(args, {"workers": 8})
    assert cfg.workers == 8


def test_resolve_hard_defaults_when_nothing(tmp_path):
    parser = _build_parser()
    args = parser.parse_args(["sort", str(tmp_path), str(tmp_path)])
    cfg = _resolve(args, {})
    assert cfg.workers == 1
    assert cfg.quarantine_days == 30


def test_resolve_store_false_flags(tmp_path):
    """--no-filename-dates and --no-quarantine flip booleans off."""
    parser = _build_parser()
    args = parser.parse_args([
        "sort", str(tmp_path), str(tmp_path),
        "--no-filename-dates", "--no-quarantine",
    ])
    cfg = _resolve(args, {})
    assert cfg.use_filename_dates is False
    assert cfg.quarantine_enabled is False


def test_main_without_command_prints_help(capsys):
    code = main([])
    assert code == 1
    assert "usage" in capsys.readouterr().out


def test_main_sort_errors_on_missing_source(tmp_path, capsys):
    missing = tmp_path / "does-not-exist"
    code = main(["sort", str(missing), str(tmp_path)])
    assert code == 1
    assert "does not exist" in capsys.readouterr().out


def test_main_resume_with_missing_journal_returns_1(tmp_path, capsys):
    code = main(["resume", str(tmp_path / "nope.jsonl")])
    assert code == 1


def test_main_inspect_routes_to_inspect(tmp_path, capsys):
    path = tmp_path / "20170101_120000.jpg"
    path.write_bytes(b"x")
    code = main(["inspect", str(path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "filename" in out


def test_main_sort_move_declined_returns_0(tmp_path, capsys):
    src = tmp_path / "src"
    src.mkdir()
    (src / "x.jpg").write_bytes(b"x")
    dst = tmp_path / "dst"
    with patch("builtins.input", return_value="non"):
        code = main(["sort", str(src), str(dst), "--move"])
    assert code == 0
    assert "Cancelled" in capsys.readouterr().out


def test_debug_flag_enables_logs(tmp_path):
    """Smoke test: --debug doesn't error and activates third-party logger."""
    import logging
    src = tmp_path / "src"
    src.mkdir()
    main(["--debug", "sort", str(src), str(tmp_path / "dst"), "--dry-run"])
    # After run, hachoir logger should be at DEBUG
    assert logging.getLogger("hachoir").level == logging.DEBUG
