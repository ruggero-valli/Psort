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

Every error message in Zenith has a **Report this problem** link next to it (to report something else:
**Report a problem** in [Settings](pages.md#settings)). It opens a report with the error, your version of Zenith,
your system, and the last lines of Zenith's log. Read it and change what you like: add what you were doing, and
remove anything you would rather not share. Then:

- **Open a GitHub issue**: the report opens as a new issue on
  [GitHub](https://github.com/ruggero-valli/Zenith/issues), in your browser; check it and press *Create* (you
  need a GitHub account);
- or **Copy report**, and paste it into an email to the developer.

Zenith never sends a report by itself. The log, `zenith.log` in the [data folder](data.md#where-your-data-is),
records when Zenith started and what went wrong (failed requests to arXiv, errors, with their details); it
holds no ratings, and is kept under 1 MB. **Show the log file** (in the report and in Settings) shows it.
