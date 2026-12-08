import pytest

from cellml_discussion_migration import cli


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("CELLML_ARCHIVE", raising=False)


def run(*argv):
    return cli.main([str(a) for a in argv])


def test_scan(archive_dir, capsys):
    assert run("scan", "--archive", archive_dir, "--list") == 0
    out = capsys.readouterr().out
    assert "Messages: 3 unique (1 duplicates skipped)" in out
    assert "cellml-discussion_2007-03/2" in out
