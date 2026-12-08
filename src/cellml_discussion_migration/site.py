"""Exporting the archive as data for the static web archive (``web/``).

``export_site`` writes, into an output directory outside the repository::

    data/index.json              every message's metadata, threads, and months
    data/search.json             lower-cased text of every message (full-text search)
    data/messages/<id>.json      one message: headers, plain-text body, attachments
    data/attachments/<id>/...    attachments extracted from raw messages

The Vue app in ``web/`` reads these files. Only processed content is written:
transport headers are dropped and, by default, email addresses are obfuscated
(``user at example.org``) in both headers and bodies, as in the original
public Pipermail archive.
"""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path

from .archive import Archive, ArchivedMessage, obfuscate

FORMAT_VERSION = 1
LIST_NAME = "cellml-discussion"
#: How author addresses are shown: ``user at example.org``, as sent, or not at all.
ADDRESS_STYLES = ("obfuscated", "full", "none")

EMAIL_RE = re.compile(r"(?<![\w.+-])([\w.+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
FOOTER_RE = re.compile(
    r"\n*_{10,}\s*\n\s*cellml-discussion mailing list\s*\n.*\Z", re.IGNORECASE | re.DOTALL
)
REPLY_PREFIX_RE = re.compile(r"^\s*((re|aw|sv|fwd?)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)
LIST_TAG_RE = re.compile(r"\[cellml-discussion\]\s*", re.IGNORECASE)
#: Attachment extensions that a browser could execute when served from the site.
ACTIVE_EXTENSIONS = {".html", ".htm", ".xhtml", ".svg", ".js", ".mjs", ".xml", ".shtml"}
#: How far back a "Re:" message without threading headers may be attached to
#: an earlier message with the same subject.
SUBJECT_THREAD_DAYS = 120


def site_id(message: ArchivedMessage) -> str:
    """URL-friendly identifier, e.g. ``2007-03-5``."""
    return f"{message.folder_month}-{message.number}"


def clean_subject(subject: str) -> str:
    """Subject without the list tag, for display."""
    return " ".join(LIST_TAG_RE.sub("", subject).split()) or "(no subject)"


def normalise_subject(subject: str) -> str:
    """Subject reduced for matching replies to their thread."""
    text = LIST_TAG_RE.sub("", subject)
    previous = None
    while previous != text:
        previous = text
        text = LIST_TAG_RE.sub("", REPLY_PREFIX_RE.sub("", text))
    return " ".join(text.lower().split())


class _HtmlToText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(document: str) -> str:
    parser = _HtmlToText()
    parser.feed(document)
    text = "".join(parser.parts)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text)).strip() + "\n"


def _part_text(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except (LookupError, UnicodeError, KeyError):
        return (part.get_payload(decode=True) or b"").decode("utf-8", errors="replace")


def body_text(message: ArchivedMessage) -> str:
    msg = message.message
    if message.kind == "pipermail":
        text = _part_text(msg)
    else:
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is None:
            text = ""
        elif part.get_content_type() == "text/html":
            text = html_to_text(_part_text(part))
        else:
            text = _part_text(part)
    text = text.replace("\r\n", "\n")
    text = FOOTER_RE.sub("\n", text)
    return text.rstrip() + "\n"


def obfuscate_text(text: str) -> str:
    return EMAIL_RE.sub(lambda m: f"{m[1]} at {m[2]}", text)


def author_display(message: ArchivedMessage, address_style: str) -> str:
    """The original author, with their address shown as ``address_style`` says."""
    name = message.from_name
    address = message.from_address
    if address_style == "none" or not address:
        return name or "(unknown sender)"
    shown = obfuscate(address) if address_style == "obfuscated" else address
    return f"{name} <{shown}>" if name else shown


def _safe_filename(name: str, fallback: str) -> str:
    name = Path(name.replace("\\", "/")).name if name else ""
    name = re.sub(r"[^\w.\-]+", "_", name).strip("._") or fallback
    if Path(name).suffix.lower() in ACTIVE_EXTENSIONS:
        name += ".txt"
    return name[:120]


def iter_attachments(message: ArchivedMessage):
    """Attachment parts of a raw message (not the readable body)."""
    if message.kind != "raw" or not message.message.is_multipart():
        return
    body = message.message.get_body(preferencelist=("plain", "html"))
    alternatives = message.message.get_body(preferencelist=("html", "plain"))
    for part in message.message.walk():
        if part.is_multipart() or part is body or part is alternatives:
            continue
        if part.get_content_type() in ("text/plain", "text/html") and not part.get_filename():
            continue
        if part.get_content_type() == "message/rfc822":
            continue
        yield part


def find_parents(messages: list[ArchivedMessage]) -> dict[str, str | None]:
    """Map each site id to its parent's site id, using headers then subjects."""
    position = {m.message_id: i for i, m in enumerate(messages) if m.message_id}
    parents: dict[str, str | None] = {}
    latest_by_subject: dict[str, ArchivedMessage] = {}
    for index, message in enumerate(messages):
        parent = None
        candidates = message.in_reply_to + list(reversed(message.references))
        for candidate in candidates:
            found = position.get(candidate)
            if found is not None and found < index:
                parent = messages[found]
                break
        subject_key = normalise_subject(message.subject)
        if parent is None and REPLY_PREFIX_RE.match(LIST_TAG_RE.sub("", message.subject)):
            earlier = latest_by_subject.get(subject_key)
            if (
                earlier is not None
                and earlier.date is not None
                and message.date is not None
                and 0 <= (message.date - earlier.date).days <= SUBJECT_THREAD_DAYS
            ):
                parent = earlier
        parents[site_id(message)] = site_id(parent) if parent else None
        if subject_key:
            latest_by_subject[subject_key] = message
    return parents


def export_site(
    archive: Archive,
    out: Path,
    address_style: str = "obfuscated",
    title: str = "cellml-discussion archive",
) -> dict:
    """Write the site data under ``out/data``; return the index document."""
    data_dir = out / "data"
    if data_dir.exists():
        shutil.rmtree(data_dir)
    (data_dir / "messages").mkdir(parents=True)

    messages = archive.messages
    parents = find_parents(messages)
    threads: dict[str, str] = {}
    for message in messages:
        sid = site_id(message)
        parent = parents[sid]
        threads[sid] = threads[parent] if parent else sid

    index_entries = []
    search_entries = []
    for message in messages:
        sid = site_id(message)
        text = body_text(message)
        if address_style != "full":
            text = obfuscate_text(text)
        attachments = []
        for n, part in enumerate(iter_attachments(message), 1):
            payload = part.get_payload(decode=True) or b""
            name = _safe_filename(part.get_filename() or "", f"attachment-{n}")
            relative = f"attachments/{sid}/{n}-{name}"
            target = data_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            attachments.append(
                {"name": name, "path": f"data/{relative}", "type": part.get_content_type(), "size": len(payload)}
            )

        author = author_display(message, address_style)
        name = message.from_name or (
            obfuscate(message.from_address) if address_style == "obfuscated" else message.from_address
        )
        iso = message.date.astimezone(timezone.utc).isoformat() if message.date else None
        detail = {
            "id": sid,
            "subject": clean_subject(message.subject),
            "author": author,
            "name": name or "(unknown sender)",
            "date": iso,
            "dateText": message.date_text,
            "parent": parents[sid],
            "thread": threads[sid],
            "body": text,
            "attachments": attachments,
        }
        (data_dir / "messages" / f"{sid}.json").write_text(
            json.dumps(detail, ensure_ascii=False), encoding="utf-8"
        )
        index_entries.append(
            {
                "id": sid,
                "subject": detail["subject"],
                "name": detail["name"],
                "date": iso,
                "month": message.folder_month,
                "parent": parents[sid],
                "thread": threads[sid],
                "attachments": len(attachments),
            }
        )
        search_entries.append([sid, " ".join(text.lower().split())])

    index = {
        "format": FORMAT_VERSION,
        "title": title,
        "list": LIST_NAME,
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(index_entries),
        "messages": index_entries,
    }
    (data_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    (data_dir / "search.json").write_text(json.dumps(search_entries, ensure_ascii=False), encoding="utf-8")
    return index


def zip_data(out: Path, zip_path: Path) -> None:
    """Zip ``out/data`` (with ``data/`` as the top folder) for upload as a release asset."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive_zip:
        for path in sorted((out / "data").rglob("*")):
            if path.is_file():
                archive_zip.write(path, path.relative_to(out).as_posix())


def copy_web_app(web_dist: Path, out: Path) -> None:
    """Copy a built web app (``web/dist``) next to the data for local viewing."""
    for item in web_dist.iterdir():
        if item.name == "data":
            continue
        target = out / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)
