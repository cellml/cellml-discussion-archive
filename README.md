# cellml-discussion-migration

Tools for keeping the archive of the **cellml-discussion** mailing list
readable now that the list itself is retired. They offer two ways to do that:

1. **A static web archive** ([below](#web-archive)). A Vue app lets you browse
   the archive by month and by thread, link to individual messages, and search
   them. GitHub Actions publish it to GitHub Pages. Each message keeps its
   original author and date.
2. **Migration to a Google Group** ([further down](#migrating-to-a-google-group)).
   The tool posts each archived message to a group by email, in date order. It
   keeps a record of what has been sent, so that a migration can be stopped
   and resumed without posting anything twice.

Both use the same command line tool, `cellml-discussion-migrate`. It reads
the archive and normalises its messages.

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

> **The archive, and anything generated from it (site data, exported
> messages, the send ledger), must never be committed to this repository.**
> Keep them next to it, not inside it. The tool refuses to write any of them
> inside the repository, and `.gitignore` excludes the usual locations as a
> safety net.

The recommended layout:

```
cellml-discussion/
├── cellml-discussion_archives/        # the list archive (input)
├── cellml-discussion-migration/       # this repository
├── site-build/                        # web archive data (+ app with --with-app)
├── site-data.zip                      # the same data, zipped for GitHub Pages
├── migration-export/                  # .eml files for review (optional)
└── migration-state/
    └── sent-ledger.jsonl              # record of what has been posted
```

## Installation

```powershell
cd cellml-discussion-migration
uv sync
uv run cellml-discussion-migrate --help
```

`uv run` runs the tool in the project's environment. Every command below
starts with `uv run`.

## Web archive

The `site` command exports the archive as data files (an index of messages
and threads, one file per message, attachments, and a full-text search
index). The app in [`web/`](web/) displays them:

- **Home:** a year-by-month calendar of message counts.
- **Month pages:** the month's threads, or its messages in date order.
- **Thread pages:** the full reply tree. Long threads open collapsed.
- **Permalinks:** `#/message/<id>` links to one message, which opens within
  its thread.
- **Search:** searches subjects and authors, and optionally the full text of
  every message.

What the site publishes:

- **Addresses:** obfuscated (`user at example.org`, as in the original public
  Pipermail archive), in headers and message bodies alike. Change this with
  `--address-style`.
- **Headers:** delivery and authentication headers are not exported.
- **Footers:** the list's footer is removed from message bodies.
- **Bodies:** shown as plain text. HTML-only messages are converted to text.
- **Attachments:** files from the raw messages are kept. Any type a browser
  could run (`.html`, `.svg`, `.js`, and so on) is renamed with a `.txt`
  extension.

### Viewing it locally

You need [Node.js](https://nodejs.org/) 20.19 or later (22 recommended) as
well as uv.

```powershell
# 1. Build the web app (once, and again after changes to web/)
cd web
npm install
npm run build
cd ..

# 2. Export the data, and copy the built app next to it
uv run cellml-discussion-migrate site --archive ..\cellml-discussion_archives --out ..\site-build --with-app

# 3. Serve it, then open http://localhost:8000/
uv run python -m http.server -d ..\site-build
```

The site has to be served over HTTP: opening `index.html` directly from disk
doesn't work, because browsers block the data requests.

To work on the app with live reloading, export the data (step 2, without
`--with-app`), then run the Vite dev server against it:

```powershell
cd web
$env:SITE_DATA_DIR = "..\..\site-build"   # the directory that contains data/
npm run dev
```

### Publishing the web archive

The workflow [`.github/workflows/pages.yml`](.github/workflows/pages.yml)
builds the app and deploys it to GitHub Pages. The archive data is never
committed to the repository, so the workflow fetches it from a **release
asset**: a file `site-data.zip` attached to a release tagged `site-data`.

Release assets are not part of the git history, but on a public repository
anyone can download them. The zip holds exactly what the public site serves
(the processed data, not the raw archive), so it reveals nothing extra.

One-time setup, after pushing the repository to GitHub:

1. On GitHub, go to **Settings → Pages**, and under **Build and deployment**,
   set **Source** to **GitHub Actions**.
2. Create the data zip:

   ```powershell
   uv run cellml-discussion-migrate site --archive ..\cellml-discussion_archives --out ..\site-build --zip ..\site-data.zip
   ```

3. Create a release tagged `site-data` and attach `site-data.zip` to it. You
   can do this on GitHub (**Releases → Draft a new release**: create the tag
   `site-data`, attach the file, and publish), or with the
   [GitHub CLI](https://cli.github.com/):

   ```powershell
   gh release create site-data ..\site-data.zip --title "Archive site data" --notes "Data for the GitHub Pages archive site" --latest=false
   ```

   Publishing the release triggers the deployment. The site then appears at
   `https://<owner>.github.io/<repository>/`.

To update the data later, regenerate the zip and replace the asset (for
example, with `gh release upload site-data ..\site-data.zip --clobber`). Then
run the workflow by hand from **Actions → Deploy archive site → Run
workflow**, because replacing an asset doesn't trigger it. Changes to `web/`
on `main` redeploy the site automatically.

The workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs the
Python tests, and the web app's tests and build, on every push and pull
request.

## Migrating to a Google Group

### How the migration works, and its limitations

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

### Requirements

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

### Usage

#### Settings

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

#### 1. Check the archive

```powershell
uv run cellml-discussion-migrate scan
uv run cellml-discussion-migrate scan --list    # every message, in posting order
```

This shows the number of messages, the formats, a count per year, and any
duplicates that will be skipped.

#### 2. Review what will be posted

`export` writes the emails that would be sent as `.eml` files. You can open
them in a mail client or a text editor. Nothing is sent.

```powershell
uv run cellml-discussion-migrate export --out ..\migration-export --only cellml-discussion_2007-03
```

`--only` takes message keys or whole month folders. Leave it out to export
everything.

#### 3. Try it on a test group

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

#### 4. Run the full migration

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

#### Rendering options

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

### Testing the Groups Migration API

For consumer `@googlegroups.com` groups the probe fails with "User does not
belong to any customer", as described [above](#how-the-migration-works-and-its-limitations).
It is still useful if the group is moved to a Google Workspace domain.

`api-probe` imports one clearly labelled test message into the group using
the Groups Migration API, then reports Google's response. If the import
works, the API would be a better way to migrate:

- messages could keep their original authors and dates
- members are not emailed
- the API allows far more messages per day than Gmail does

#### One-time setup in Google Cloud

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

#### Running the probe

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

### The send ledger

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

cd web
npm install
npm test
npm run build
```

The Python code is in `src/cellml_discussion_migration/`:

- `archive.py`: reads and normalises both archive formats
- `site.py`: exports the data for the web archive
- `transform.py`: builds the email posted for each archived message
- `ledger.py`: the resumable send record
- `sender.py`: the SMTP connection
- `api.py`: the Groups Migration API client used by `api-probe`
- `cli.py`: the command line interface

The web app is in `web/`: a Vue 3 single-page app built with Vite.
`src/data.js` loads the exported data, `src/views/` holds the pages, and
`tests/` holds Node tests for the app's logic.

The tests use small, made-up messages in `tests/conftest.py`. Do not add real
messages from the list archive to the tests or anywhere else in the
repository.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
