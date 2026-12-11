# First start

The first time you open Zenith, a welcome page asks for a few things, then prepares your first list. Everything
on it can be changed later in [Settings](pages.md#settings) and [Training data](pages.md#training-data).

## 1. Your fields

The arXiv categories Zenith lists. By default it lists all of **astro-ph**. You can instead tick some of its
subcategories (astro-ph.GA, astro-ph.SR…), and type other categories, separated by spaces: `gr-qc`,
`physics.space-ph`, `hep-ph`… A paper is listed if **any** of its categories is one of yours, so papers
cross-listed to your categories are included.

## 2. Your library (recommended)

Your library is the papers you have saved elsewhere. Before you have rated anything, it is what Zenith ranks
by: new papers that resemble your library, or share its authors, come first. Export it as a **BibTeX** (`.bib`)
or **RIS** (`.ris`) file:

| From | How |
|---|---|
| Zotero | right-click **My Library** (or a collection) → *Export Library…* → BibTeX |
| ADS | your library → *Export* → BibTeX |
| Mendeley | *File → Export…* → BibTeX |
| JabRef, BibDesk | the `.bib` file you already have |
| Paperpile | *Settings → Export* → BibTeX |
| Google Scholar | *My library* → select → *Export* → BibTeX |

Then **Add a bibliography** and choose the file. Zenith reads it, looks up the missing abstracts on arXiv and passes each title and abstract through its language models. You can add several files (for example your own papers and your
reference library); each one can be switched off or removed later.

## 3. Your keywords (optional)

Words or short phrases for what you want to read about, one per box (a comma or Enter starts the next one): *common envelope*, *neutron stars*,
*gravitational-wave sources*. They help rank papers until you have rated some, and Zenith shows the keyword a
paper matches under its title.

## 4. Language models

Zenith compares papers with two language models that run on your computer: **bge**, a general-purpose model
(also used for search and keywords), and **SPECTER2**, trained on citations between scientific papers.
They are downloaded once, about 270 MB, in the background from the moment Zenith first starts; step 4 shows
the progress. Without SPECTER2, the download is half the size and Zenith is twice as
fast, but its first rankings are clearly worse. Keep it on to start with; you can switch it off in
[Settings](pages.md#settings) once you have rated a few hundred papers.

## 5. Your first list

Choose the latest announcement, the last three, or the last week, and press **Start**. The first time takes a
few minutes, with progress shown at the top: Zenith fetches the papers from arXiv and passes each title and abstract once through the language models.

Then the papers appear one at a time: see [Every day](daily.md).

!!! tip "Rate many papers in your first lists"
    Zenith learns from your ratings within each list, and papers you skip are not used. In your first lists, go
    further down than you normally would and use all four tiers, including "not for me": the model learns most
    from papers you rated differently.
