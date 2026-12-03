"""Reading the cellml-discussion mailing list archive.

The archive is a directory of month folders (``cellml-discussion_YYYY-MM``),
each holding one message per file, with the files named ``1``, ``2``, ...

Two storage formats are present:

``pipermail``
    Mailman 2 (Pipermail) text exports, mostly 2004-2013. They start with an
    mbox ``From `` line, carry only a handful of headers, have addresses
    obfuscated as ``user at example.org`` and have attachments "scrubbed"
    (replaced by a note in the body).

``raw``
    Complete RFC 5322 messages as delivered, mostly 2013 onwards, including
    transport headers and the full MIME structure (HTML parts, attachments).
"""

from __future__ import annotations

import email
import email.policy
import email.utils
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

FOLDER_RE = re.compile(r"^(?P<list>.+)_(?P<year>\d{4})-(?P<month>\d{2})$")
MESSAGE_ID_RE = re.compile(r"<[^<>\s]+>")

#: Timezone assumed for Pipermail ``Date`` values that do not carry one. The
#: list was hosted at the University of Auckland.
DEFAULT_ARCHIVE_TZ = "Pacific/Auckland"


@dataclass
class ArchivedMessage:
    """One message from the archive, normalised across both formats."""

    path: Path
    #: Path relative to the archive root using forward slashes, e.g.
    #: ``cellml-discussion_2007-03/5``. Stable identifier for a message.
    key: str
    folder: str
    number: int
    kind: str  # "pipermail" or "raw"
    message: EmailMessage
    message_id: str
    subject: str
    from_name: str
    from_address: str
    date_text: str
    date: datetime | None  # timezone aware, or None if unparseable
    in_reply_to: list[str]
    references: list[str]

    @property
    def sort_key(self) -> tuple:
        when = self.date or datetime.min.replace(tzinfo=timezone.utc)
        return (self.folder_month, when, self.number)

    @property
    def folder_month(self) -> str:
        match = FOLDER_RE.match(self.folder)
        return f"{match['year']}-{match['month']}" if match else self.folder


def deobfuscate(address: str) -> str:
    """Turn Pipermail's ``user at example.org`` back into ``user@example.org``."""
    return re.sub(r"\s+at\s+", "@", address.strip(), count=1)


def obfuscate(address: str) -> str:
    """Render an address the way Pipermail does: ``user at example.org``."""
    return address.replace("@", " at ", 1)


def parse_message_ids(value: str | None) -> list[str]:
    if not value:
        return []
    return MESSAGE_ID_RE.findall(str(value))


def parse_date(value: str, default_tz: tzinfo) -> datetime | None:
    """Parse an RFC 5322 or Pipermail (asctime style) date to an aware datetime."""
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=default_tz)
    return parsed


def _header(msg: EmailMessage, name: str) -> str:
    """Return a header as decoded text, tolerating malformed values."""
    try:
        value = msg.get(name)
    except Exception:  # malformed header that the parser cannot model
        value = msg.get_all(name, failobj=[None])[0]
    return "" if value is None else str(value).strip()


def _raw_header(msg: EmailMessage, name: str) -> str:
    """Return a header's source text, without any structured parsing."""
    return next((str(v) for k, v in msg.raw_items() if k.lower() == name.lower()), "")


def read_message(path: Path, root: Path, default_tz: tzinfo) -> ArchivedMessage:
    raw = path.read_bytes()
    kind = "raw"
    if raw.startswith(b"From "):
        # Pipermail export: drop the mbox separator line.
        raw = raw.split(b"\n", 1)[1] if b"\n" in raw else b""
        kind = "pipermail"
    msg = email.message_from_bytes(raw, policy=email.policy.default)

    if kind == "pipermail":
        # e.g. "a.cuellar at auckland.ac.nz (Autumn Cuellar)". Use the raw
        # header text: the structured header parser discards the comment
        # that holds the sender's name.
        raw_from = _raw_header(msg, "From")
        name, address = email.utils.parseaddr(deobfuscate(" ".join(raw_from.split())))
    else:
        name, address = email.utils.parseaddr(_header(msg, "From"))

    # Raw text, as the structured parser normalises (and can mangle) dates.
    date_text = " ".join(_raw_header(msg, "Date").split())
    relative = path.relative_to(root)
    return ArchivedMessage(
        path=path,
        key=relative.as_posix(),
        folder=relative.parts[0],
        number=int(path.name) if path.name.isdigit() else 0,
        kind=kind,
        message=msg,
        message_id=(parse_message_ids(_header(msg, "Message-ID")) or [""])[0],
        subject=_header(msg, "Subject"),
        from_name=name.strip(),
        from_address=address.strip(),
        date_text=date_text,
        date=parse_date(date_text, default_tz),
        in_reply_to=parse_message_ids(_header(msg, "In-Reply-To")),
        references=parse_message_ids(_header(msg, "References")),
    )


def iter_message_files(root: Path) -> Iterator[Path]:
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        files = [p for p in folder.iterdir() if p.is_file()]
        files.sort(key=lambda p: (not p.name.isdigit(), int(p.name) if p.name.isdigit() else 0, p.name))
        yield from files


@dataclass
class Archive:
    root: Path
    messages: list[ArchivedMessage]
    #: Messages skipped because an earlier message had the same Message-ID.
    duplicates: list[tuple[ArchivedMessage, ArchivedMessage]]

    def by_key(self, key: str) -> ArchivedMessage:
        for message in self.messages:
            if message.key == key:
                return message
        raise KeyError(key)


def load_archive(root: Path | str, archive_tz: str = DEFAULT_ARCHIVE_TZ) -> Archive:
    """Load every message under ``root``, sorted chronologically and de-duplicated.

    Messages are ordered by archive month, then by their ``Date`` header, then
    by file number, so that replies follow the messages they answer.
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Archive directory not found: {root}")
    default_tz = ZoneInfo(archive_tz)
    loaded = [read_message(p, root, default_tz) for p in iter_message_files(root)]
    loaded.sort(key=lambda m: m.sort_key)

    seen: dict[str, ArchivedMessage] = {}
    unique: list[ArchivedMessage] = []
    duplicates: list[tuple[ArchivedMessage, ArchivedMessage]] = []
    for message in loaded:
        if message.message_id and message.message_id in seen:
            duplicates.append((message, seen[message.message_id]))
            continue
        if message.message_id:
            seen[message.message_id] = message
        unique.append(message)
    return Archive(root=root, messages=unique, duplicates=duplicates)
