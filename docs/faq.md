# Questions and problems

## The first list takes a long time

The first time, Zenith downloads its language models (about 440 MB) and reads every paper once, including
your library: a few minutes, with progress at the top of the window. After that, a day's list takes well
under a minute. To make it faster, switch off SPECTER2 in [Settings](pages.md#settings) (but see
[the language models](learning.md#the-language-models)).

## "Could not download the papers from arXiv" or no papers

Zenith could not reach arXiv, so it makes no list: check your internet connection and try again. arXiv
sometimes answers slowly or turns requests away when busy; then try again a few minutes later. If the
categories in [Settings](pages.md#settings) are mistyped, nothing matches them: a category looks like
`astro-ph`, `astro-ph.GA` or `gr-qc`.

arXiv does not announce on weekends and some holidays; Zenith's dates follow arXiv's weekday schedule but do not
know about holidays, so a holiday shows up as an empty day.

## A .bib file is not read completely

An entry Zenith cannot read (unbalanced braces, a missing `=`) is skipped; the message after the import names
it and its line. The other entries are imported. Fix the entry in your reference manager (or in the file) and
add the file again: entries already in the library are not duplicated.

## The language models do not download

Zenith downloads them from GitHub, the first time it needs them. If that fails (no connection, a firewall), it
says so; open the list again to retry. An interrupted download starts again from the beginning, and a damaged
file is detected and downloaded again.

## "Child process exited with code 100" when installing the .deb (Linux)

The `.deb` is for another Ubuntu release than yours, so the software installer cannot find the libraries it
needs. Download the `.deb` for your release, or the Flatpak: see [Install](install.md).

## The window is blank (Linux)

Some graphics drivers (often NVIDIA) cannot show WebKitGTK windows. Zenith already works around the most common
case. If the window is still blank, start it from a terminal with

```bash
WEBKIT_DISABLE_COMPOSITING_MODE=1 zenith-papers
```

and please [report it](#reporting-a-problem).

## "Zenith cannot be opened" (Mac) or "Windows protected your PC"

The installers are not signed: see [Install](install.md) for the one-time steps.

## Starting over

Close Zenith and delete (or rename) the data folder ([where it is](data.md#where-your-data-is)). Zenith starts
with the welcome page again. Keep the `models` folder inside it to avoid downloading the language models
again.

## Can I use Zenith on two computers?

Yes, in turn: move your data with a backup each time you switch ([how](data.md#backups-and-moving-to-another-computer)).

## Reporting a problem

Open an issue on [GitHub](https://github.com/ruggero-valli/Zenith/issues) and describe what you did, what
happened, and your computer (Mac / Windows / Linux, and its version). If Zenith shows an error message, copy it.
On Windows, Zenith also writes `zenith.log` in its data folder: attach it.
