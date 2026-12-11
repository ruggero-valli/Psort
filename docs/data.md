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
the [copies of the database](#copies-of-the-database) that Zenith saves before changing it, and Zenith's log
(`zenith.log`, for [problem reports](faq.md#reporting-a-problem)). The language
models are in its `models` folder. [Settings](pages.md#settings) shows both locations.

## Backups and moving to another computer

On the [Training data](pages.md#training-data) page:

- **Download backup** saves one `.zenith` file with all your data. With **smaller backup** ticked, it leaves out
  what Zenith can recompute from the titles and abstracts (the embeddings); the first list after restoring then
  takes a few minutes longer.
- **Restore from a backup** replaces **all** the data on this computer with the backup's. The current database
  is kept as a [copy](#copies-of-the-database) in the data folder, in case you restored the wrong file.

To move Zenith to another computer: install it there, download a backup on the old computer, and restore it on
the new one.

Using Zenith on two computers in turn works the same way, with a backup each time you switch. Ratings made on
both computers in between cannot be merged: the restored backup replaces everything.

## Lists

Zenith keeps every list in which you rated at least one paper. A list in which you rated nothing is deleted when
you make a new list and when Zenith starts, except the latest one, which **Resume last list** opens. The
database file is then compacted if more than a tenth of it is unused space.

## Copies of the database

Zenith saves a complete copy of the database in the data folder before two kinds of change:

- **An update that changes the database's format.** The copy is named after the format it was in, for example
  `zenith.sqlite.schema4.bak`, and is made once per format.
- **Restoring a backup.** The copy is named after the time of the restore, for example
  `zenith.sqlite.before-restore-20261211-153000.bak`.

To go back to a copy, close Zenith, rename `zenith.sqlite` to keep it aside, and rename the copy to
`zenith.sqlite`. A copy made before an update is in the old format: to use it as it was, reinstall the previous
version of Zenith from the [releases](https://github.com/ruggero-valli/Zenith/releases); the current version
converts it again.

Each copy is as large as the database. Zenith deletes a copy when it starts and the copy is more than 30 days
old. To delete them sooner, use **Delete copies** under "Your data" on the [Training data](pages.md#training-data)
page, which shows how many there are and their size.

## Exports

- **Reading list as BibTeX** (also on the reading list page): your starred papers, for your reference manager.
- **All ratings as CSV**: one row per rated paper (tier, date, list, position, title, authors, link), for a
  spreadsheet.

## Privacy

Zenith goes online only to:

- fetch papers from arXiv (the arXiv API and RSS feeds);
- download its language models once, from Zenith's GitHub releases;
- look up the latest Zenith version number on GitHub, at most once a day (can be switched off in
  [Settings](pages.md#settings)).

Your ratings, library, keywords and reading list never leave your computer, except in the backups and exports
you make yourself. Zenith has no account, no analytics and no telemetry. A
[problem report](faq.md#reporting-a-problem) goes out only if you send it yourself, after reading it.
