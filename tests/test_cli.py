import email
import smtplib

import pytest

from cellml_discussion_migration import cli
from cellml_discussion_migration.ledger import SendLedger
from cellml_discussion_migration.sender import SendingLimitReached, SmtpSender

GROUP = "group@googlegroups.com"
SENDER = "migrator@example.com"


class FakeSender:
    """Stands in for SmtpSender; records messages instead of sending them."""

    sent: list = []
    fail_after: int | None = None

    def __init__(self, host, port, user, password):
        self.user = user

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def send(self, message, to):
        if FakeSender.fail_after is not None and len(FakeSender.sent) >= FakeSender.fail_after:
            raise SendingLimitReached("550 5.4.5 Daily user sending limit exceeded")
        FakeSender.sent.append((to, message))


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    FakeSender.sent = []
    FakeSender.fail_after = None
    monkeypatch.setattr(cli, "SmtpSender", FakeSender)
    monkeypatch.setenv("CELLML_SMTP_PASSWORD", "app-password")
    for name in ("CELLML_ARCHIVE", "CELLML_GROUP", "CELLML_STATE", "CELLML_SMTP_USER"):
        monkeypatch.delenv(name, raising=False)


def run(*argv):
    return cli.main([str(a) for a in argv])


def send_args(archive_dir, state, *extra):
    return ("send", "--archive", archive_dir, "--to", GROUP, "--sender", SENDER,
            "--state", state, "--delay", 0, "--yes", *extra)


def test_scan(archive_dir, capsys):
    assert run("scan", "--archive", archive_dir, "--list") == 0
    out = capsys.readouterr().out
    assert "Messages: 3 unique (1 duplicates skipped)" in out
    assert "cellml-discussion_2007-03/2" in out


def test_export_writes_eml_files(archive_dir, tmp_path):
    out_dir = tmp_path / "export"
    assert run("export", "--archive", archive_dir, "--to", GROUP, "--out", out_dir) == 0
    files = sorted(p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*.eml"))
    assert files == [
        "cellml-discussion_2007-03/1.eml",
        "cellml-discussion_2007-03/2.eml",
        "cellml-discussion_2026-05/1.eml",
    ]
    parsed = email.message_from_bytes((out_dir / "cellml-discussion_2007-03/1.eml").read_bytes())
    assert parsed["To"] == GROUP


def test_export_refuses_repo_location(archive_dir):
    with pytest.raises(SystemExit):
        run("export", "--archive", archive_dir, "--to", GROUP, "--out", cli.PROJECT_ROOT / "export")


def test_send_in_order_and_resume(archive_dir, tmp_path, capsys):
    state = tmp_path / "state" / "ledger.jsonl"
    assert run(*send_args(archive_dir, state, "--limit", 2)) == 0
    assert [m["X-Archive-Source"] for _, m in FakeSender.sent] == [
        "cellml-discussion_2007-03/1",
        "cellml-discussion_2007-03/2",
    ]
    assert all(to == GROUP for to, _ in FakeSender.sent)

    # A second run resumes with the remaining message only.
    assert run(*send_args(archive_dir, state)) == 0
    assert [m["X-Archive-Source"] for _, m in FakeSender.sent][2:] == ["cellml-discussion_2026-05/1"]

    # And a third run has nothing left to do.
    capsys.readouterr()
    assert run(*send_args(archive_dir, state)) == 0
    assert "Nothing to send" in capsys.readouterr().out
    assert len(FakeSender.sent) == 3

    ledger = SendLedger(state)
    assert ledger.sent_count(GROUP) == 3
    assert not ledger.is_sent("other@googlegroups.com", "cellml-discussion_2007-03/1")


def test_send_stops_cleanly_at_sending_limit(archive_dir, tmp_path):
    state = tmp_path / "ledger.jsonl"
    FakeSender.fail_after = 1
    assert run(*send_args(archive_dir, state)) == 2
    assert SendLedger(state).sent_count(GROUP) == 1


def test_send_dry_run_sends_nothing(archive_dir, tmp_path, capsys):
    state = tmp_path / "ledger.jsonl"
    assert run(*send_args(archive_dir, state, "--dry-run")) == 0
    assert FakeSender.sent == []
    assert not state.exists()
    assert capsys.readouterr().out.count("would send") == 3


def test_send_only_selection(archive_dir, tmp_path):
    state = tmp_path / "ledger.jsonl"
    assert run(*send_args(archive_dir, state, "--only", "cellml-discussion_2026-05")) == 0
    assert [m["X-Archive-Source"] for _, m in FakeSender.sent] == ["cellml-discussion_2026-05/1"]
    with pytest.raises(SystemExit):
        run(*send_args(archive_dir, state, "--only", "cellml-discussion_1999-01/1"))


def test_status(archive_dir, tmp_path, capsys):
    state = tmp_path / "ledger.jsonl"
    run(*send_args(archive_dir, state, "--limit", 1))
    capsys.readouterr()
    assert run("status", "--archive", archive_dir, "--to", GROUP, "--state", state) == 0
    out = capsys.readouterr().out
    assert "Sent: 1 / 3   Remaining: 2" in out


def test_quota_errors_are_recognised():
    class Dropping:
        def send_message(self, *a, **k):
            raise smtplib.SMTPDataError(550, b"5.4.5 Daily user sending limit exceeded.")

    sender = SmtpSender("host", 587, "u", "p")
    sender._smtp = Dropping()
    with pytest.raises(SendingLimitReached):
        sender.send(email.message.EmailMessage(), GROUP)
