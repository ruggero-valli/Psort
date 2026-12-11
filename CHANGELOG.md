# Changelog

All notable changes. Versions follow [Semantic Versioning](https://semver.org); while the version is 0.x,
the data format may still change (the database is migrated automatically, after saving a copy).

## [Unreleased]

### Added
- **Problem reports**: every error message has a **Report this problem** link. It opens a report with the
  error, the version of Zenith, the system and the last lines of Zenith's log, to read and change, then open as
  a GitHub issue in the browser or copy into an email. Zenith sends nothing by itself. **Report a problem** and
  **Show the log file** are also in Settings. Errors in a page that no message showed now appear at the top of
  the page, with the link.
- **A log on every system**: `zenith.log` in the data folder (on Windows only, before) records the start
  (version and system), failed requests to arXiv and GitHub, failed tasks with their details, and errors in
  the pages. It is kept under 1 MB (then the previous one is kept as `zenith.log.1`).
- **The language models on a Mac's GPU**: on a Mac, Zenith runs the language models on the graphics processor
  through Core ML, with their 16-bit models (a download of about 440 MB the first time; the embeddings of the
  library and lists are computed again once). If the GPU fails, Zenith goes on with the CPU and logs why.
  Settings → Language models can keep them on the CPU (the 8-bit models).
- The copies of the database saved before an update or a restore no longer pile up in the data folder: Zenith
  deletes them after 30 days, and the Training data page shows them (number and size) with **Delete copies**.
- **Is the ranking getting better?** On the Stats page, three charts follow the ranking list by list: the
  pairs of rated papers in the right order, the share of your ★ papers in the top 5 %, 10 % or 20 % of their list,
  and how far down the last ★ paper was. Each list has a 90 % range that shows how sure its number is, and a
  line pools the last three lists. The lists are numbered 1, 2, 3 … in the order they were made, as on the
  Training data page. The tiles at the top are fewer: the ranking first (pairs in the right order, how much of
  a list you read to find every ★ paper), then your votes, time sorting, library and arXiv papers.

### Changed
- **A shorter wait for the first list**: Zenith downloads its language models in the background from the
  moment it first starts (and after an update that brings new ones), and reads a bibliography with them as soon
  as it is added, while you fill in the welcome page. The welcome page shows the progress under "Language
  models"; a list started meanwhile waits for what is left, with its progress at the top.
- A list of the latest announcement downloads fewer pages from arXiv (its RSS feed lists that announcement
  exactly).
- Lists in which you rated nothing are deleted when you make a new list and when Zenith starts; the latest
  list stays, for **Resume last list**. The database file is then compacted if more than a tenth of it is
  unused space.

### Fixed
- When arXiv turned requests away ("HTTP Error 429: Too Many Requests"), Zenith gave up after a few quick
  retries. It now waits longer between attempts (up to about six minutes in all, or as long as arXiv asks),
  says so at the top of the window, and never sends two requests at once (a bibliography import and a new list
  running together).

## [0.3.0] — 2026-12-11

### Changed
- **Faster language models**: their weights are now int8 numbers instead of floating point (release
  `models-2`). New papers are embedded about twice as fast (a day's list: ~20 s instead of ~45 s) and the
  download is smaller (about 270 MB for both models instead of 440 MB, 135 MB without SPECTER2). The ranking is
  very slightly less accurate (1–2 points on the evaluation metrics). After the update, Zenith downloads the new models once and computes the embeddings of your library
  and lists again (a few minutes, with progress, the next time you open a list or retrain).
- **New logo**: a Z of stars, brighter the higher they stand, up to the gold star at the top. It is the app
  icon and the logo in the window and the user guide; the README shows it as the Z of the name "Zenith".
- The installers name their system: `Zenith-<version>-macOS.dmg`, `Zenith-<version>-Windows.msi`,
  `Zenith-<version>-Linux-x86_64.flatpak` (0.2.0's files were renamed the same way).
- Training is much faster (767 ratings: 1 s instead of 25 s), and so is `evaluate`; it needs neither scikit-learn nor SciPy,
  which leaves the installed app about 180 MB smaller. The installers also leave out huggingface_hub and hf_xet,
  which Zenith never uses.

### Fixed
- On macOS, the vote keys 1–4 and keys that do nothing no longer make the window beep.
- Training ("Retrain now", or after new ratings) stopped with "AssertionError: missing embeddings" when the
  database held arXiv papers fetched but never shown in a list (e.g. the margin around a date range).

## [0.2.0] — 2026-12-10

### Added
- **Settings → Appearance**: light or dark pages, or as the computer is set (the default).
- User guide: **Command line** (every command and option) and **For developers** (running from the
  repository, tests, the language models, installers).
- `zenith-papers app --test` (and `--reset-test`): the window on a copy of the data.

### Changed
- **Psort is now Zenith.** The app is called Zenith; its command and Linux package are `zenith-papers`
  (`zenith` alone is a system monitor's), the Flatpak is `com.ruggerovalli.zenith-papers`, and the repository
  and user guide moved to `ruggero-valli/Zenith`. The data folder is `~/.local/share/zenith-papers` on Linux,
  `~/Library/Application Support/Zenith` on macOS, `%LOCALAPPDATA%\Zenith` on Windows; backups are `.zenith`
  files. On its first start, Zenith moves Psort's data folder to its own and renames `psort.sqlite` to
  `zenith.sqlite`; backups made by Psort (`.psort`) can still be restored. Uninstall Psort itself as usual.
- **Stats → Where did the papers you liked land?**: every listing spans the same width, from position 1 to the
  last paper you saw; papers you never reached leave no mark.
- The `.deb` files are named by Ubuntu version (`…ubuntu-22.04_amd64.deb`), which Linux Mint, Pop!_OS and
  other derivatives also go by.

### Fixed
- The window remembers the position in each list and the skipped welcome page across restarts: its server
  now keeps the same port (61209, or any free one if that is taken). The test mode (`app --test`) keeps its
  own window storage.

### Removed
- Psort in the browser: `psort serve`, `run.sh` and the browser launcher (`install-desktop.sh --browser`). The
  window is the only way to run the app; its `--test` replaces `serve --test`.

## [0.1.3] — 2026-12-10

### Changed
- Questions and messages (restore a backup, delete a list, remove an import or stars) appear in Psort's own box,
  not the browser's, which showed "JavaScript – https://127.0.0.1:…" as its title. In questions that delete or
  replace data, the focus starts on Cancel.

## [0.1.2] — 2026-12-10

### Added
- A **Home** link in the top bar of every page.
- **Stats**: is the ranking getting better? The share of rated pairs each list put in the right order, list by
  list, with its recent average (also as a tile and a table column); what you like by arXiv category; the
  authors you like most; the time spent sorting.

### Changed
- A list being prepared, an import or a retraining shows its progress on every page, also after moving to
  another one; when it ends elsewhere, a message says so (with a link to the new list). Asking for a new list
  while one is being prepared follows that one.
- The model download shows its size: "Downloading the specter2 model · 12 / 221 MB".
- The progress message sits below the top bar, so the links stay visible.

## [0.1.1] — 2026-12-10

### Added
- Linux installers for Ubuntu 26.04 and 22.04 (and their derivatives) besides 24.04, and a Flatpak for any
  distribution. Psort runs on Python 3.10 to 3.14.
- The installers' self-test also checks that HTTPS works.

### Changed
- The first list is about twice as fast: only the papers of the list (and the library) get embeddings, not
  the extra days fetched around it.
- While Psort waits for arXiv, the progress bar moves; bibliography imports show their count of entries
  from the start.
- A malformed `.bib` entry is skipped and named in the import message; the rest of the file is imported.
- Keywords are edited one per box, with an empty box for the next one; a comma, semicolon or Enter starts a
  new keyword, and a pasted list is split into boxes.

### Fixed
- macOS and Windows: "CERTIFICATE_VERIFY_FAILED" on every download (arXiv, the language models). Psort now
  checks certificates against the operating system's store.
- `.bib` files from Zotero with escaped braces (`\{`, `\}`) in an abstract stopped the import ("expected '='
  at offset …"). Zotero's `{\textless}`, `{\textasciitilde}`, `\$` and similar now read as `<`, `∼`, `$`.
- When arXiv could not be reached, a new list was made of the few papers already in the database, and the
  welcome page did not say why. Psort now stops with the reason.

## [0.1.0] — 2026-12-09
First release: installers for macOS (Apple Silicon, macOS 14 or later), Windows and Linux, a welcome page for new users, a
user guide.

### Added
- **Tier voting**: `1` not for me · `2` neutral · `3` interesting · `4` to read (= the star). The ranking is
  trained to put the papers you want to read first: a paper to read that sinks counts 7× more than a mix-up
  among the others.
- **Bibliography import**: `.bib` (Zotero, Mendeley, JabRef, BibDesk, Paperpile, ADS, Google Scholar) and `.ris`
  files, from the Training data page or `psort import FILE`. Each file is its own import.
- **Training data page**: switch lists, single ratings (in History) and library imports on or off for training
  without deleting them; delete a list with its ratings; see what the model was trained on; retrain now.
- **Backup and restore**: one `.psort` file with all your data, to move to another computer
  (Training data page, `psort export` / `psort restore`); BibTeX export of the reading list; CSV of all ratings.
- Database schema versions with automatic migration; a copy of the database is saved before each migration.
- A busy indicator while Psort works (ranking a new list, retraining, imports, backups, stats).
- **Keywords**, edited on the Training data page (one phrase per line), replace the `preferences` file. They
  shape the ranking until there are ratings and explain why a paper is in a list.
- **Psort in its own window** (`psort`, `scripts/psort-app.sh`, menu entry "Psort App"): no browser and no
  server to start or stop. Reading list, History, Stats and Training data open in their own windows, PDF and
  arXiv links in the browser, exports and backups through a Save dialog.
- **Progress** while a new list is prepared, a bibliography imported or the model retrained: the stage
  (fetching from arXiv, computing embeddings, training, ranking) with counts and a bar. These run in the
  background, so Psort keeps answering meanwhile (an import used to hold up everything else).
- **No PyTorch**: the language models run with ONNX Runtime on the processor and are downloaded once (about
  440 MB) on first use, with a progress bar. The embeddings are the same as before, so nothing is recomputed.
- **SPECTER2 can be switched off** (Settings page): bge alone, half the download, twice as fast; best once
  you have rated a few hundred papers.
- Unit tests (offline, no language models), run on Linux, macOS and Windows.
- **Data folder per user** (`~/.local/share/psort`, `~/Library/Application Support/Psort`, `%LOCALAPPDATA%\Psort`),
  or any folder with `--data-dir` / `PSORT_DATA_DIR`. `psort restore` also takes a `psort.sqlite`, to move a
  database into another folder.
- **Settings** stored in the database (so they travel with backups), over the defaults shipped with Psort;
  `GET` / `PUT /api/settings`.
- MIT license.
- **Welcome page** for a new user: arXiv categories, bibliography, keywords, language models, then the first
  list (the latest announcement, the last 3, or the last week), with progress.
- **Settings page**: arXiv categories (all of astro-ph, some of its subcategories, any other arXiv category),
  language models, exploration, the learning parameters (with "Restore the defaults"), the update check, where
  the data is.
- **Any arXiv categories**: lists hold only the papers in the chosen categories (cross-listings included); the
  latest announcement is read from the matching RSS feeds.
- **Update check**: the start screen says when a newer Psort is on GitHub (at most once a day; can be switched
  off in Settings).
- The version and the categories are shown on the start screen; `?` in the top bar opens the user guide.
- **Installers** for macOS (Apple Silicon, macOS 14 or later), Windows and Linux (.deb), built with Briefcase.
- **User guide** at <https://ruggero-valli.github.io/Psort/>: install, first start, every day, the other pages,
  how Psort learns, your data and privacy, questions and problems.
- `psort --selftest`: opens the window on an empty data folder, checks the pages and libraries, writes the
  result to `psort-selftest.txt` in the temporary folder (used to test the installers).

### Changed
- `psort evaluate` measures where the papers to read end up (share in the top 10 % of their list).
- Old relative votes were converted to tiers (1, 2 → not for me; 3 → neutral; 4, 5 → interesting).
- Short-memory half-life 120 → 60 days (the long memory stays 730 days); like other settings, it takes effect
  at the next retraining.
- Long pages: the Training data page shows the 10 most recent lists and Stats the 5 most recent, with a
  button for older ones.
- The language models are loaded from the local cache without contacting huggingface.co (a minute's delay
  on a slow connection).
- Keyword tags ("why" of a paper) are stricter: about 5 % of papers get one, instead of about half, which
  were often matched on shared words only. The topic tags stored with existing lists are dropped.
- An author is named in the explanation only if among your 150 most frequent library authors ("co-author of
  N papers in your library").
- Pages and scripts are always revalidated by the browser, so an update shows up without a forced reload.
- Opening the PDF (`p`) or the arXiv page (`o`) no longer marks a paper "to read"; only `4`, `s` and the ☆ do.
  So `4` after opening a paper stars it and moves on, instead of removing a star set by the opening.

- The code lives in `src/psort/`, the pages inside the package. The test sandbox (`serve --test`) is `test/`
  inside the data folder.
- A change of the learning settings retrains the model at the next list.
- arXiv requests carry a User-Agent with the project's address.

### Removed
- `config.toml`: its defaults ship with Psort (`defaults.toml`), changes are stored in the database.
- The setting `arxiv.rss_feeds` (derived from the categories).
- The `preferences` file and its levels.
- Relative voting (1–5 = much lower … much higher), preference-topic features of the learned model,
  `--config`, `fetch --force`, `train --C`, `embed --model`, one-off development scripts.

## [0.0.1] — 2026-12-04
First version in daily use (relative voting, Zotero library, reading list, history, stats).
