# cellml-discussion-migration

A command line tool that migrates the archive of the **cellml-discussion**
mailing list into a Google Group, so that the list's history can be read and
searched alongside new discussions.

The tool reads the archive, puts the messages in chronological order, turns
each one into an email that records who originally wrote it and when, and
posts them to the group one by one. It keeps a record of what has been sent,
so a migration can be stopped and resumed (for example when Gmail's daily
sending limit is reached) without posting anything twice.

## How the migration works, and its limitations

Google's [Groups Migration API](https://developers.google.com/workspace/admin/groups-migration)
imports messages straight into a group's archive, but it **does not work with
consumer groups** (`@googlegroups.com` groups created at groups.google.com).
Its documentation doesn't say so, and its examples even use
`@googlegroups.com` addresses. In practice, though, the API looks the group up
in the caller's Google Workspace directory. When the
[`api-probe` command](#testing-the-groups-migration-api) was run as the owner
of a consumer group, from a personal Google account, the API returned
`404 Not Found`, with the reasons "User does not belong to any customer" and
"Unable to lookup group". (In Google's terms, a "customer" is a Workspace
organisation.)

The tool therefore posts messages to the group by email (SMTP), which works
for any group. As a result:

- **Every message is posted from one account** (yours). The original author is
  shown in the sender's display name, for example
  `Andrew Miller (cellml-discussion archive) <you@gmail.com>`, and in a banner
  at the top of each message:

  ```
  ------------------------------------------------------------------------
  Archived message from the cellml-discussion mailing list
  From:    Andrew Miller <ak.miller at auckland.ac.nz>
  Date:    Mon, 12 Mar 2007 12:45:26 +1300
  Message: <45F49496.5040008@auckland.ac.nz>
  ------------------------------------------------------------------------
  ```

- **The group shows each message with the date it was posted**, not its
  original date. The original date is in the banner. The `--original-date`
  option also sets the original date in the `Date` header, but Google may
  ignore it. Try it in a test group first.
- **Threads are kept together.** Each message gets a new `Message-ID`, and
  `In-Reply-To`/`References` are rewritten to match. Messages are posted
  oldest first, so a reply always comes after the message it answers.
- **Content is kept as it was archived.** For messages stored as full raw
  email, the HTML versions and attachments are kept. Only the delivery and
  signature headers (`Received`, `DKIM-Signature`, and so on) are removed. The
  older Pipermail exports have no attachments: Mailman replaced them with a
  note at archive time, and that note is posted unchanged.
- Messages that appear in the archive twice (same `Message-ID`) are posted
  only once.

## The archive

The archive is a directory of month folders, each holding one message per
file:

```
cellml-discussion_archives/
├── cellml-discussion_2004-02/
│   └── 1
├── cellml-discussion_2007-03/
│   ├── 1
│   ├── 2
│   └── ...
└── ...
```

There are two formats, and the tool reads both automatically:

- **Pipermail** (mostly 2004–2013): Mailman 2 text exports. They start with an
  mbox `From ` line, have only a few headers, and show addresses as
  `user at example.org`.
- **Raw** (mostly 2013 onward): complete messages as they were delivered.

Each message is identified by its path within the archive, for example
`cellml-discussion_2007-03/5`. This is called the message's *key*.

> **The archive, exported messages and the send ledger must never be
> committed to this repository.** Keep them next to it, not inside it. The
> tool refuses to write exports or the ledger inside the repository, and
> `.gitignore` excludes the usual locations as a safety net.

The recommended layout:

```
cellml-discussion/
├── cellml-discussion_archives/        # the list archive (input)
├── cellml-discussion-migration/       # this repository
├── migration-export/                  # .eml files for review (optional)
└── migration-state/
    └── sent-ledger.jsonl              # record of what has been posted
```

## Requirements

- [uv](https://docs.astral.sh/uv/). It installs the right Python version and
  the dependencies for you.
- A Google account that can post to the group:
  - It must be a member (or owner/manager) of the group, and its posts must not
    be held for moderation. Check **Group settings → Posting policies**.
  - It needs an [app password](https://myaccount.google.com/apppasswords), so
    that the tool can send mail through Gmail's SMTP server. App passwords
    require 2-Step Verification. Your normal Google password will not work.

Recommended group settings during a migration:

- Set every member's subscription (including your own) to **No email**. Each
  posted message would otherwise be emailed to every member.
- Turn off any subject prefix the group adds, or use `--strip-subject-prefix`
  so that subjects don't get two tags.

## Installation

```powershell
cd cellml-discussion-migration
uv sync
uv run cellml-discussion-migrate --help
```

`uv run` runs the tool in the project's environment. Every command below
starts with `uv run`.

## Usage

### Settings

Each command takes options, but it is easier to set the values you always use
as environment variables. In PowerShell:

```powershell
$env:CELLML_ARCHIVE    = "..\cellml-discussion_archives"
$env:CELLML_GROUP      = "cellml-discussion-archive-testing@googlegroups.com"
$env:CELLML_STATE      = "..\migration-state\sent-ledger.jsonl"
$env:CELLML_SMTP_USER  = "you@gmail.com"
$env:CELLML_SMTP_PASSWORD = "abcd efgh ijkl mnop"   # the app password
```

In bash, use `export CELLML_ARCHIVE=../cellml-discussion_archives` and so on.

| Variable               | Option        | Meaning                                       |
| ---------------------- | ------------- | --------------------------------------------- |
| `CELLML_ARCHIVE`       | `--archive`   | Archive directory                             |
| `CELLML_GROUP`         | `--to`        | Google Group address to post to               |
| `CELLML_STATE`         | `--state`     | Send ledger file                              |
| `CELLML_SMTP_USER`     | `--sender`    | Account that sends the messages               |
| `CELLML_SMTP_PASSWORD` | (prompted)    | SMTP password; you are asked if it is not set |
| `CELLML_SMTP_HOST`     | `--smtp-host` | Defaults to `smtp.gmail.com`                  |
| `CELLML_SMTP_PORT`     | `--smtp-port` | Defaults to `587` (STARTTLS); `465` uses SSL  |

### 1. Check the archive

```powershell
uv run cellml-discussion-migrate scan
uv run cellml-discussion-migrate scan --list    # every message, in posting order
```

This shows the number of messages, the formats, a count per year, and any
duplicates that will be skipped.

### 2. Review what will be posted

`export` writes the emails that would be sent as `.eml` files. You can open
them in a mail client or a text editor. Nothing is sent.

```powershell
uv run cellml-discussion-migrate export --out ..\migration-export --only cellml-discussion_2007-03
```

`--only` takes message keys or whole month folders. Leave it out to export
everything.

### 3. Try it on a test group

Post a few messages to a test group and check how they look in the Google
Groups web interface:

```powershell
uv run cellml-discussion-migrate send --limit 10 --dry-run   # list them only
uv run cellml-discussion-migrate send --limit 10
```

`send` shows what it is about to do and asks for confirmation. Use `--yes` to
skip the question.

To post the same messages to the test group again after deleting them from it,
use a new ledger file (`--state`) and a new `--message-id-salt`. Google drops
messages whose `Message-ID` it has already seen.

### 4. Run the full migration

```powershell
uv run cellml-discussion-migrate send --limit 400
uv run cellml-discussion-migrate status
```

Run the same `send` command again each day until `status` reports nothing
remaining. Each run continues from where the previous one stopped.

**Sending limits.** A personal Gmail account can send about 500 messages a
day, and Google Groups may slow down or block an account that posts very
quickly. The tool waits 20 seconds between messages by default (`--delay`).
If Gmail reports that a limit has been reached, the tool stops, and the next
run continues from there. The archive has about 2,500 messages, so a full
migration at 400 a day takes about a week.

Pressing Ctrl+C is safe. A message is recorded in the ledger only after the
server accepts it.

### Rendering options

These options apply to both `export` and `send`.

| Option                     | Default                                | Effect |
| -------------------------- | -------------------------------------- | ------ |
| `--from-name-template`     | `{name} (cellml-discussion archive)`   | Display name of the sender; `{name}` is the original author |
| `--address-style`          | `obfuscated`                           | How the original author's address appears in the banner: `obfuscated` (`user at example.org`, as in the public Pipermail archive), `full`, or `none` |
| `--strip-subject-prefix`   | off                                    | Remove `[cellml-discussion]` from subjects |
| `--original-date`          | off                                    | Send the original `Date` header (experimental) |
| `--message-id-salt`        | empty                                  | Generate a different set of Message-IDs |
| `--message-id-domain`      | the sender's domain                    | Domain used in generated Message-IDs |
| `--archive-timezone`       | `Pacific/Auckland`                     | Timezone assumed for archive dates that have none (used only for ordering) |

Each posted message also has the headers `X-Original-Message-ID`,
`X-Original-Date` and `X-Archive-Source` (the message's key), so it can be
traced back to the archive.

## Testing the Groups Migration API

For consumer `@googlegroups.com` groups the probe fails with "User does not
belong to any customer", as described [above](#how-the-migration-works-and-its-limitations).
It is still useful if the group is moved to a Google Workspace domain.

`api-probe` imports one clearly labelled test message into the group using
the Groups Migration API, then reports Google's response. If the import
works, the API would be a better way to migrate:

- messages could keep their original authors and dates
- members are not emailed
- the API allows far more messages per day than Gmail does

### One-time setup in Google Cloud

1. Sign in to the [Google Cloud console](https://console.cloud.google.com/)
   with the Google account that owns the group, and create a project.
2. Under **APIs & Services → Library**, enable the **Groups Migration API**.
3. Under **APIs & Services → OAuth consent screen** (or **Google Auth
   Platform**), configure an **External** app in **Testing** mode, and add
   your account as a **test user**.
4. Under **Credentials**, create an **OAuth client ID** of type **Desktop
   app**, and download its JSON file. Save it **outside this repository**,
   for example `..\migration-state\oauth-client.json`. The file is a
   credential: don't commit it or share it.

### Running the probe

```powershell
# Show the probe message without sending it
uv run cellml-discussion-migrate api-probe --dry-run

# Import it (opens a browser to sign in the first time)
uv run cellml-discussion-migrate api-probe --client-secrets ..\migration-state\oauth-client.json
```

The probe uses `--to` / `$CELLML_GROUP` and `--sender` / `$CELLML_SMTP_USER`
like the other commands. You can set `$CELLML_OAUTH_CLIENT` instead of passing
`--client-secrets`. After you sign in, the token is cached in
`~/.cellml-discussion-migration/token.json` (change this with `--token` or
`$CELLML_OAUTH_TOKEN`). Sign in as the group's owner.

The probe message has an old `Date` header (12 March 2007; change it with
`--date`). If the import succeeds, check the date that Google Groups shows
for the message:

- **12 March 2007** means imported messages keep their original dates.
- **The time you ran the probe** means they don't.

The tool explains the result for you:

- **SUCCESS**: the API works for this group.
- **REFUSED (HTTP 401/403)**: the API won't import into this group. This is
  expected if it supports only Workspace groups.
- **API NOT ENABLED**: finish step 2 of the setup, then try again.

## The send ledger

The ledger (`--state`) is a JSON Lines file with one line per posted message:

```json
{"to": "cellml-discussion-archive-testing@googlegroups.com", "key": "cellml-discussion_2007-03/5", "original_message_id": "<...>", "message_id": "<...>", "sent_at": "2026-12-03T10:00:00+00:00"}
```

Entries are recorded per group address, so one ledger can track a test group
and the final group separately. Don't edit or delete it during a migration:
it is what prevents messages from being posted twice.

## Development

```powershell
uv sync
uv run pytest
```

The code is in `src/cellml_discussion_migration/`:

- `archive.py`: reads and normalises both archive formats
- `transform.py`: builds the email posted for each archived message
- `ledger.py`: the resumable send record
- `sender.py`: the SMTP connection
- `api.py`: the Groups Migration API client used by `api-probe`
- `cli.py`: the command line interface

The tests use small, made-up messages in `tests/conftest.py`. Do not add real
messages from the list archive to the tests or anywhere else in the
repository.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
