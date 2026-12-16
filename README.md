# cellml-discussion-migration

The **cellml-discussion** mailing list is moving from
`cellml-discussion@cellml.org` to `cellml-discussion@googlegroups.com`. This
repository keeps the list's archive from before the move available, as a
static web archive. A Vue app lets you browse the archive by month and by
thread, link to individual messages, and search them. GitHub Actions publish
it to GitHub Pages. Each message keeps its original author and date.

> **History: why the repository has this name.** This project began as a
> tool to copy the old archive into the new Google Group. That didn't work
> out well: Google's Groups Migration API doesn't support consumer
> `@googlegroups.com` groups (it answered "User does not belong to any
> customer"), so the only option was re-posting every message by email from
> one account. That loses
> the original authors and dates and is slow because of Gmail's sending
> limits. We decided on the static web archive instead, and in December 2026
> removed the migration code (the `export`, `send`, `status` and `api-probe`
> commands). It is still in the git history: see commit `9d8979c` and
> earlier if you ever need it.

The command line tool, `cellml-discussion-migrate`, reads the archive,
normalises its messages, and exports them as data for the web app.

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

> **The archive, and anything generated from it (such as the site data),
> must never be committed to this repository.**
> Keep them next to it, not inside it. The tool refuses to write any of them
> inside the repository, and `.gitignore` excludes the usual locations as a
> safety net.

The recommended layout:

```
cellml-discussion/
├── cellml-discussion_archives/        # the list archive (input)
├── cellml-discussion-migration/       # this repository
├── site-build/                        # web archive data (+ app with --with-app)
└── site-data.zip                      # the same data, zipped for GitHub Pages
```

## Installation

```powershell
cd cellml-discussion-migration
uv sync
uv run cellml-discussion-migrate --help
```

`uv run` runs the tool in the project's environment. Every command below
starts with `uv run`.

To check the archive before exporting it:

```powershell
uv run cellml-discussion-migrate scan --archive ..\cellml-discussion_archives
uv run cellml-discussion-migrate scan --archive ..\cellml-discussion_archives --list   # every message
```

This shows the number of messages, the formats, a count per year, and any
duplicates, which are skipped. You can set `$env:CELLML_ARCHIVE` instead of
passing `--archive` each time.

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

### Usage statistics

The published site counts its usage with
[GoatCounter](https://www.goatcounter.com/). It uses no cookies and collects
no personal data, so it needs no consent banner. The site's footer tells
visitors about it. Sign in to the dashboard at
<https://cellml-discussion.goatcounter.com> to see the statistics.

- **Page views:** the app uses hash routing (`#/thread/<id>`), which
  GoatCounter ignores, so the router in
  [`web/src/router.js`](web/src/router.js) sends each page view itself, for
  example as `/#/thread/<id>`. Query strings are left out, so every search
  counts as a view of `/#/search`.
- **Search terms:** each new search is recorded as an *event* named
  `search: <terms>`. The terms are lowercased, repeated spaces are reduced
  to one, and the result is cut to 100 characters, so the same search is
  counted together. Turning full-text search on or off for the same terms
  doesn't count it again.
- **Not counted:** visits from `localhost` (`npm run dev`, or a local
  `http.server`) are ignored by GoatCounter, so local testing doesn't
  affect the numbers. Visitors with ad-blockers are often not counted
  either, so the figures are a lower bound.

The GoatCounter script is loaded in [`web/index.html`](web/index.html). To
use a different GoatCounter site, change the code in its
`data-goatcounter` URL. To turn the statistics off, remove that script tag
and the footer note in [`web/src/App.vue`](web/src/App.vue). The router
then sends nothing, because it only counts once the script is loaded.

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
- `cli.py`: the command line interface

The web app is in `web/`: a Vue 3 single-page app built with Vite.
`src/data.js` loads the exported data, `src/views/` holds the pages, and
`tests/` holds Node tests for the app's logic.

The tests use small, made-up messages in `tests/conftest.py`. Do not add real
messages from the list archive to the tests or anywhere else in the
repository.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
