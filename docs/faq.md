# Questions and problems

## The first list takes a long time

The first time, Zenith downloads its language models (about 270 MB) and passes the title and abstract of every paper in your library once through them. It may take a few minutes. After that, a day's list takes well
under a minute. To make it faster, switch off SPECTER2 in [Settings](pages.md#settings) (but see
[the language models](learning.md#the-language-models)).

## "Could not download the papers from arXiv" or no papers

arXiv sometimes answers slowly or turns requests away when busy ("HTTP Error 429: Too Many Requests" or 503); Zenith then waits and tries again several times. If arXiv still refuses, try again later: arXiv limits requests per network, so others on the same network (a university, a VPN) count too. If the categories in [Settings](pages.md#settings) are mistyped, nothing matches them: a category looks like
`astro-ph`, `astro-ph.GA` or `gr-qc`.

arXiv does not announce on weekends and some holidays; Zenith's dates follow arXiv's weekday schedule but do not
know about holidays, so a holiday shows up as an empty day.

## A .bib file is not read completely

An entry Zenith cannot read (e.g. because of formatting errors) is skipped; the message after the import names
it and its line. The other entries are imported. Fix the entry in your reference manager (or in the file) and
add the file again: entries already in the library are not duplicated.

## The language models do not download

Zenith downloads them from GitHub when it first starts, in the background. If that fails (no connection, a firewall), it
says so; open the list again to retry. An interrupted download starts again from the beginning, and a damaged
file is detected and downloaded again.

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
