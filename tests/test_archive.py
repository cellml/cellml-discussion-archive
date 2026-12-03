from datetime import datetime, timezone

from cellml_discussion_migration.archive import (
    deobfuscate,
    load_archive,
    obfuscate,
    parse_message_ids,
)


def test_load_sorts_and_deduplicates(archive_dir):
    archive = load_archive(archive_dir)
    assert [m.key for m in archive.messages] == [
        "cellml-discussion_2007-03/1",
        "cellml-discussion_2007-03/2",
        "cellml-discussion_2026-05/1",
    ]
    assert len(archive.duplicates) == 1
    duplicate, original = archive.duplicates[0]
    assert duplicate.key == "cellml-discussion_2007-03/10"
    assert original.key == "cellml-discussion_2007-03/1"


def test_pipermail_message(archive_dir):
    root = load_archive(archive_dir).by_key("cellml-discussion_2007-03/1")
    assert root.kind == "pipermail"
    assert root.from_name == "Alice Example"
    assert root.from_address == "alice@example.org"
    assert root.message_id == "<root@example.org>"
    assert root.subject == "[cellml-discussion] Units question"
    # asctime date without a zone is interpreted in Auckland time (NZDT, +13).
    assert root.date == datetime(2007, 3, 11, 20, 0, tzinfo=timezone.utc)


def test_pipermail_reply_headers(archive_dir):
    reply = load_archive(archive_dir).by_key("cellml-discussion_2007-03/2")
    assert reply.in_reply_to == ["<root@example.org>"]
    assert reply.references == ["<root@example.org>"]


def test_raw_message(archive_dir):
    raw = load_archive(archive_dir).by_key("cellml-discussion_2026-05/1")
    assert raw.kind == "raw"
    assert raw.from_name == "Carol Example"
    assert raw.from_address == "carol@example.com"
    assert raw.subject == "Re: [cellml-discussion] Café meeting"
    assert raw.references == ["<root@example.org>", "<reply@example.net>"]


def test_address_helpers():
    assert deobfuscate("a.b at example.org") == "a.b@example.org"
    assert obfuscate("a.b@example.org") == "a.b at example.org"
    assert parse_message_ids("<a@x> junk <b@y>") == ["<a@x>", "<b@y>"]
    assert parse_message_ids(None) == []
