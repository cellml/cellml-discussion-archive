"""Google Groups Migration API (groupsmigration.googleapis.com).

The API's ``archive.insert`` method imports an RFC 822 message directly into
a group's archive, without emailing members. Google documents it for Google
Workspace groups; whether it accepts consumer ``@googlegroups.com`` groups
is not stated, which is what the ``api-probe`` command is for.

Authorisation uses an OAuth client of type "Desktop app" from a Google Cloud
project in which the Groups Migration API is enabled. The client secret and
the cached token are credentials: keep them outside the repository.
"""

from __future__ import annotations

import email.utils
import uuid
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote

SCOPES = ["https://www.googleapis.com/auth/apps.groups.migration"]
INSERT_URL = "https://www.googleapis.com/upload/groups/v1/groups/{group}/archive?uploadType=media"

#: Default date for the probe message: old enough that it is obvious whether
#: Google Groups shows the message's own Date or the time it was imported.
PROBE_DATE = "Mon, 12 Mar 2007 12:45:26 +1300"


def load_credentials(client_secrets: Path, token_cache: Path):
    """Return OAuth credentials, signing in through the browser if needed."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if token_cache.exists():
        creds = Credentials.from_authorized_user_file(str(token_cache), SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), SCOPES)
        creds = flow.run_local_server(port=0)
    token_cache.parent.mkdir(parents=True, exist_ok=True)
    token_cache.write_text(creds.to_json(), encoding="utf-8")
    return creds


def build_probe_message(sender: str, group: str, date: str = PROBE_DATE, now: datetime | None = None) -> EmailMessage:
    """A small, clearly labelled test message for the probe."""
    now = now or datetime.now().astimezone()
    msg = EmailMessage()
    msg["From"] = email.utils.formataddr(("Groups Migration API probe", sender))
    msg["To"] = group
    msg["Subject"] = f"Groups Migration API probe {now:%Y-%m-%d %H:%M:%S}"
    msg["Date"] = date
    msg["Message-ID"] = f"<probe.{uuid.uuid4().hex}@{sender.rsplit('@', 1)[1]}>"
    msg.set_content(
        "This is a test message from cellml-discussion-migrate api-probe.\n"
        "\n"
        "It checks whether the Google Groups Migration API can import messages\n"
        "into this group. If you can read this in the group, it can.\n"
        "\n"
        f"The message's Date header is: {date}\n"
        f"It was imported at:           {email.utils.format_datetime(now)}\n"
        "Compare these with the date Google Groups shows for this message.\n"
        "\n"
        "This message can be deleted.\n"
    )
    return msg


@dataclass
class InsertResult:
    http_status: int
    response_code: str | None
    body: str

    @property
    def ok(self) -> bool:
        return self.http_status == 200 and self.response_code == "SUCCESS"


def insert_message(session, group: str, raw: bytes) -> InsertResult:
    """Import one message into ``group``'s archive.

    ``session`` is a requests-style session that adds authorisation, e.g.
    ``google.auth.transport.requests.AuthorizedSession``.
    """
    response = session.post(
        INSERT_URL.format(group=quote(group, safe="@")),
        data=raw,
        headers={"Content-Type": "message/rfc822"},
        timeout=120,
    )
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    code = payload.get("responseCode") if isinstance(payload, dict) else None
    return InsertResult(response.status_code, code, response.text)


def explain(result: InsertResult) -> str:
    """A human-readable interpretation of a probe result."""
    if result.ok:
        return (
            "SUCCESS: the Groups Migration API accepted the message.\n"
            "Check the group in the web interface: the message should be there, and the\n"
            "date it shows tells you whether original dates are preserved."
        )
    if "SERVICE_DISABLED" in result.body or "has not been used in project" in result.body:
        return (
            "API NOT ENABLED: enable the Groups Migration API in the Google Cloud project\n"
            "that owns the OAuth client, wait a few minutes, and try again."
        )
    if "does not belong to any customer" in result.body:
        return (
            "NOT SUPPORTED: Google says the signed-in account does not belong to any customer,\n"
            "i.e. it is not part of a Google Workspace organisation. The Groups Migration API\n"
            "looks groups up in the caller's Workspace directory, so it cannot import into\n"
            "consumer @googlegroups.com groups. Use the email (send) route instead."
        )
    if result.http_status in (401, 403):
        return (
            f"REFUSED (HTTP {result.http_status}): the API would not let this account import into\n"
            "this group. This is what is expected if the API only supports Google Workspace\n"
            "groups, or if the signed-in account is not an owner/manager of the group.\n"
            "Check that you signed in as the group's owner before concluding it cannot work."
        )
    if result.http_status == 404:
        return f"NOT FOUND (HTTP 404): the API does not recognise the group address."
    if result.http_status == 400:
        return f"INVALID (HTTP 400): the API rejected the message itself ({result.response_code})."
    return f"UNEXPECTED (HTTP {result.http_status}, {result.response_code})."
