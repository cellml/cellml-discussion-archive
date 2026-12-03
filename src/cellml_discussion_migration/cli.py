"""Command line interface: ``cellml-discussion-migrate``."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import __version__
from .archive import DEFAULT_ARCHIVE_TZ, Archive, ArchivedMessage, load_archive
from .ledger import SendLedger
from .sender import GMAIL_HOST, SendingLimitReached, SmtpSender
from .transform import ADDRESS_STYLES, RenderOptions, render

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _env(name: str) -> str | None:
    return os.environ.get(name) or None


def ensure_outside_repo(path: Path, what: str, force: bool = False) -> None:
    """Refuse to write list data inside this tool's git repository."""
    if not (PROJECT_ROOT / ".git").exists() or force:
        return
    resolved = path.resolve()
    if resolved == PROJECT_ROOT or PROJECT_ROOT in resolved.parents:
        sys.exit(
            f"Refusing to write the {what} inside the project repository ({PROJECT_ROOT}).\n"
            "Mailing list data must be kept outside the repo; choose another location."
        )


def _add_archive_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--archive",
        type=Path,
        default=_env("CELLML_ARCHIVE"),
        required=_env("CELLML_ARCHIVE") is None,
        help="archive directory holding the cellml-discussion_YYYY-MM folders "
        "(default: $CELLML_ARCHIVE)",
    )
    parser.add_argument(
        "--archive-timezone",
        default=DEFAULT_ARCHIVE_TZ,
        help=f"timezone for archive dates that lack one (default: {DEFAULT_ARCHIVE_TZ})",
    )


def _add_selection_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--only",
        nargs="+",
        metavar="KEY",
        help="only these messages, e.g. cellml-discussion_2007-03/5 (or a whole "
        "month folder such as cellml-discussion_2007-03)",
    )
    parser.add_argument("--limit", type=int, help="stop after this many messages")


def _add_render_args(parser: argparse.ArgumentParser, sender_required: bool) -> None:
    group = parser.add_argument_group("message rendering")
    group.add_argument(
        "--to",
        default=_env("CELLML_GROUP"),
        required=_env("CELLML_GROUP") is None,
        help="Google Group address to post to (default: $CELLML_GROUP)",
    )
    group.add_argument(
        "--sender",
        default=_env("CELLML_SMTP_USER") or (None if sender_required else "archive@example.invalid"),
        help="address the messages come from; for sending this must be the SMTP "
        "account (default: $CELLML_SMTP_USER)",
    )
    group.add_argument(
        "--from-name-template",
        default="{name} (cellml-discussion archive)",
        help="display name for From; {name} is the original author "
        "(default: '%(default)s')",
    )
    group.add_argument(
        "--address-style",
        choices=ADDRESS_STYLES,
        default="obfuscated",
        help="how original author addresses appear in the banner (default: %(default)s)",
    )
    group.add_argument(
        "--strip-subject-prefix",
        action="store_true",
        help="remove [cellml-discussion] tags from subjects",
    )
    group.add_argument(
        "--original-date",
        action="store_true",
        help="send the original Date header rather than the current time "
        "(experimental: Google may ignore or penalise old dates)",
    )
    group.add_argument(
        "--message-id-salt",
        default="",
        help="change to generate a fresh set of Message-IDs, e.g. when re-posting "
        "to a group that still holds an earlier run",
    )
    group.add_argument("--message-id-domain", help="domain for generated Message-IDs")


def _render_options(args: argparse.Namespace) -> RenderOptions:
    if not args.sender:
        sys.exit("--sender (or $CELLML_SMTP_USER) is required")
    return RenderOptions(
        sender=args.sender,
        to=args.to,
        from_name_template=args.from_name_template,
        address_style=args.address_style,
        message_id_domain=args.message_id_domain,
        message_id_salt=args.message_id_salt,
        original_date=args.original_date,
        strip_subject_prefix=args.strip_subject_prefix,
    )


def _load(args: argparse.Namespace) -> Archive:
    try:
        return load_archive(args.archive, args.archive_timezone)
    except FileNotFoundError as error:
        sys.exit(str(error))


def _select(archive: Archive, args: argparse.Namespace) -> list[ArchivedMessage]:
    messages = archive.messages
    if args.only:
        wanted = {k.strip("/").replace("\\", "/") for k in args.only}
        messages = [m for m in messages if m.key in wanted or m.folder in wanted]
        found = {m.key for m in messages} | {m.folder for m in messages}
        missing = wanted - found
        if missing:
            sys.exit(f"Not found in the archive (or skipped as duplicates): {', '.join(sorted(missing))}")
    return messages


def _describe(message: ArchivedMessage) -> str:
    when = message.date.strftime("%Y-%m-%d") if message.date else "????-??-??"
    who = message.from_name or message.from_address
    return f"{message.key:<32} {when}  {who[:24]:<24}  {message.subject[:60]}"


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------


def cmd_scan(args: argparse.Namespace) -> int:
    archive = _load(args)
    messages = archive.messages
    print(f"Archive: {archive.root}")
    print(f"Messages: {len(messages)} unique ({len(archive.duplicates)} duplicates skipped)")
    kinds = Counter(m.kind for m in messages)
    print(f"Formats: {kinds['pipermail']} pipermail, {kinds['raw']} raw")
    if messages:
        print(f"Range: {messages[0].date_text}  ->  {messages[-1].date_text}")
    years = Counter(m.folder_month[:4] for m in messages)
    print("Per year: " + ", ".join(f"{y}: {n}" for y, n in sorted(years.items())))
    authors = Counter(m.from_name or m.from_address for m in messages)
    print(f"Distinct authors: {len(authors)}")
    replies = sum(1 for m in messages if m.in_reply_to or m.references)
    print(f"Replies (with threading headers): {replies}")
    undated = [m.key for m in messages if m.date is None]
    if undated:
        print(f"Unparseable dates ({len(undated)}): {', '.join(undated[:10])}")
    for duplicate, original in archive.duplicates:
        print(f"Duplicate: {duplicate.key} repeats {original.key} ({original.message_id})")
    if args.list:
        print()
        for message in messages:
            print(_describe(message))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    ensure_outside_repo(args.out, "exported messages", args.force)
    archive = _load(args)
    options = _render_options(args)
    messages = _select(archive, args)[: args.limit]
    for message in messages:
        target = args.out / message.folder / f"{message.number}.eml"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(render(message, options).as_bytes())
    print(f"Wrote {len(messages)} messages to {args.out}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    archive = _load(args)
    ledger = SendLedger(args.state)
    sent = [m for m in archive.messages if ledger.is_sent(args.to, m.key)]
    pending = [m for m in archive.messages if not ledger.is_sent(args.to, m.key)]
    print(f"Group: {args.to}")
    print(f"Sent: {len(sent)} / {len(archive.messages)}   Remaining: {len(pending)}")
    if sent:
        print(f"Last sent:  {_describe(sent[-1])}")
    if pending:
        print(f"Next up:    {_describe(pending[0])}")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    ensure_outside_repo(args.state, "send ledger", args.force)
    archive = _load(args)
    options = _render_options(args)
    ledger = SendLedger(args.state)
    pending = [m for m in _select(archive, args) if not ledger.is_sent(args.to, m.key)]
    pending = pending[: args.limit]
    if not pending:
        print(f"Nothing to send: every selected message is already recorded as sent to {args.to}.")
        return 0

    print(f"{len(pending)} message(s) to post to {args.to} from {options.sender}")
    print(f"First: {_describe(pending[0])}")
    print(f"Last:  {_describe(pending[-1])}")
    if args.dry_run:
        for message in pending:
            print("  would send " + _describe(message))
        return 0

    password = _env("CELLML_SMTP_PASSWORD")
    if password is None:
        if not sys.stdin.isatty():
            sys.exit("Set CELLML_SMTP_PASSWORD (e.g. a Gmail app password).")
        password = getpass.getpass(f"SMTP password for {options.sender}: ")
    if not args.yes:
        answer = input(f"Post {len(pending)} message(s) to {args.to}? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Cancelled.")
            return 1

    sent = 0
    try:
        with SmtpSender(args.smtp_host, args.smtp_port, options.sender, password) as smtp:
            for index, message in enumerate(pending, 1):
                outgoing = render(message, options, now=datetime.now().astimezone())
                smtp.send(outgoing, args.to)
                ledger.record(args.to, message.key, message.message_id, outgoing["Message-ID"])
                sent += 1
                print(f"[{index}/{len(pending)}] sent {_describe(message)}", flush=True)
                if index < len(pending) and args.delay > 0:
                    time.sleep(args.delay)
    except SendingLimitReached as error:
        print(f"\nStopped: the mail server reports a sending limit ({error}).")
        print("Wait (Gmail's limit resets over 24 hours) and run the same command again to resume.")
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted. Run the same command again to resume.")
        return 130
    finally:
        print(f"Sent {sent} message(s) this run; {ledger.sent_count(args.to)} recorded in total for {args.to}.")
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    from . import site

    ensure_outside_repo(args.out, "site data", args.force)
    if args.zip:
        ensure_outside_repo(args.zip, "site data zip", args.force)
    archive = _load(args)
    index = site.export_site(archive, args.out, address_style=args.address_style, title=args.title)
    threads = len({m["thread"] for m in index["messages"]})
    print(f"Wrote data for {index['count']} messages in {threads} threads to {args.out / 'data'}")
    if args.zip:
        site.zip_data(args.out, args.zip)
        print(f"Wrote {args.zip} ({args.zip.stat().st_size / 1e6:.1f} MB) for upload as a release asset")
    web_dist = PROJECT_ROOT / "web" / "dist"
    if args.with_app:
        if not (web_dist / "index.html").exists():
            sys.exit(f"The web app is not built: run 'npm install' and 'npm run build' in {web_dist.parent}")
        site.copy_web_app(web_dist, args.out)
        print(f"Copied the web app; preview with: uv run python -m http.server -d {args.out}")
    return 0


def cmd_api_probe(args: argparse.Namespace) -> int:
    from . import api

    if not args.sender:
        sys.exit("--sender (or $CELLML_SMTP_USER) is required: use the Google account you sign in with")
    message = api.build_probe_message(args.sender, args.to, date=args.date)
    raw = message.as_bytes()
    print(f"Probe message for {args.to}:\n")
    print(raw.decode("utf-8"))
    if args.dry_run:
        return 0

    if args.client_secrets is None:
        sys.exit("--client-secrets (or $CELLML_OAUTH_CLIENT) is required")
    for path, what in ((args.client_secrets, "OAuth client file"), (args.token, "OAuth token cache")):
        ensure_outside_repo(path, what)
    if not args.client_secrets.exists():
        sys.exit(f"OAuth client file not found: {args.client_secrets}")
    if not args.yes:
        answer = input(f"Import this message into {args.to} with the Groups Migration API? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 1

    from google.auth.transport.requests import AuthorizedSession

    credentials = api.load_credentials(args.client_secrets, args.token)
    result = api.insert_message(AuthorizedSession(credentials), args.to, raw)
    print(f"HTTP {result.http_status}")
    print(result.body.strip())
    print()
    print(api.explain(result))
    return 0 if result.ok else 1


# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cellml-discussion-migrate",
        description="Migrate the cellml-discussion mailing list archive into a Google Group.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="summarise the archive")
    _add_archive_args(scan)
    scan.add_argument("--list", action="store_true", help="list every message in posting order")
    scan.set_defaults(func=cmd_scan)

    export = sub.add_parser("export", help="write the messages as .eml files for inspection")
    _add_archive_args(export)
    _add_selection_args(export)
    _add_render_args(export, sender_required=False)
    export.add_argument("--out", type=Path, required=True, help="output directory (outside the repo)")
    export.add_argument("--force", action="store_true", help="allow --out inside the repository")
    export.set_defaults(func=cmd_export)

    state_default = _env("CELLML_STATE")
    state_help = "send ledger file, kept outside the repo (default: $CELLML_STATE)"

    status = sub.add_parser("status", help="show how far the migration has got")
    _add_archive_args(status)
    status.add_argument("--to", default=_env("CELLML_GROUP"), required=_env("CELLML_GROUP") is None)
    status.add_argument("--state", type=Path, default=state_default, required=state_default is None, help=state_help)
    status.set_defaults(func=cmd_status)

    send = sub.add_parser("send", help="post messages to the Google Group over SMTP")
    _add_archive_args(send)
    _add_selection_args(send)
    _add_render_args(send, sender_required=True)
    send.add_argument("--state", type=Path, default=state_default, required=state_default is None, help=state_help)
    send.add_argument("--smtp-host", default=_env("CELLML_SMTP_HOST") or GMAIL_HOST)
    send.add_argument("--smtp-port", type=int, default=int(_env("CELLML_SMTP_PORT") or 587))
    send.add_argument(
        "--delay",
        type=float,
        default=20.0,
        help="seconds to wait between messages (default: %(default)s)",
    )
    send.add_argument("--dry-run", action="store_true", help="show what would be sent, send nothing")
    send.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    send.add_argument("--force", action="store_true", help="allow --state inside the repository")
    send.set_defaults(func=cmd_send)

    site_parser = sub.add_parser(
        "site",
        help="export the archive as data for the static web archive",
        description="Write the data files read by the web app in web/ (and optionally a zip "
        "of them for the GitHub Pages workflow, and/or a copy of the built app for local viewing).",
    )
    _add_archive_args(site_parser)
    site_parser.add_argument("--out", type=Path, required=True,
                             help="output directory, outside the repo (data is written to OUT/data)")
    site_parser.add_argument("--zip", type=Path,
                             help="also write the data as a zip, e.g. ../site-data.zip, to upload "
                             "to the 'site-data' GitHub release")
    site_parser.add_argument("--with-app", action="store_true",
                             help="also copy the built web app (web/dist) into OUT for local viewing")
    site_parser.add_argument("--address-style", choices=ADDRESS_STYLES, default="obfuscated",
                             help="how author addresses appear; addresses in message bodies are "
                             "obfuscated unless this is 'full' (default: %(default)s)")
    site_parser.add_argument("--title", default="cellml-discussion archive", help="site title")
    site_parser.add_argument("--force", action="store_true", help="allow output inside the repository")
    site_parser.set_defaults(func=cmd_site)

    probe = sub.add_parser(
        "api-probe",
        help="test whether the Groups Migration API can import into the group",
        description="Import one clearly labelled test message into the group with the "
        "Google Groups Migration API, and report what the API says.",
    )
    probe.add_argument("--to", default=_env("CELLML_GROUP"), required=_env("CELLML_GROUP") is None,
                       help="Google Group address (default: $CELLML_GROUP)")
    probe.add_argument("--sender", default=_env("CELLML_SMTP_USER"),
                       help="From address of the probe message (default: $CELLML_SMTP_USER)")
    client_default = _env("CELLML_OAUTH_CLIENT")
    probe.add_argument("--client-secrets", type=Path, default=client_default,
                       help="OAuth 'Desktop app' client JSON from Google Cloud, kept outside "
                       "the repo (default: $CELLML_OAUTH_CLIENT)")
    token_default = _env("CELLML_OAUTH_TOKEN")
    probe.add_argument("--token", type=Path,
                       default=Path(token_default) if token_default else Path.home() / ".cellml-discussion-migration" / "token.json",
                       help="where to cache the OAuth token (default: $CELLML_OAUTH_TOKEN or "
                       "~/.cellml-discussion-migration/token.json)")
    from .api import PROBE_DATE
    probe.add_argument("--date", default=PROBE_DATE,
                       help="Date header for the probe message, to see whether Groups shows it "
                       "(default: '%(default)s')")
    probe.add_argument("--dry-run", action="store_true", help="print the probe message only")
    probe.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    probe.set_defaults(func=cmd_api_probe)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
