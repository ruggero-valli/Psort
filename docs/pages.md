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

Is the ranking getting better? This page shows where the papers of each tier ended up in each list you rated:
if Zenith works, the papers to read sit near the top and the "not for me" ones near the bottom.

- **The tiles** at the top: the ranking accuracy of your latest lists (and of your first), your ratings, your
  library, and the time you spent sorting (each paper counts at most two minutes).
- **Is the ranking getting better?**: for every two papers you rated differently in a list, did the list put the
  one you liked more higher? One dot per list (hollow: ranked by your library alone, before any ratings), and
  the average of the last three lists, weighted by how many papers you rated in each. 50 % is a coin toss.
  Exploring papers are left out: their place in the list is drawn at random.
- **Where did the papers you liked land?**: the position of each paper you rated, by tier and by list. Each list
  spans the same width, from position 1 to the last paper you saw: papers you never reached leave no mark.
  Hover over a dot for the paper.
- **Per listing**: for each list, how many papers it had, how many you viewed and rated, and where the papers
  to read ended up (median and worst position, how many in the top 10 % and the top 50), and your ratings of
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
- **Where your data is**: the folder of your data and of the language models.
