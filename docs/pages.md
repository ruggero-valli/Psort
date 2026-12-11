# The other pages

The links on the right of the top bar open the other pages; **Zenith** on the left goes back to the start
screen, and **?** opens this guide.

## Reading list

The papers you starred (★, tier "to read"), newest first. Select some (or **all**) and:

- **✓ Mark as read**: they move to the read papers (the button at the top right switches between the two).
  They still count as "to read" for learning.
- **☆ Remove star**: they leave the reading list and lose the "to read" tier.

**⤓ BibTeX** saves the papers shown as a `.bib` file, to import them into your reference manager.

## History

Every paper you rated, newest first, with a filter by title, author or arXiv id, and by tier. For each paper
you can:

- change its tier, or remove the rating (**✕**);
- leave it **out of training**: the rating stays (in History, the reading list and Stats) but the model no
  longer learns from it. Useful for a rating you gave by mistake or in an unusual mood.

## Stats

Is the ranking getting better? This page measures it on the lists you rated: if Zenith works, the papers to
read sit near the top and the "not for me" ones near the bottom.

- **The tiles** at the top: first the ranking over your last three lists, with your first list for comparison
  (the share of rated pairs in the right order, and how much of a list you read to find every ★ paper); then
  your votes, the time you spent sorting (each paper counts at most two minutes), your library and the arXiv
  papers fetched so far.
- **Three charts of the ranking**, over the lists in which you rated papers, numbered 1, 2, 3 … in the order they
  were made (as on [Training data](#training-data)). Each list is a dot with its range (hollow: ranked by your
  library alone, before any ratings); the line pools the last three lists, with its range as a band.
    - **Does the ranking put the papers you like above the others?**: for every two papers you rated
      differently in a list, was the one you liked more placed higher? 50 % is a coin toss. Exploring papers
      are left out: their place in the list is drawn at random.
    - **Are the papers you save near the top?**: the share of your ★ papers that the model ranked in the top
      5 %, 10 % or 20 % of their list.
    - **How far down was the last paper you saved?**: the rank of your deepest ★ paper, as a share of the list.
      Lower is better.

    An exploring paper you marked ★ counts at the rank the model gave it, wherever it was shown.
- **The ranges** (90 %) show how sure each number is: wide for a list with few rated papers or few ★ papers,
  narrower as ratings pile up. [How Zenith learns](learning.md#is-it-working) explains how they are computed.
- **Where did the papers you liked land?**: the position of each paper you rated, by tier and by list. Each list
  spans the same width, from position 1 to the last paper you saw: papers you never reached leave no mark.
  Hover over a dot for the paper.
- **Per listing**: for each list, how many papers it had, how many you viewed and rated, and where the papers
  to read ended up (median and worst position, how many the model ranked in the top 10 %, how many were in
  the top 50), and your ratings of
  the exploring papers.
- **What you like, by arXiv category**: the share of the papers you rated in each category that you found
  interesting or marked to read.
- **Authors you like most**: authors of at least two papers you found interesting or marked to read, leaving
  out papers by more than 15 authors (large collaborations).
- **Your ratings** and **Model**: totals, and what the current model was trained on.

## Training data

What the ranking learns from, and your data.

- **The model**: when it was last trained and on how many ratings. **Retrain now** retrains it at once; it is
  otherwise retrained when you open a new list and something changed.
- **Your ratings, by list**: switch a whole list off for training, or delete it with its ratings (this cannot
  be undone; switching off can).
- **Your library**: **Add a bibliography** (`.bib`, `.ris`; see [First start](first-start.md#2-your-library-recommended)),
  switch an import off, or remove it.
- **Your keywords**: one per box (a comma or Enter starts the next); **Save keywords**.
- **Your data**: **Download backup** (one `.zenith` file with everything), **Restore from a backup**, the
  reading list as BibTeX, all ratings as CSV. When Zenith holds
  [copies of the database](data.md#copies-of-the-database), it shows their number and size, with
  **Delete copies**. See [Your data](data.md).

## Settings

Saved as soon as you change them; they travel with your backups.

- **Appearance**: light or dark pages, or as the computer is set (the default).
- **arXiv categories**: as on the [welcome page](first-start.md#1-your-fields). Applies from the next list.
- **Language models**: use SPECTER2 as well as bge (see [How Zenith learns](learning.md#the-language-models)).
  On a Mac, also where they run: on the GPU (automatic, the default) or on the CPU only. A change computes the
  embeddings again once, at the next list.
- **Ranking and learning**:
    - *Explore every … papers*: how often an [exploring](daily.md#why-is-this-paper-here) paper appears (0 =
      never).
    - *Long memory* and *Short memory*: after how many days a rating counts half, in the two models Zenith mixes
      ([details](learning.md#changing-interests)); *Share of the short memory*: how much the second one
      counts.
    - *Regularisation C*: smaller makes the model smoother, less swayed by single ratings.

    **Restore the defaults** undoes your changes. The model is retrained with the new values at the next
    list.
- **Updates**: whether Zenith tells you about new versions (it asks GitHub at most once a day for the latest
  version number; nothing else is sent).
- **Problems**: **Report a problem** prepares a [problem report](faq.md#reporting-a-problem); **Show the log
  file** shows `zenith.log` in the data folder.
- **Where your data is**: the folder of your data and of the language models.
