"""Optional per-type folders (--images-folder, --videos-folder, --documents-folder)."""
from pathlib import Path

import pytest

from chronosort.cli import _build_parser, _resolve
from chronosort.config import SortConfig
from chronosort.core.categories import category_for
from chronosort.orchestrator import Sorter
from chronosort.reporter import StatsReporter


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)



@pytest.mark.parametrize("name, expected", [
    ("a.jpg", "images"), ("a.JPEG", "images"), ("a.heic", "images"),
    ("a.png", "images"), ("a.cr2", "images"),
    ("a.mp4", "videos"), ("a.MOV", "videos"), ("a.3gp", "videos"),
    ("a.pdf", "documents"), ("a.docx", "documents"), ("a.txt", "documents"),
    ("noextension", "documents"),
])
def test_category_for(name, expected):
    assert category_for(Path(name)) == expected


def _mixed_source(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    _touch(src / "20210101_120000.jpg")
    _touch(src / "20210101_120000.mp4")
    _touch(src / "report_20210101.pdf")
    return src


def _sort(tmp_path: Path, **kwargs) -> Path:
    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(source=_mixed_source(tmp_path), destination=dst,
                                  quarantine_enabled=False, **kwargs)).run()
    return dst


def test_default_has_no_type_folders(tmp_path):
    dst = _sort(tmp_path)
    assert sorted(p.name for p in (dst / "2021-01").iterdir()) == [
        "20210101_120000.jpg", "20210101_120000.mp4", "report_20210101.pdf"]
    assert [p.name for p in dst.iterdir()] == ["2021-01"]


def test_all_type_folders_with_default_names(tmp_path):
    dst = _sort(tmp_path, images_folder=True, videos_folder=True, documents_folder=True)
    assert (dst / "images" / "2021-01" / "20210101_120000.jpg").exists()
    assert (dst / "videos" / "2021-01" / "20210101_120000.mp4").exists()
    assert (dst / "documents" / "2021-01" / "report_20210101.pdf").exists()


def test_custom_type_folder_names(tmp_path):
    dst = _sort(tmp_path, images_folder="Bilder", videos_folder="Videoer",
                documents_folder="Dokumenter")
    assert sorted(p.name for p in dst.iterdir()) == ["Bilder", "Dokumenter", "Videoer"]
    assert (dst / "Bilder" / "2021-01" / "20210101_120000.jpg").exists()
    assert (dst / "Videoer" / "2021-01" / "20210101_120000.mp4").exists()
    assert (dst / "Dokumenter" / "2021-01" / "report_20210101.pdf").exists()


def test_only_some_types_get_a_folder(tmp_path):
    dst = _sort(tmp_path, images_folder="Bilder")
    assert (dst / "Bilder" / "2021-01" / "20210101_120000.jpg").exists()
    assert (dst / "2021-01" / "20210101_120000.mp4").exists()
    assert (dst / "2021-01" / "report_20210101.pdf").exists()


def test_quarantined_files_go_under_type_folder(tmp_path):
    src = tmp_path / "src"
    _touch(src / "unknowable.png")  # fresh mtime -> quarantine
    dst = tmp_path / "dst"
    Sorter.from_config(SortConfig(source=src, destination=dst, images_folder="Bilder")).run()
    assert (dst / "Bilder" / "_unknown" / "unknowable.png").exists()


def _cli(tmp_path, *flags, user_defaults=None):
    args = _build_parser().parse_args(["sort", str(tmp_path), str(tmp_path / "dst"), *flags])
    return _resolve(args, user_defaults or {})


def test_cli_type_folders_off_by_default(tmp_path):
    cfg = _cli(tmp_path)
    assert (cfg.images_folder, cfg.videos_folder, cfg.documents_folder) == (None, None, None)


def test_cli_flag_without_value_uses_default_name(tmp_path):
    cfg = _cli(tmp_path, "--images-folder", "--videos-folder", "--documents-folder")
    assert (cfg.images_folder, cfg.videos_folder, cfg.documents_folder) == (
        "images", "videos", "documents")


def test_cli_flag_with_value_uses_that_name(tmp_path):
    cfg = _cli(tmp_path, "--images-folder", "Bilder", "--documents-folder=Dokumenter")
    assert cfg.images_folder == "Bilder"
    assert cfg.videos_folder is None
    assert cfg.documents_folder == "Dokumenter"


def test_config_file_values_and_precedence(tmp_path):
    cfg = _cli(tmp_path, "--images-folder", "Bilder",
               user_defaults={"images_folder": "Photos", "videos_folder": True,
                              "documents_folder": False})
    assert cfg.images_folder == "Bilder"   # CLI flag beats config file
    assert cfg.videos_folder == "videos"   # true -> default name
    assert cfg.documents_folder is None    # false -> off


@pytest.mark.parametrize("bad", ["", "   ", ".", "..", "a/b", "a\\b", 42])
def test_invalid_type_folder_name_rejected(tmp_path, bad):
    with pytest.raises(ValueError, match="images_folder"):
        SortConfig(source=tmp_path, destination=tmp_path, images_folder=bad)


def test_cli_reports_invalid_folder_name(tmp_path, capsys):
    from chronosort.cli import main
    code = main(["sort", str(tmp_path), str(tmp_path / "dst"), "--images-folder", "a/b"])
    assert code == 1
    assert "Invalid configuration" in capsys.readouterr().out


def test_outlier_detection_ignores_type_folder_quarantine(capsys):
    stats = StatsReporter()
    stats.per_folder.update({
        "Bilder/2021-01": 1, "Bilder/2021-02": 1, "Bilder/2021-03": 1,
        "Bilder/_unknown": 5000,
    })
    stats.print_summary()
    assert "UNUSUAL MONTHS" not in capsys.readouterr().out
