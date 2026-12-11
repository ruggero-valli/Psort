<h1><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-full-dark.svg">
  <img src="docs/logo-full.svg" height="60" alt="Zenith">
</picture></h1>

Zenith sorts each day's new arXiv astro-ph papers by how likely you are to want to read them, and shows them to
you one at a time. You rate each paper with one key; Zenith learns from your ratings and from your own
bibliography, so the papers worth reading move to the top of the list. Everything runs on your computer.

**User guide: <https://ruggero-valli.github.io/Zenith/>**

## Install

**Reccomended way**: installers for Mac (Apple Silicon), Windows and Linux (.deb for Ubuntu 22.04 / 24.04 / 26.04, Flatpak for the rest) are on the
[releases page](https://github.com/ruggero-valli/Zenith/releases/latest). They are not signed, which means that Windows and Mac will show a warning when running Zenith for the first time: the
[install guide](https://ruggero-valli.github.io/Zenith/install/) explains how to get past it.

**Alternative way**: from this repository instead, with [mamba](https://mamba.readthedocs.io) (or conda):

```bash
mamba env create -f environment.yml
mamba activate zenith
./scripts/install-desktop.sh            # adds "Zenith App" to the applications menu (--desktop: also on the Desktop)
```

When installing with mamba/conda on Linux, the window needs WebKitGTK: `sudo apt install gir1.2-webkit2-4.1`.
Start Zenith from the menu, or with `./scripts/zenith-app.sh`.

## How it works

**Your library.** Give Zenith a list of papers you like in BibTeX
(`.bib`) or RIS (`.ris`) format and add it from the startup page (or on the Training data page). This gives Zenith a good initial understanding of your preferences, before you have rated anything.

**Lists.** Choose what papers to see: the latest arXiv announcement, the last few, or a
range of dates. Zenith will show one paper at a time, ranked based on your interests.

**Rating.** You can rate each paper with one of four tiers. Zenith learns form your ratings.

| Key | Tier |
|---|---|
| `1` 👎 | not for me |
| `2` ～ | neutral |
| `3` 👍 | interesting, but not to read now |
| `4` ★ | to read: stars the paper and puts it on the reading list |

**Learning.** Zenith retrains itself when you open a new list and your ratings have changed; this takes a few
seconds. Older ratings gradually count less, so the ranking follows your interests as they change.

## Key bindings

In the paper view:

- `1`–`4` rate and move on. Your rating stays highlighted when you go back; choosing it again removes it.
- `←` / `→` (or space) move without rating.
- `p` / `o` open the PDF / arXiv page in your browser without rating the paper.
- `s` or ☆ next to the title toggles "to read" without moving on.
- The search box in the top bar filters the current list (× cancels it); "Zenith" in the top bar goes home.

## Your data

All data stays on your computer, in one folder: `~/.local/share/zenith-papers` on Linux,
`~/Library/Application Support/Zenith` on macOS, `%LOCALAPPDATA%\Zenith` on Windows. Zenith only goes online to
fetch papers from arXiv and to download its language models once.

To move to another computer: Training data → "Download backup" (one `.zenith` file), then "Restore from a
backup" on the other computer. Restoring replaces all data there; the previous database is kept as a copy.
Zenith also keeps a copy of the database before an update changes its format
([where, and how to go back](https://ruggero-valli.github.io/Zenith/data/#copies-of-the-database)).

---

License: MIT (see [LICENSE](LICENSE)); changes: [CHANGELOG.md](CHANGELOG.md).
