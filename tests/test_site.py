import json
import zipfile

import pytest

from cellml_discussion_migration import cli
from cellml_discussion_migration.archive import load_archive
from cellml_discussion_migration.site import (
    author_display,
    clean_subject,
    export_site,
    html_to_text,
    normalise_subject,
    obfuscate_text,
    zip_data,
)
from conftest import PIPERMAIL_ROOT, write_archive

RAW_WITH_ATTACHMENT = """\
From: Dan Example <dan@example.com>
Subject: Re: [cellml-discussion] Units question
Date: Fri, 16 Mar 2007 09:00:00 +1300
Message-ID: <att@example.com>
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="B"

--B
Content-Type: text/plain; charset="us-ascii"

Model attached. Mail me at dan@example.com.

_______________________________________________
cellml-discussion mailing list
cellml-discussion@cellml.org
http://www.cellml.org/mailman/listinfo/cellml-discussion
--B
Content-Type: text/html; name="evil.html"
Content-Disposition: attachment; filename="../evil.html"

<script>alert(1)</script>
--B
Content-Type: application/octet-stream; name="model.cellml"
Content-Disposition: attachment; filename="model.cellml"
Content-Transfer-Encoding: base64

PG1vZGVsLz4=
--B--
"""


@pytest.fixture
def site_archive(archive_dir):
    write_archive(archive_dir, {"cellml-discussion_2007-03/3": RAW_WITH_ATTACHMENT})
    return load_archive(archive_dir)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_export_index_and_threads(site_archive, tmp_path):
    out = tmp_path / "site"
    export_site(site_archive, out)
    index = read(out / "data" / "index.json")
    by_id = {m["id"]: m for m in index["messages"]}
    assert index["count"] == 4
    assert list(by_id) == ["2007-03-1", "2007-03-2", "2007-03-3", "2026-05-1"]
    # Header threading: reply -> root; raw 2026 message replies to the reply.
    assert by_id["2007-03-2"]["parent"] == "2007-03-1"
    assert by_id["2026-05-1"]["parent"] == "2007-03-2"
    # No threading headers, but "Re:" + same subject shortly after: joins the thread.
    assert by_id["2007-03-3"]["parent"] == "2007-03-2"
    assert {m["thread"] for m in index["messages"]} == {"2007-03-1"}
    assert by_id["2007-03-1"]["subject"] == "Units question"
    assert by_id["2007-03-1"]["date"] == "2007-03-11T20:00:00+00:00"


def test_export_message_detail(site_archive, tmp_path):
    out = tmp_path / "site"
    export_site(site_archive, out)
    root = read(out / "data" / "messages" / "2007-03-1.json")
    assert root["author"] == "Alice Example <alice at example.org>"
    assert root["dateText"] == "Mon Mar 12 09:00:00 2007"
    assert "What units should I use?" in root["body"]

    raw = read(out / "data" / "messages" / "2007-03-3.json")
    assert "dan at example.com" in raw["body"]
    assert "dan@example.com" not in raw["body"]
    assert "mailing list" not in raw["body"]  # Mailman footer removed
    names = [a["name"] for a in raw["attachments"]]
    assert names == ["evil.html.txt", "model.cellml"]
    model = out / raw["attachments"][1]["path"]
    assert model.read_bytes() == b"<model/>"
    assert model.parent.name == "2007-03-3"


def test_search_index(site_archive, tmp_path):
    out = tmp_path / "site"
    export_site(site_archive, out)
    rows = dict(read(out / "data" / "search.json"))
    assert "what units should i use?" in rows["2007-03-1"]


def test_full_address_style(site_archive, tmp_path):
    out = tmp_path / "site"
    export_site(site_archive, out, address_style="full")
    raw = read(out / "data" / "messages" / "2007-03-3.json")
    assert raw["author"] == "Dan Example <dan@example.com>"
    assert "dan@example.com" in raw["body"]


def test_zip(site_archive, tmp_path):
    out = tmp_path / "site"
    export_site(site_archive, out)
    zip_data(out, tmp_path / "site-data.zip")
    with zipfile.ZipFile(tmp_path / "site-data.zip") as z:
        names = z.namelist()
    assert "data/index.json" in names
    assert all(n.startswith("data/") for n in names)


def test_site_command_refuses_repo_output(archive_dir):
    with pytest.raises(SystemExit):
        cli.main(["site", "--archive", str(archive_dir), "--out", str(cli.PROJECT_ROOT / "site")])


@pytest.mark.parametrize(
    "style, expected",
    [
        ("obfuscated", "Bob Example <bob at example.net>"),
        ("full", "Bob Example <bob@example.net>"),
        ("none", "Bob Example"),
    ],
)
def test_author_display(archive_dir, style, expected):
    assert author_display(load_archive(archive_dir).by_key("cellml-discussion_2007-03/2"), style) == expected


def test_helpers():
    assert clean_subject("Re: [cellml-discussion]  Units") == "Re: Units"
    assert normalise_subject("RE: Re: [cellml-discussion] Units") == "units"
    assert normalise_subject("Re: [cellml-discussion] Re: Units") == "units"
    assert obfuscate_text("a.b+c@mail.example.org said") == "a.b+c at mail.example.org said"
    assert html_to_text("<html><head><style>x</style></head><body><p>Hi</p><p>there &amp; you</p></body></html>") == "Hi\n\nthere & you\n"


def test_pipermail_message_without_newline(tmp_path):
    root = write_archive(tmp_path / "a", {"cellml-discussion_2004-02/1": PIPERMAIL_ROOT.rstrip("\n")})
    export_site(load_archive(root), tmp_path / "site")
    assert read(tmp_path / "site" / "data" / "messages" / "2004-02-1.json")["body"].endswith("Alice.\n")
