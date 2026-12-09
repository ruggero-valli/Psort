# Psort

Personal arXiv (astro-ph) paper sorter: fetches papers, ranks them by learned interest,
and shows them one at a time in a keyboard-driven browser UI. See [PLAN.md](PLAN.md).

## Setup

```bash
mamba env create -f environment.yml                  # also installs psort itself (editable, from src/)
mamba activate psort
pip install -e . --no-deps                           # only for an env created before the src/ layout
```

## Usage

Psort opens in its own window: `./scripts/psort-app.sh` (or `python -m psort`). Once,
`./scripts/install-desktop.sh` adds "Psort App" to the applications menu (`--desktop` also puts it on the
Desktop). It uses the per-user data folder (below); closing the main window ends Psort. Reading list, History,
Stats and Training data open in their own windows; PDF and arXiv links open in your browser; exports and backups
ask where to save. Linux needs WebKitGTK (`sudo apt install gir1.2-webkit2-4.1`, or `-4.0` on Ubuntu 22.04).

In the browser instead (development): `./run.sh` serves the project's `data/` folder;
`./scripts/install-desktop.sh --browser` installs the old launcher ("Psort": server in the background + the
browser; right-click → "Stop Psort server").

```bash
./run.sh                                             # the UI in the browser (http://127.0.0.1:8765)
./run.sh --test                                      # sandbox: works on data/test/, a copy of the data;
                                                     # nothing reaches the real DB (--reset-test = fresh copy)
```

Paper view: rate each paper in one of four tiers and move on. The ranking learns to put the papers you want
to read first, then the interesting ones, then the rest.

| Key | Tier |
|---|---|
| `1` 👎 | not for me |
| `2` ～ | neutral |
| `3` 👍 | interesting, but not to read now |
| `4` ★ | to read: stars the paper and puts it on the reading list |

`p` and `o` open the PDF and the arXiv page in a background tab without rating the paper; ☆/★ next to the
title (or `s`) toggles "to read" without moving on. A paper has one tier: voting 1–3 on a starred paper removes the star. Your choice stays
highlighted when you go back; choosing it again removes it. `←`/`→` (or space) move without rating.
Search (top bar) filters the current list (× cancels it); "Psort" in the top bar goes home.

The tiers are weighted by how much a mistake costs when you read the list from the top: a paper to read that
ends up low counts 7× as much as a neutral one ranked above a "not for me" one.

Other pages (links in the top bar): **Reading list** (select papers, "Mark as read" keeps them in the "to read"
tier, "Remove star" takes them out; ⤓ BibTeX exports them), **History** (every rated paper; change its tier,
remove the rating, or keep it but not train on it), **Stats** (where the papers of each tier ended up in each
list), **Training data** (switch whole lists or library imports on/off for training, retrain now, add a
bibliography, back up / restore all data, export ratings as CSV).

Library: papers you saved elsewhere. Export your library from Zotero, Mendeley, JabRef, BibDesk, Paperpile,
ADS… as BibTeX (`.bib`) or RIS (`.ris`) and add it on the Training data page (or `psort import FILE`). The ranking
looks for papers similar to your library and by the same authors; before your first ratings that is the whole
ranking. Each file is its own import and can be switched off or removed.

Moving to another computer: Training data → "Download backup" (one `.psort` file), then "Restore from a backup"
on the other computer (or `psort export` / `psort restore FILE`). Restoring replaces all data; a copy of the
previous database is kept next to it.

Older ratings count less (half-lives in `[learning]` of the settings: defaults in `src/psort/defaults.toml`,
changed values are stored in the database, `PUT /api/settings`).

Background tabs: browsers switch to new tabs by default. In Firefox, set
`browser.tabs.loadDivertedInBackground = true` in `about:config` to keep Psort in front.

Command line (`--data-dir DIR` before the command chooses the data folder, see below):

```bash
python -m psort fetch --latest                       # latest announcement (new + cross-listed)
python -m psort fetch --last 7                       # submitted in the last 7 days
python -m psort fetch --from 2026-11-01 --to 2026-11-30
python -m psort import my_library.bib                # add a .bib / .ris file to the library
python -m psort import                               # (no file) load zotero_library.jsonl from the data folder
python -m psort export [FILE] [--no-embeddings]      # back up everything into one .psort file
python -m psort restore FILE                         # replace all data with a .psort backup or a psort.sqlite
                                                     # (current data saved first)
python -m psort embed                                # embed new papers (GPU)
python -m psort train                                # retrain the ranking model (automatic in the UI)
python -m psort evaluate [--drop bge ...]            # learned model vs library similarity (cross-validated)
python -m psort stats
python -m pytest tests                               # unit tests: offline, no language models, ~5 s
```

Data folder: `psort.sqlite` (papers, ratings, library, settings, embeddings), the trained model, and the copies
saved before migrations and restores. By default one folder per user (`~/.local/share/psort` on Linux,
`~/Library/Application Support/Psort` on macOS, `%LOCALAPPDATA%\Psort` on Windows); `--data-dir` or
`$PSORT_DATA_DIR` chooses another. `./run.sh` and the desktop launcher use the project's `data/` (git-ignored).
To move a database into another folder: `python -m psort --data-dir NEW restore OLD/psort.sqlite`.
When an update changes the database format, a copy of the old database is kept next to it
(`psort.sqlite.schema<N>.bak`) before it is migrated.

License: MIT (see [LICENSE](LICENSE)); changes: [CHANGELOG.md](CHANGELOG.md).
