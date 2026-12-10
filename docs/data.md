# Your data and privacy

## Where your data is

All your data is in one folder:

| Computer | Folder |
|---|---|
| Mac | `~/Library/Application Support/Zenith` |
| Windows | `%LOCALAPPDATA%\Zenith` (e.g. `C:\Users\you\AppData\Local\Zenith`) |
| Linux | `~/.local/share/zenith-papers` |
| Linux, Flatpak | `~/.var/app/com.ruggerovalli.zenith-papers/data/zenith-papers` |

It holds the database (`zenith.sqlite`: papers, lists, ratings, library, keywords, settings), the trained model,
and copies of the database that Zenith saves before converting it to a new format. The language models are in
its `models` folder. [Settings](pages.md#settings) shows both locations.

## Backups and moving to another computer

On the [Training data](pages.md#training-data) page:

- **Download backup** saves one `.zenith` file with all your data. With **smaller backup** ticked, it leaves out
  what Zenith can recompute from the papers' text (the embeddings); the first list after restoring then takes a
  few minutes longer.
- **Restore from a backup** replaces **all** the data on this computer with the backup's. The current database
  is kept as a copy in the data folder, in case you restored the wrong file.

To move Zenith to another computer: install it there, download a backup on the old computer, and restore it on
the new one.

Using Zenith on two computers in turn works the same way, with a backup each time you switch. Ratings made on
both computers in between cannot be merged: the restored backup replaces everything.

## Exports

- **Reading list as BibTeX** (also on the reading list page): your starred papers, for your reference manager.
- **All ratings as CSV**: one row per rated paper (tier, date, list, position, title, authors, link), for a
  spreadsheet.

## Privacy

Zenith goes online only to:

- fetch papers from arXiv (the arXiv API and RSS feeds), at most one request every three seconds, as arXiv
  asks;
- download its language models once, from Zenith's GitHub releases;
- look up the latest Zenith version number on GitHub, at most once a day (can be switched off in
  [Settings](pages.md#settings)).

Your ratings, library, keywords and reading list never leave your computer, except in the backups and exports
you make yourself. Zenith has no account, no analytics and no telemetry.
