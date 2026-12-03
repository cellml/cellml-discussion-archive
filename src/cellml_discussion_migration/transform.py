"""Turning archived messages into messages to post to the Google Group.

Consumer Google Groups (``@googlegroups.com``) cannot import messages through
the Groups Migration API (that is only for Google Workspace groups), so each
archived message is re-posted by email from a single sending account. The
original author and date therefore cannot be the real sender/date; instead:

* the ``From`` display name carries the original author's name, while the
  address is always the sending account (Gmail rejects anything else);
* a short banner at the top of the body records the original author, date
  and archive location;
* ``Message-ID``/``In-Reply-To``/``References`` are rewritten consistently
  (deterministically, so no lookup table is needed) to keep threads together;
* the original MIME structure (HTML alternatives, attachments) is preserved
  for raw messages, and only transport/authentication headers are dropped.
"""

from __future__ import annotations

import copy
import email.utils
import hashlib
import html
import re
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage

from .archive import ArchivedMessage, obfuscate

ADDRESS_STYLES = ("obfuscated", "full", "none")
BANNER_TITLE = "Archived message from the cellml-discussion mailing list"


@dataclass
class RenderOptions:
    #: Address of the account the messages are sent from.
    sender: str
    #: Google Group address the messages are posted to.
    to: str
    #: Display name for From; ``{name}`` is replaced by the original author.
    from_name_template: str = "{name} (cellml-discussion archive)"
    #: How the original author's address appears in the banner.
    address_style: str = "obfuscated"
    #: Domain used for rewritten Message-IDs (defaults to the sender's domain).
    message_id_domain: str | None = None
    #: Mixed into rewritten Message-IDs; change it to re-post into a group
    #: that already holds an earlier run (Google drops repeated Message-IDs).
    message_id_salt: str = ""
    #: Send the original Date header instead of the current time.
    original_date: bool = False
    #: Remove "[cellml-discussion]" tags from subjects.
    strip_subject_prefix: bool = False

    def __post_init__(self) -> None:
        if self.address_style not in ADDRESS_STYLES:
            raise ValueError(f"address_style must be one of {ADDRESS_STYLES}")
        if "@" not in self.sender:
            raise ValueError(f"sender must be an email address: {self.sender!r}")

    @property
    def id_domain(self) -> str:
        return self.message_id_domain or self.sender.rsplit("@", 1)[1]


def rewrite_message_id(original: str, options: RenderOptions) -> str:
    digest = hashlib.sha256((options.message_id_salt + original).encode("utf-8")).hexdigest()
    return f"<cellml-discussion.{digest[:32]}@{options.id_domain}>"


def author_display(message: ArchivedMessage, address_style: str) -> str:
    """The original author as shown in the banner."""
    name = message.from_name
    address = message.from_address
    if address_style == "none" or not address:
        return name or "(unknown sender)"
    shown = obfuscate(address) if address_style == "obfuscated" else address
    return f"{name} <{shown}>" if name else shown


def banner_lines(message: ArchivedMessage, options: RenderOptions) -> list[str]:
    rule = "-" * 72
    lines = [
        rule,
        BANNER_TITLE,
        f"From:    {author_display(message, options.address_style)}",
        f"Date:    {message.date_text}",
    ]
    if message.message_id:
        lines.append(f"Message: {message.message_id}")
    lines += [rule, "", ""]
    return lines


def banner_text(message: ArchivedMessage, options: RenderOptions) -> str:
    return "\n".join(banner_lines(message, options))


def banner_html(message: ArchivedMessage, options: RenderOptions) -> str:
    text = html.escape("\n".join(banner_lines(message, options)[:-2]))
    return (
        '<pre style="font-family:monospace;color:#555;border-left:3px solid #ccc;'
        f'padding-left:8px;margin:0 0 1em 0">{text}</pre>\n'
    )


SUBJECT_PREFIX_RE = re.compile(r"\[cellml-discussion\]\s*", re.IGNORECASE)


def render_subject(message: ArchivedMessage, options: RenderOptions) -> str:
    subject = " ".join(message.subject.split()) or "(no subject)"
    if options.strip_subject_prefix:
        subject = SUBJECT_PREFIX_RE.sub("", subject).strip() or "(no subject)"
    return subject


def _decoded_text(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except (LookupError, UnicodeError, KeyError):
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace")


def _set_text(part: EmailMessage, text: str, subtype: str) -> None:
    """Replace a text part's content, keeping its disposition-free headers sane."""
    part.set_content(text, subtype=subtype, charset="utf-8", cte="quoted-printable")


def _insert_html_banner(document: str, banner: str) -> str:
    match = re.search(r"<body[^>]*>", document, re.IGNORECASE)
    if match:
        return document[: match.end()] + banner + document[match.end() :]
    return banner + document


def _body_text_parts(msg: EmailMessage) -> list[EmailMessage]:
    """Leaf text/plain and text/html parts forming the readable body.

    Attachments and the contents of forwarded (message/rfc822) messages are
    left untouched.
    """
    found: list[EmailMessage] = []

    def walk(part: EmailMessage) -> None:
        if part.get_content_maintype() == "multipart":
            for child in part.iter_parts():
                walk(child)
            return
        if part.get_content_maintype() == "message":
            return
        if part.get_content_type() not in ("text/plain", "text/html"):
            return
        if part.get_content_disposition() == "attachment":
            return
        found.append(part)

    walk(msg)
    # Only the first of each type: later ones are typically inline attachments.
    first: dict[str, EmailMessage] = {}
    for part in found:
        first.setdefault(part.get_content_type(), part)
    return list(first.values())


def _body_from_pipermail(message: ArchivedMessage, options: RenderOptions) -> EmailMessage:
    body = EmailMessage()
    text = _decoded_text(message.message)
    _set_text(body, banner_text(message, options) + text, "plain")
    return body


def _body_from_raw(message: ArchivedMessage, options: RenderOptions) -> EmailMessage:
    body = copy.deepcopy(message.message)
    # Keep only the headers describing the content itself.
    for name in list(dict.fromkeys(body.keys())):
        if not name.lower().startswith("content-") and name.lower() != "mime-version":
            del body[name]

    parts = _body_text_parts(body)
    if not parts:
        # e.g. a message that is only an attachment: put the banner first.
        wrapper = EmailMessage()
        wrapper.set_content(banner_text(message, options), charset="utf-8")
        wrapper.make_mixed()
        wrapper.attach(body)
        return wrapper
    for part in parts:
        text = _decoded_text(part)
        if part.get_content_type() == "text/html":
            _set_text(part, _insert_html_banner(text, banner_html(message, options)), "html")
        else:
            _set_text(part, banner_text(message, options) + text, "plain")
    return body


def render(
    message: ArchivedMessage,
    options: RenderOptions,
    now: datetime | None = None,
) -> EmailMessage:
    """Build the message to post to the group for one archived message."""
    if message.kind == "pipermail":
        out = _body_from_pipermail(message, options)
    else:
        out = _body_from_raw(message, options)

    # Put the envelope headers first for readability of exported .eml files.
    content_headers = [(k, v) for k, v in out.items()]
    for key in list(dict.fromkeys(out.keys())):
        del out[key]

    name = message.from_name or (
        obfuscate(message.from_address) if message.from_address else "unknown sender"
    )
    out["From"] = email.utils.formataddr(
        (options.from_name_template.format(name=name), options.sender)
    )
    out["To"] = options.to
    out["Subject"] = render_subject(message, options)
    if options.original_date and message.date is not None:
        out["Date"] = email.utils.format_datetime(message.date)
    else:
        out["Date"] = email.utils.format_datetime(now or datetime.now().astimezone())
    out["Message-ID"] = rewrite_message_id(message.message_id or message.key, options)
    if message.in_reply_to:
        out["In-Reply-To"] = " ".join(rewrite_message_id(m, options) for m in message.in_reply_to)
    references = message.references or message.in_reply_to
    if references:
        out["References"] = " ".join(rewrite_message_id(m, options) for m in references)
    if message.message_id:
        out["X-Original-Message-ID"] = message.message_id
    out["X-Original-Date"] = message.date_text
    out["X-Archive-Source"] = message.key
    for key, value in content_headers:
        out[key] = value
    if "MIME-Version" not in out:
        out["MIME-Version"] = "1.0"
    return out
