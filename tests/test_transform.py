from datetime import datetime, timezone

import pytest

from cellml_discussion_migration.archive import load_archive
from cellml_discussion_migration.transform import RenderOptions, render, rewrite_message_id

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def archive(archive_dir):
    return load_archive(archive_dir)


@pytest.fixture
def options():
    return RenderOptions(sender="migrator@example.com", to="group@googlegroups.com")


def test_pipermail_render(archive, options):
    out = render(archive.by_key("cellml-discussion_2007-03/1"), options, now=NOW)
    assert out["From"] == '"Alice Example (cellml-discussion archive)" <migrator@example.com>'
    assert out["To"] == "group@googlegroups.com"
    assert out["Subject"] == "[cellml-discussion] Units question"
    assert out["Date"] == "Tue, 01 Dec 2026 00:00:00 +0000"
    assert out["X-Original-Message-ID"] == "<root@example.org>"
    assert out["X-Archive-Source"] == "cellml-discussion_2007-03/1"
    body = out.get_content()
    assert "From:    Alice Example <alice at example.org>" in body
    assert "Date:    Mon Mar 12 09:00:00 2007" in body
    assert body.rstrip().endswith("Alice.")


def test_threading_headers_are_rewritten_consistently(archive, options):
    root = render(archive.by_key("cellml-discussion_2007-03/1"), options)
    reply = render(archive.by_key("cellml-discussion_2007-03/2"), options)
    raw = render(archive.by_key("cellml-discussion_2026-05/1"), options)
    assert reply["In-Reply-To"] == root["Message-ID"]
    assert reply["References"] == root["Message-ID"]
    assert raw["In-Reply-To"] == reply["Message-ID"]
    assert raw["References"].split() == [root["Message-ID"], reply["Message-ID"]]
    assert root["Message-ID"].endswith("@example.com>")


def test_salt_changes_message_ids(options):
    salted = RenderOptions(sender=options.sender, to=options.to, message_id_salt="run2")
    assert rewrite_message_id("<a@b>", options) != rewrite_message_id("<a@b>", salted)
    assert rewrite_message_id("<a@b>", options) == rewrite_message_id("<a@b>", options)


def test_raw_render_strips_transport_headers_and_keeps_mime(archive, options):
    out = render(archive.by_key("cellml-discussion_2026-05/1"), options)
    for header in ("Received", "DKIM-Signature", "Return-Path"):
        assert header not in out
    assert out.get_content_type() == "multipart/alternative"
    plain = out.get_body(("plain",)).get_content()
    html = out.get_body(("html",)).get_content()
    assert "Carol Example <carol at example.com>" in plain
    assert "See you at the café." in plain
    assert "Carol Example &lt;carol at example.com&gt;" in html
    assert html.index("<body>") < html.index("Archived message") < html.index("<p>See you")
    assert out["Subject"] == "Re: [cellml-discussion] Café meeting"
    # The whole message must serialise for SMTP.
    out.as_bytes()


@pytest.mark.parametrize(
    "style, expected",
    [
        ("obfuscated", "Bob Example <bob at example.net>"),
        ("full", "Bob Example <bob@example.net>"),
        ("none", "From:    Bob Example\n"),
    ],
)
def test_address_styles(archive, style, expected):
    opts = RenderOptions(sender="m@example.com", to="g@example.com", address_style=style)
    body = render(archive.by_key("cellml-discussion_2007-03/2"), opts).get_content()
    assert expected in body


def test_optional_behaviours(archive):
    opts = RenderOptions(
        sender="m@example.com",
        to="g@example.com",
        original_date=True,
        strip_subject_prefix=True,
        from_name_template="{name}",
    )
    out = render(archive.by_key("cellml-discussion_2007-03/2"), opts)
    assert out["Subject"] == "Units question"
    assert out["Date"] == "Mon, 12 Mar 2007 12:45:26 +1300"
    assert out["From"] == "Bob Example <m@example.com>"


def test_invalid_options():
    with pytest.raises(ValueError):
        RenderOptions(sender="not-an-address", to="g@example.com")
    with pytest.raises(ValueError):
        RenderOptions(sender="m@example.com", to="g@example.com", address_style="bogus")
