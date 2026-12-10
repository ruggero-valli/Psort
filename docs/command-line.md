# Command line

Everything Psort does is in its window; the command line is for scripting, for working on a copy of your data,
and for looking under the hood. `psort --help` and `psort COMMAND --help` list the same options as this page.

## Running `psort`

| Installed with | Command |
|---|---|
| Linux, `.deb` | `psort …` |
| Linux, Flatpak | `flatpak run com.ruggerovalli.psort …` |
| Mac | `/Applications/Psort.app/Contents/MacOS/Psort …` |
| Windows | `Psort.exe …` in the folder Psort was installed to |
| From the repository | `python -m psort …` in the `psort` environment (see [For developers](developers.md)) |

On Windows the installed Psort has no console: a command runs, but what it prints goes to `psort.log` in the
[data folder](data.md#where-your-data-is).

Close the Psort window before running a command that changes your data (`fetch`, `import`, `train`,
`restore`).

## Options for every command

| Option | |
|---|---|
| `--data-dir DIR` | use the data folder `DIR` (before the command: `psort --data-dir DIR fetch --latest`). Without it: the environment variable `PSORT_DATA_DIR`, else [the usual folder](data.md#where-your-data-is). |

The language models are shared by all data folders, in the usual folder's `models`; the environment variable
`PSORT_MODELS_DIR` chooses another folder.

## The window

```bash
psort                       # the same as `psort app`
psort app --test            # on a copy of your data
psort app --test --reset-test
psort app --debug
psort --selftest
```

- `--test`: Psort works on a copy of your database, in the data folder's `test` folder, and shows **TEST MODE** in
  the top bar. Ratings, lists and settings changed there never reach your real data. The copy is made the first
  time and kept; `--reset-test` replaces it with a fresh copy.
- `--debug`: allows the web inspector (right-click → Inspect), to see what the pages do.
- `--selftest`: checks the installation on an empty data folder of its own: the libraries load, HTTPS works,
  every page opens. The window closes by itself; the results are in `psort-selftest.txt` (and the full output
  in `psort-selftest.log`) in the system's temporary folder. The exit code is 0 if every check passed.

## Papers and library

```bash
psort fetch --latest
psort fetch --last 7
psort fetch --from 2026-11-01 --to 2026-11-30
psort import "My Library.bib" [--name NAME] [--no-complete]
psort embed
```

- `fetch` downloads papers from arXiv in your categories ([Settings](pages.md#settings)), without making a list.
  `--latest`: the latest announcement (new and cross-listed papers). `--last N`: papers submitted in the last N
  days. `--from` and `--to`: papers submitted on those days, both included. Days already downloaded completely
  are skipped.
- `import` adds a `.bib` or `.ris` file to your library, as on the Training data page. `--name` names the import
  (default: the file name). Psort looks up the entries with an arXiv ID on arXiv for their abstract and full
  author list; `--no-complete` skips that. Without a file, it reads `zotero_library.jsonl` in the data folder.
- `embed` computes the embeddings Psort has not computed yet, with the language models in use, and reports the
  speed. The window does this by itself when it needs them.

## The model

```bash
psort train
psort evaluate [--drop knn authors specter2 bge] [--models specter2 bge]
psort stats
```

- `train` retrains the ranking model on your ratings. The window retrains by itself when you open a new list
  and your ratings changed.
- `evaluate` measures how well Psort ranks your papers, by cross-validation on your ratings: it trains on part
  of the lists and tests on the others, and compares the learned model with library similarity alone (the
  ranking before any ratings). For each, the share of your "to read" papers in the top 10 % of a list, their
  median position, how often a "to read" paper is ranked above another paper (AUC), the agreement between rank
  and tier, and the share of rated pairs in the right order. `--drop` leaves out groups of features
  (`knn`: similarity to your library, `authors`, `specter2`, `bge`) to see what each one brings;
  `--models` chooses the language models (default: those in use).
- `stats` prints a summary of the database: papers, library imports, the days downloaded, embeddings per
  model, ratings and papers to read.

## Backups

```bash
psort export [FILE] [--no-embeddings]
psort restore FILE [--yes]
```

- `export` saves all your data in one `.psort` file, as **Download backup** on the Training data page (default
  name: `psort-backup-DATE.psort` in the current folder). `--no-embeddings` makes it smaller; the embeddings
  are then computed again after restoring.
- `restore` replaces all your data with a `.psort` backup (or a `psort.sqlite` database). It asks first;
  `--yes` does not. The current database is saved as a copy in the data folder.
