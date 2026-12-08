"""Command line interface: ``cellml-discussion-migrate``."""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

from . import __version__
from .archive import DEFAULT_ARCHIVE_TZ, Archive, ArchivedMessage, load_archive
from .site import ADDRESS_STYLES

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


def _load(args: argparse.Namespace) -> Archive:
    try:
        return load_archive(args.archive, args.archive_timezone)
    except FileNotFoundError as error:
        sys.exit(str(error))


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


# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cellml-discussion-migrate",
        description="Export the cellml-discussion mailing list archive for the static web archive.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="summarise the archive")
    _add_archive_args(scan)
    scan.add_argument("--list", action="store_true", help="list every message in date order")
    scan.set_defaults(func=cmd_scan)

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

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
