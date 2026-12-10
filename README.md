# Psort

Psort sorts each day's new arXiv astro-ph papers by how likely you are to want to read them, and shows them to
you one at a time. You rate each paper with one key; Psort learns from your ratings and from your own
bibliography, so the papers worth reading move to the top of the list. Everything runs on your computer.

**User guide: <https://ruggero-valli.github.io/Psort/>**

## Install

**Reccomended way**: installers for Mac (Apple Silicon), Windows and Linux (.deb for Ubuntu 22.04 / 24.04 / 26.04, Flatpak for the rest) are on the
[releases page](https://github.com/ruggero-valli/Psort/releases/latest). They are not signed, which means that Windows and Mac will show a warning when running Psort for the first time: the
[install guide](https://ruggero-valli.github.io/Psort/install/) explains how to get past it.

**Alternative way**: from this repository instead, with [mamba](https://mamba.readthedocs.io) (or conda):

```bash
mamba env create -f environment.yml
mamba activate psort
./scripts/install-desktop.sh            # adds "Psort App" to the applications menu (--desktop: also on the Desktop)
```

When installing with mamba/conda on Linux, the window needs WebKitGTK: `sudo apt install gir1.2-webkit2-4.1`.
Start Psort from the menu, or with `./scripts/psort-app.sh`.

## How it works

**Your library.** Give Psort a list of papers you like in BibTeX
(`.bib`) or RIS (`.ris`) format and add it from the startup page (or on the Training data page). This gives Psort a good initial understanding of your preferences, before you have rated anything.

**Lists.** Choose what papers to see: the latest arXiv announcement, the last few, or a
range of dates. Psort will show one paper at a time, ranked based on your interests.

**Rating.** You can rate each paper with one of four tiers. Psort learns form your ratings.

| Key | Tier |
|---|---|
| `1` 👎 | not for me |
| `2` ～ | neutral |
| `3` 👍 | interesting, but not to read now |
| `4` ★ | to read: stars the paper and puts it on the reading list |

**Learning.** Psort retrains itself when you open a new list and your ratings have changed; this takes a few
seconds. Older ratings gradually count less, so the ranking follows your interests as they change.

## Key bindings

In the paper view:

- `1`–`4` rate and move on. Your rating stays highlighted when you go back; choosing it again removes it.
- `←` / `→` (or space) move without rating.
- `p` / `o` open the PDF / arXiv page in your browser without rating the paper.
- `s` or ☆ next to the title toggles "to read" without moving on.
- The search box in the top bar filters the current list (× cancels it); "Psort" in the top bar goes home.

## Your data

All data stays on your computer, in one folder: `~/.local/share/psort` on Linux,
`~/Library/Application Support/Psort` on macOS, `%LOCALAPPDATA%\Psort` on Windows. Psort only goes online to
fetch papers from arXiv and to download its language models once.

To move to another computer: Training data → "Download backup" (one `.psort` file), then "Restore from a
backup" on the other computer. Restoring replaces all data there; the previous database is kept as a copy.
Psort also keeps a copy of the database before an update changes its format.

---

License: MIT (see [LICENSE](LICENSE)); changes: [CHANGELOG.md](CHANGELOG.md).
