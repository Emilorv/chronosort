from chronosort.user_config import default_config_path, load


def test_default_config_path_is_in_home():
    assert default_config_path().name == ".chronosortrc.toml"


def test_load_returns_empty_when_file_missing(tmp_path):
    assert load(tmp_path / "nope.toml") == {}


def test_load_filters_unknown_keys(tmp_path):
    path = tmp_path / "cfg.toml"
    path.write_text(
        "[defaults]\n"
        "workers = 4\n"
        "bogus_key = 'ignored'\n"
        "verbose = true\n",
        encoding="utf-8",
    )
    result = load(path)
    assert result == {"workers": 4, "verbose": True}


def test_load_ignores_malformed_toml(tmp_path):
    path = tmp_path / "broken.toml"
    path.write_text("this is = not ( valid toml", encoding="utf-8")
    assert load(path) == {}


def test_load_without_defaults_section_returns_empty(tmp_path):
    path = tmp_path / "cfg.toml"
    path.write_text("[other]\nkey = 'value'\n", encoding="utf-8")
    assert load(path) == {}


def test_load_all_allowed_keys(tmp_path):
    path = tmp_path / "cfg.toml"
    path.write_text(
        "[defaults]\n"
        "move = true\n"
        "dry_run = false\n"
        "no_duplicates = true\n"
        "delete_duplicates = false\n"
        "clean_empty = true\n"
        "verbose = true\n"
        "use_filename_dates = false\n"
        "quarantine_enabled = false\n"
        "quarantine_days = 60\n"
        "workers = 8\n"
        "journal_dir = '/tmp/j'\n",
        encoding="utf-8",
    )
    result = load(path)
    assert len(result) == 11
    assert result["workers"] == 8
    assert result["quarantine_enabled"] is False
