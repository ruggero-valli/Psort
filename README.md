# Psort

Psort sorts each day's new arXiv astro-ph papers by how likely you are to want to read them, and shows them to
you one at a time. You rate each paper with one key; Psort learns from your ratings and from your own
bibliography, so the papers worth reading move to the top of the list. Everything runs on your computer.

**User guide: <https://ruggero-valli.github.io/Psort/>**

## Install

Installers for Mac (Apple Silicon), Windows and Linux (.deb for Ubuntu 22.04 / 24.04 / 26.04, Flatpak for the rest) are on the
[releases page](https://github.com/ruggero-valli/Psort/releases/latest). They are not signed: the
[install guide](https://ruggero-valli.github.io/Psort/install/) explains how to open Psort the first time.

From this repository instead, with [mamba](https://mamba.readthedocs.io) (or conda):

```bash
mamba env create -f environment.yml
mamba activate psort
./scripts/install-desktop.sh            # adds "Psort App" to the applications menu (--desktop: also on the Desktop)
```

On Linux the window needs WebKitGTK: `sudo apt install gir1.2-webkit2-4.1`.
Start Psort from the menu, or with `./scripts/psort-app.sh`.

## How it works

**Lists.** On the start screen, choose which papers to see: the latest arXiv announcement, the last few, or a
range of dates. Psort downloads what it does not have yet and ranks it. Papers you have already rated are
left out (a checkbox brings them back).

**Rating.** Each paper goes in one of four tiers, and the next paper comes up:

| Key | Tier |
|---|---|
| `1` 👎 | not for me |
| `2` ～ | neutral |
| `3` 👍 | interesting, but not to read now |
| `4` ★ | to read: stars the paper and puts it on the reading list |

You do not have to finish a list: papers you did not reach count as unrated, not as uninteresting. The
ranking cares most about the top of the list, so a paper to read that ends up low counts much more than a
mix-up between neutral and "not for me" papers.

**Your library.** Export your bibliography from Zotero, Mendeley, JabRef, BibDesk, Paperpile, ADS… as BibTeX
(`.bib`) or RIS (`.ris`) and add it on the Training data page. Psort looks for papers similar to the ones in your
library and by the same authors. Before you have rated anything, that is the whole ranking, so importing a
library is the best first step. Each file you add is a separate import; you can switch it off or remove it.

**Keywords** (Training data page, one phrase per line) also help rank papers before you have rated any.

**Learning.** Psort retrains itself when you open a new list and your ratings have changed; this takes a few
seconds. Older ratings gradually count less, so the ranking follows your interests as they change.

**Why this paper.** Under each title, a short line says why the paper is there: a keyword it matches, or an
author who appears often in your library. Every tenth paper or so is marked *exploring*: a paper drawn from
much lower in the ranking, so that your ratings also cover what Psort currently ranks low. Rate it like any
other.

## Everyday use

In the paper view:

- `1`–`4` rate and move on. Your rating stays highlighted when you go back; choosing it again removes it.
- `←` / `→` (or space) move without rating.
- `p` / `o` open the PDF / arXiv page in your browser without rating the paper.
- `s` or ☆ next to the title toggles "to read" without moving on.
- The search box in the top bar filters the current list (× cancels it); "Psort" in the top bar goes home.

The other pages (links in the top bar):

- **Reading list**: your starred papers. Select some and "Mark as read" (they still count as "to read" for
  learning) or "Remove star"; ⤓ exports them as BibTeX.
- **History**: every paper you rated. Change its tier, remove the rating, or keep it but leave it out of
  training.
- **Stats**: where the papers of each tier ended up in each list, so you can see whether the ranking improves.
- **Training data**: switch whole lists or library imports on or off for training, retrain now, add a
  bibliography, edit keywords, back up and restore, export all ratings as CSV.
- **Settings**: arXiv categories, language models, exploration and learning parameters, the update check.

The first time, a welcome page asks for your arXiv categories, a bibliography and keywords, then prepares
your first list.

**Language models.** Psort compares papers with two language models, downloaded once the first time it needs
them (about 440 MB; a progress bar shows it). They run on your computer's processor: preparing a day's list
takes under a minute. In Settings you can switch off SPECTER2, the larger contribution to the
ranking before you have rated many papers: Psort then downloads half as much and works twice as fast.

## Your data

All data stays on your computer, in one folder: `~/.local/share/psort` on Linux,
`~/Library/Application Support/Psort` on macOS, `%LOCALAPPDATA%\Psort` on Windows. Psort only goes online to
fetch papers from arXiv and to download its language models once.

To move to another computer: Training data → "Download backup" (one `.psort` file), then "Restore from a
backup" on the other computer. Restoring replaces all data there; the previous database is kept as a copy.
Psort also keeps a copy of the database before an update changes its format.

## For developers

```bash
./run.sh                                 # in the browser (http://127.0.0.1:8765), on the project's data/ folder
./run.sh --test                          # sandbox: a copy of the data (--reset-test = fresh copy)
python -m pytest tests                   # offline, no language models, ~5 s
```

Command line (`psort` or `python -m psort`; `--data-dir DIR` before the command, or `$PSORT_DATA_DIR`,
chooses the data folder):

```bash
psort                                    # the app window
psort fetch --latest                     # latest announcement (new + cross-listed)
psort fetch --last 7                     # submitted in the last 7 days
psort fetch --from 2026-11-01 --to 2026-11-30
psort import FILE                        # add a .bib / .ris file to the library
psort export [FILE] [--no-embeddings]    # back up everything into one .psort file
psort restore FILE                       # replace all data with a .psort backup or a psort.sqlite
psort embed                              # compute missing embeddings
psort train                              # retrain the ranking model
psort evaluate [--drop bge ...] [--models bge]   # learned model vs library similarity (cross-validated)
psort stats
```

The language models are ONNX exports (`scripts/export_onnx.py`, needs `pip install -e ".[export]"`) hosted on
the GitHub release `models-1`; Psort downloads them into `models/` in the default data folder
(`$PSORT_MODELS_DIR` to change it).

Installers: `[tool.briefcase]` in `pyproject.toml`, built and self-tested by `.github/workflows/release.yml`
(by hand: artifacts only; on a tag `vX.Y.Z`: a draft GitHub release). The user guide is `docs/` (MkDocs,
`.github/workflows/docs.yml`).

Settings: defaults in `src/psort/defaults.toml`; changed values are stored in the database
(Settings page, `GET` / `PUT /api/settings`). `psort --selftest` checks an installation (window, pages,
libraries) on an empty data folder. `./scripts/install-desktop.sh --browser` installs a launcher that runs the
server in the background and opens the browser. Design and roadmap: [PLAN.md](PLAN.md).

License: MIT (see [LICENSE](LICENSE)); changes: [CHANGELOG.md](CHANGELOG.md).
