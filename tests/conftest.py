"""Synthetic archive fixtures.

These imitate the two formats found in the real archive. Real list messages
must never be copied into this repository, so keep these made up.
"""

from pathlib import Path

import pytest

PIPERMAIL_ROOT = """\
From alice at example.org  Mon Mar 12 09:00:00 2007
From: alice at example.org (Alice Example)
Date: Mon Mar 12 09:00:00 2007
Subject: [cellml-discussion] Units question
Message-ID: <root@example.org>

Hello list,

What units should I use?

Alice.
"""

PIPERMAIL_REPLY = """\
From bob at example.net  Mon Mar 12 12:45:26 2007
From: bob at example.net (Bob Example)
Date: Mon, 12 Mar 2007 12:45:26 +1300
Subject: [cellml-discussion] Units question
In-Reply-To: <root@example.org>
References: <root@example.org>
Message-ID: <reply@example.net>

Alice Example wrote:
> What units should I use?
SI units.

-------------- next part --------------
An HTML attachment was scrubbed...
URL: http://www.cellml.org/pipermail/cellml-discussion/attachments/x.htm
"""

RAW_ALTERNATIVE = """\
Return-Path: <carol@example.com>
Received: from mx.example.com by list.example.org; Tue, 5 May 2026 10:00:00 +1200
DKIM-Signature: v=1; a=rsa-sha256; d=example.com; b=abc
From: Carol Example <carol@example.com>
To: cellml-discussion@cellml.org
Subject: Re: [cellml-discussion] =?UTF-8?Q?Caf=C3=A9_meeting?=
Date: Tue, 5 May 2026 10:00:00 +1200
Message-ID: <raw1@example.com>
In-Reply-To: <reply@example.net>
References: <root@example.org> <reply@example.net>
MIME-Version: 1.0
Content-Type: multipart/alternative; boundary="BOUNDARY"

--BOUNDARY
Content-Type: text/plain; charset="UTF-8"
Content-Transfer-Encoding: quoted-printable

See you at the caf=C3=A9.
--BOUNDARY
Content-Type: text/html; charset="UTF-8"
Content-Transfer-Encoding: quoted-printable

<html><head></head><body><p>See you at the caf=C3=A9.</p></body></html>
--BOUNDARY--
"""

RAW_DUPLICATE_OF_ROOT = PIPERMAIL_ROOT.replace("What units", "Duplicate copy: what units")


def write_archive(root: Path, files: dict[str, str]) -> Path:
    for key, content in files.items():
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
    return root


@pytest.fixture
def archive_dir(tmp_path: Path) -> Path:
    return write_archive(
        tmp_path / "archive",
        {
            # Deliberately out of order on disk to check sorting.
            "cellml-discussion_2026-05/1": RAW_ALTERNATIVE,
            "cellml-discussion_2007-03/2": PIPERMAIL_REPLY,
            "cellml-discussion_2007-03/1": PIPERMAIL_ROOT,
            "cellml-discussion_2007-03/10": RAW_DUPLICATE_OF_ROOT,
        },
    )
