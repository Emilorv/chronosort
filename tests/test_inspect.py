
from chronosort.inspect import inspect


def test_inspect_reports_on_datable_file(tmp_path, capsys):
    path = tmp_path / "20200115_130000.mp4"
    path.write_bytes(b"x")
    code = inspect([path])
    assert code == 0
    out = capsys.readouterr().out
    assert "filename" in out
    assert "2020-01" in out


def test_inspect_flags_unknown_file(tmp_path, capsys):
    path = tmp_path / "recouvrance.jpg"
    path.write_bytes(b"x")
    code = inspect([path])
    out = capsys.readouterr().out
    # With no filename pattern and a fresh mtime, routes to quarantine
    assert "_unknown" in out or "quarantaine" in out
    assert code == 0


def test_inspect_reports_missing_file(tmp_path, capsys):
    missing = tmp_path / "ghost.jpg"
    code = inspect([missing])
    assert code == 1
    assert "Introuvable" in capsys.readouterr().out


def test_inspect_skips_directories(tmp_path, capsys):
    # Passing a directory path should not crash
    code = inspect([tmp_path])
    # No files to inspect → exits with 1
    assert code == 1


def test_inspect_handles_multiple_paths(tmp_path, capsys):
    a = tmp_path / "20210101_120000.jpg"
    b = tmp_path / "20220202_130000.mp4"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    code = inspect([a, b])
    assert code == 0
    out = capsys.readouterr().out
    assert "2021-01" in out
    assert "2022-02" in out
