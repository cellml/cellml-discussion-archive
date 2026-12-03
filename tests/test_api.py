import email
from datetime import datetime, timezone

import pytest

from cellml_discussion_migration import api, cli

GROUP = "group@googlegroups.com"


class FakeResponse:
    def __init__(self, status, text):
        self.status_code = status
        self.text = text

    def json(self):
        import json

        return json.loads(self.text)


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, data, headers, timeout):
        self.calls.append((url, data, headers))
        return self.response


def test_probe_message():
    msg = api.build_probe_message("me@example.com", GROUP, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    parsed = email.message_from_bytes(msg.as_bytes())
    assert parsed["To"] == GROUP
    assert parsed["Date"] == api.PROBE_DATE
    assert parsed["From"] == "Groups Migration API probe <me@example.com>"
    assert parsed["Message-ID"].endswith("@example.com>")
    assert "Groups Migration API probe 2026-12-03" in parsed["Subject"]


def test_insert_success():
    session = FakeSession(FakeResponse(200, '{"kind": "groupsmigration#groups", "responseCode": "SUCCESS"}'))
    result = api.insert_message(session, GROUP, b"raw")
    assert result.ok
    url, data, headers = session.calls[0]
    assert url == "https://www.googleapis.com/upload/groups/v1/groups/group@googlegroups.com/archive?uploadType=media"
    assert data == b"raw"
    assert headers == {"Content-Type": "message/rfc822"}
    assert api.explain(result).startswith("SUCCESS")


@pytest.mark.parametrize(
    "status, body, expected",
    [
        (403, '{"error": {"code": 403, "message": "Forbidden"}}', "REFUSED"),
        (401, "not json", "REFUSED"),
        (403, '{"error": {"status": "PERMISSION_DENIED", "details": [{"reason": "SERVICE_DISABLED"}]}}', "API NOT ENABLED"),
        (404, "{}", "NOT FOUND"),
        (
            404,
            '{"error": {"code": 404, "errors": [{"reason": "notFound"}, '
            '{"message": "User does not belong to any customer", "reason": "invalid"}, '
            '{"message": "Unable to lookup group", "reason": "notFound"}]}}',
            "NOT SUPPORTED",
        ),
        (400, '{"responseCode": "INVALID_MESSAGE"}', "INVALID"),
    ],
)
def test_insert_failures(status, body, expected):
    result = api.insert_message(FakeSession(FakeResponse(status, body)), GROUP, b"raw")
    assert not result.ok
    assert api.explain(result).startswith(expected)


def test_probe_dry_run(capsys, monkeypatch):
    for name in ("CELLML_GROUP", "CELLML_SMTP_USER", "CELLML_OAUTH_CLIENT"):
        monkeypatch.delenv(name, raising=False)
    assert cli.main(["api-probe", "--to", GROUP, "--sender", "me@example.com", "--dry-run"]) == 0
    assert "To: group@googlegroups.com" in capsys.readouterr().out


def test_probe_requires_client_secrets(monkeypatch):
    monkeypatch.delenv("CELLML_OAUTH_CLIENT", raising=False)
    with pytest.raises(SystemExit):
        cli.main(["api-probe", "--to", GROUP, "--sender", "me@example.com", "--yes"])
