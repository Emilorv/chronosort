"""Tests pour chronosort.scanner (détection de doublons)."""
from pathlib import Path

from chronosort.scanner import (
    DuplicateGroup,
    execute_delete,
    execute_move,
    format_json,
    format_report,
    parse_size,
    scan_duplicates,
    score_originality,
)


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


# ---------- parse_size ----------

def test_parse_size_plain():
    assert parse_size("1024") == 1024

def test_parse_size_kilobytes():
    assert parse_size("10K") == 10 * 1024

def test_parse_size_megabytes():
    assert parse_size("5M") == 5 * 1024**2

def test_parse_size_gigabytes():
    assert parse_size("2G") == 2 * 1024**3


# ---------- score_originality ----------

def test_score_prefers_no_copy_suffix():
    orig = score_originality(Path("2020-01/IMG_1234.jpg"))
    copy = score_originality(Path("2020-01/IMG_1234_1.jpg"))
    assert orig > copy


def test_score_prefers_shorter_name():
    short = score_originality(Path("2020-01/a.jpg"))
    long_ = score_originality(Path("2020-01/a_long_name.jpg"))
    assert short >= long_


def test_score_prefers_older_folder():
    old = score_originality(Path("2017-01/img.jpg"))
    new = score_originality(Path("2026-03/img.jpg"))
    assert old > new


def test_score_copy_indicators():
    for name in ["IMG(1).jpg", "IMG_copy.jpg", "IMG-edited.jpg", "IMG_2.jpg"]:
        s = score_originality(Path(name))
        orig = score_originality(Path("IMG.jpg"))
        assert orig > s, f"{name} should score lower than IMG.jpg"


# ---------- scan_duplicates ----------

def test_finds_duplicates_by_name_and_size(tmp_path):
    a = tmp_path / "dir1"
    b = tmp_path / "dir2"
    _touch(a / "photo.jpg", b"content-a")  # 9 bytes
    _touch(b / "photo.jpg", b"content-a")  # same name, same size
    _touch(a / "unique.jpg", b"unique")

    groups = scan_duplicates(tmp_path)
    assert len(groups) == 1
    assert groups[0].name == "photo.jpg"


def test_different_sizes_are_not_duplicates(tmp_path):
    _touch(tmp_path / "a" / "f.jpg", b"short")
    _touch(tmp_path / "b" / "f.jpg", b"much longer content")
    groups = scan_duplicates(tmp_path)
    assert len(groups) == 0


def test_verify_mode_splits_by_hash(tmp_path):
    _touch(tmp_path / "a" / "f.jpg", b"AAAA")
    _touch(tmp_path / "b" / "f.jpg", b"BBBB")  # same name+size, different content
    # Default: grouped (false positive accepted)
    assert len(scan_duplicates(tmp_path)) == 1
    # Verify: NOT grouped
    assert len(scan_duplicates(tmp_path, verify=True)) == 0


def test_include_ext_filter(tmp_path):
    _touch(tmp_path / "a" / "f.jpg", b"x")
    _touch(tmp_path / "b" / "f.jpg", b"x")
    _touch(tmp_path / "a" / "v.mp4", b"y")
    _touch(tmp_path / "b" / "v.mp4", b"y")
    groups = scan_duplicates(tmp_path, include_ext={".jpg"})
    assert len(groups) == 1
    assert groups[0].name == "f.jpg"


def test_exclude_ext_filter(tmp_path):
    _touch(tmp_path / "a" / "f.jpg", b"x")
    _touch(tmp_path / "b" / "f.jpg", b"x")
    _touch(tmp_path / "a" / "v.mp4", b"y")
    _touch(tmp_path / "b" / "v.mp4", b"y")
    groups = scan_duplicates(tmp_path, exclude_ext={".mp4"})
    assert len(groups) == 1
    assert groups[0].name == "f.jpg"


def test_min_size_filter(tmp_path):
    _touch(tmp_path / "a" / "tiny.jpg", b"x")  # 1 byte
    _touch(tmp_path / "b" / "tiny.jpg", b"x")
    groups = scan_duplicates(tmp_path, min_size=100)
    assert len(groups) == 0


def test_max_size_filter(tmp_path):
    _touch(tmp_path / "a" / "big.jpg", b"x" * 10000)
    _touch(tmp_path / "b" / "big.jpg", b"x" * 10000)
    groups = scan_duplicates(tmp_path, max_size=5000)
    assert len(groups) == 0


def test_original_detection_avoids_copy_suffix(tmp_path):
    _touch(tmp_path / "2020-01" / "photo.jpg", b"data")
    _touch(tmp_path / "2026-03" / "photo_1.jpg", b"data")  # same size by accident
    # Force same size
    content = b"X" * 100
    _touch(tmp_path / "2020-01" / "img.jpg", content)
    _touch(tmp_path / "2026-03" / "img_1.jpg", content)

    groups = scan_duplicates(tmp_path)
    for g in groups:
        if g.name == "img.jpg":
            assert "2020-01" in str(g.original)
            assert all("_1" in d.name for d in g.duplicates)


def test_name_only_groups_despite_different_sizes(tmp_path):
    _touch(tmp_path / "a" / "photo.jpg", b"original high res content here")
    _touch(tmp_path / "b" / "photo.jpg", b"compressed")  # same name, different size
    # Default (name+size): NOT grouped
    assert len(scan_duplicates(tmp_path)) == 0
    # Name-only: grouped
    groups = scan_duplicates(tmp_path, name_only=True)
    assert len(groups) == 1
    assert groups[0].name == "photo.jpg"


def test_empty_folder_returns_no_groups(tmp_path):
    assert scan_duplicates(tmp_path) == []


# ---------- format_report ----------

def test_format_report_contains_key_info(tmp_path):
    groups = [DuplicateGroup(
        name="photo.jpg", size=1024,
        original=tmp_path / "a" / "photo.jpg",
        duplicates=[tmp_path / "b" / "photo.jpg"],
    )]
    report = format_report(groups, tmp_path)
    assert "photo.jpg" in report
    assert "1 024" in report or "1.0 KB" in report
    assert "SUMMARY" in report


def test_format_json_is_valid(tmp_path):
    import json
    groups = [DuplicateGroup(
        name="f.jpg", size=500,
        original=tmp_path / "f.jpg",
        duplicates=[tmp_path / "sub" / "f.jpg"],
    )]
    output = format_json(groups, tmp_path)
    data = json.loads(output)
    assert data["summary"]["groups"] == 1
    assert len(data["groups"]) == 1


# ---------- actions ----------

def test_execute_delete_removes_duplicates(tmp_path):
    orig = tmp_path / "a" / "f.jpg"
    dup = tmp_path / "b" / "f.jpg"
    _touch(orig, b"data")
    _touch(dup, b"data")

    groups = [DuplicateGroup(name="f.jpg", size=4, original=orig, duplicates=[dup])]
    deleted = execute_delete(groups)
    assert deleted == 1
    assert orig.exists()
    assert not dup.exists()


def test_execute_delete_dry_run_keeps_files(tmp_path, capsys):
    orig = tmp_path / "a" / "f.jpg"
    dup = tmp_path / "b" / "f.jpg"
    _touch(orig, b"data")
    _touch(dup, b"data")

    groups = [DuplicateGroup(name="f.jpg", size=4, original=orig, duplicates=[dup])]
    deleted = execute_delete(groups, dry_run=True)
    assert deleted == 0
    assert dup.exists()
    assert "dry-run" in capsys.readouterr().out


def test_execute_move_isolates_duplicates(tmp_path):
    orig = tmp_path / "a" / "f.jpg"
    dup = tmp_path / "b" / "f.jpg"
    _touch(orig, b"data")
    _touch(dup, b"data")
    trash = tmp_path / "trash"

    groups = [DuplicateGroup(name="f.jpg", size=4, original=orig, duplicates=[dup])]
    moved = execute_move(groups, trash)
    assert moved == 1
    assert orig.exists()
    assert not dup.exists()
    assert (trash / "f.jpg").exists()


def test_execute_move_dry_run_keeps_files(tmp_path, capsys):
    dup = tmp_path / "b" / "f.jpg"
    _touch(dup, b"data")
    trash = tmp_path / "trash"

    groups = [DuplicateGroup(name="f.jpg", size=4,
                             original=tmp_path / "a" / "f.jpg", duplicates=[dup])]
    moved = execute_move(groups, trash, dry_run=True)
    assert moved == 0
    assert dup.exists()


# ---------- CLI integration ----------

def test_cli_duplicates_subcommand(tmp_path, capsys):
    from chronosort.cli import main
    _touch(tmp_path / "a" / "f.jpg", b"content")
    _touch(tmp_path / "b" / "f.jpg", b"content")
    code = main(["duplicates", str(tmp_path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "f.jpg" in out


def test_cli_duplicates_no_results(tmp_path, capsys):
    _touch(tmp_path / "unique.jpg", b"data")
    from chronosort.cli import main
    code = main(["duplicates", str(tmp_path)])
    assert code == 0
    assert "No duplicates" in capsys.readouterr().out


def test_cli_duplicates_json(tmp_path, capsys):
    import json
    _touch(tmp_path / "a" / "f.jpg", b"xx")
    _touch(tmp_path / "b" / "f.jpg", b"xx")
    from chronosort.cli import main
    main(["duplicates", str(tmp_path), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["groups"] == 1


def test_cli_duplicates_delete_dry_run(tmp_path, capsys):
    _touch(tmp_path / "a" / "f.jpg", b"data")
    _touch(tmp_path / "b" / "f.jpg", b"data")
    from chronosort.cli import main
    main(["duplicates", str(tmp_path), "--delete", "--dry-run"])
    out = capsys.readouterr().out
    assert "dry-run" in out
    assert (tmp_path / "b" / "f.jpg").exists()


def test_cli_duplicates_no_videos(tmp_path, capsys):
    _touch(tmp_path / "a" / "v.mp4", b"video")
    _touch(tmp_path / "b" / "v.mp4", b"video")
    _touch(tmp_path / "a" / "p.jpg", b"photo")
    _touch(tmp_path / "b" / "p.jpg", b"photo")
    from chronosort.cli import main
    main(["duplicates", str(tmp_path), "--no-videos", "--json"])
    import json
    data = json.loads(capsys.readouterr().out)
    names = [g["name"] for g in data["groups"]]
    assert "p.jpg" in names
    assert "v.mp4" not in names
