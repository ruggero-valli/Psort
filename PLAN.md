# Zenith — design and roadmap

What Zenith does for its user is in the [README](README.md); what changed and when, in the
[CHANGELOG](CHANGELOG.md). This file holds the design decisions and what is left to do.

## 1. Goal and constraints

A personal arXiv sorter: fetch each astro-ph announcement, rank it by predicted interest, collect one-key
ratings, learn from them. To be released to a few astronomers on Mac, Windows and Linux, not necessarily Python
users.

- Fully local. Network only for arXiv and the one-time model download.
- Respect arXiv's terms: ≤ 1 API request / 3 s, descriptive User-Agent.
- All data in one SQLite file. Ratings are never lost; the model can always be rebuilt from them.
- Ranking a list takes < 1 s, retraining a few seconds, embedding one announcement a few seconds.

## 2. How it works

```
 arXiv (API + RSS) ──► fetch ──► SQLite (papers, lists, votes, library, embeddings, settings)
                                        │
                              embed + learn + rank
                                        │
                      FastAPI (JSON API + static pages), in the app's process
                                        │
                     pywebview window (plain HTML/JS, no build step)
```

### 2.1 Fetching
- Categories: `arxiv.categories` (default `astro-ph*`; any arXiv category, wildcards allowed). A paper belongs
  if any of its categories matches; lists hold only such papers. Changing the categories forgets which days
  were fetched completely.
- arXiv API (`cat:astro-ph* AND submittedDate:[…]`) for date ranges: includes cross-listings, full author lists,
  all categories. RSS (`rss.arxiv.org/rss/astro-ph`, one feed per archive or subcategory chosen) for the latest
  announcement: exactly its new + cross-listed papers. Single papers (imports, missing abstracts) by ID.
- One announcement holds 1–3 days of submissions. Lists are chosen by announcement, so each paper's
  announcement date is computed from arXiv's schedule (14:00 US-Eastern cutoff, Sun–Thu) and corrected by the
  RSS date when known. arXiv holidays are not modelled.
- Each paper is stored once (by arXiv ID, latest version's metadata).

### 2.2 Data
- Schema version in `PRAGMA user_version`; numbered migrations; a copy of the database is saved before each.
  Newer databases are refused.
- Lists, ratings and library imports can be excluded from training (`excluded_at`) without being deleted.
  Excluded ratings still show in History, Stats and the reading list, and still hide papers from new lists.
- Settings: `defaults.toml` + changed values in the table `settings` (so they travel with backups), edited on
  the Settings page; type and range checked. A change of the learning settings makes the model stale.
- First run: `/api/options` reports `fresh` (no list, no library) and the start screen sends the user to the
  welcome page (categories, bibliography, keywords, SPECTER2, first list), once.
- Backup: `.zenith` = zip of a consistent SQLite snapshot + `manifest.json` (app and schema version, date,
  counts); embeddings optional, the model is not included (retrained). Restore checks and migrates the file in a
  temporary folder, saves the current database, then replaces the data. Keeping the data folder in
  Dropbox/Syncthing is discouraged (SQLite + WAL does not survive file sync).

### 2.3 Ranking
- **Embeddings:** SPECTER2 (with proximity adapter; paper ↔ paper) and bge-base-en-v1.5 (short query ↔ paper:
  search, keywords), cached per paper and model as float16. Both run as ONNX with ONNX Runtime on the CPU
  (`scripts/export_onnx.py`: CLS output, weights stored as float16 and cast to float32 on load), with HF
  `tokenizers`; texts are batched by length. ~7 papers/s per model on a 20-core laptop CPU. SPECTER2 can be
  switched off (`embedding.specter2`, Settings page): the kNN and embedding features then use bge alone,
  and a model trained on another set of embeddings is retrained.
- **Cold start:** similarity to the library (kNN on both embeddings) + keywords + authors known from the library.
- **Tiers:** `1` not for me · `2` neutral · `3` interesting · `4` to read (the star). One tier per paper.
  Opening the PDF/arXiv page is not a rating.
- **Pairs:** every two rated papers of the same list in different tiers, weighted by the difference of the tier
  gains 0 / 1 / 3 / 7 (NDCG-style 2^(tier−1) − 1). Unrated papers are unlabelled, never negative (lists are
  often abandoned early).
- **Model:** linear scorer, pairwise logistic loss, L2 (`C` = 0.1). Features: library kNN similarity (SPECTER2,
  bge), both embeddings, author features (library counts of best-known / first / last author, mean tier of other
  rated papers sharing an author). Names are normalised to "family + first initial".
- **Drift:** each pair weighted by 2^(−age/T); two models (T = 730 d and 60 d) mixed 50/50.
- **Library** = imported bibliographies. It feeds the kNN and author features; it is not a tier (library
  entries belong to no list, and hundreds of them at weight 7 would drown the daily stars).
- **Retraining** happens when a new list is created and the training data changed; lists are not re-ranked
  while being read.
- **Exploration:** every 10th position holds a paper drawn at random from those ranked at least 2× deeper (+20),
  shown as "exploring"; further down, from the lower half of the papers not yet shown.
- **Search** filters the current list and keeps its order. A paper matches by author name, exact phrase, all
  query words, or bge similarity ≥ list median + 0.12. The "why" line says which rule matched.
- **"Why" line:** a keyword the paper matches (strict: ~5 % of papers), or an author among the 150 most frequent
  in the library.

### 2.4 Evaluation
`zenith-papers evaluate` cross-validates over papers: share of held-out stars in the top 10 % of their list (ranked
against the unrated rest), their median percentile, star AUC, tier correlation, pairwise accuracy; baseline:
library similarity alone. `--drop` removes feature groups (`knn`, `authors`, `specter2`, `bge`); `--models bge`
evaluates the bge-only setting.

**Baseline (R0, 9 Dec 2026, tag `v0.0.1`):** 733 rated papers (73 to read) in 7 lists, 39,610 pairs,
1,544 features. R3 must stay within noise of these numbers.

| | stars in top 10 % | star median pct | star AUC | tier ρ | pair acc |
|---|---|---|---|---|---|
| library only | 0.88 ± 0.06 | 0.020 | 0.773 | 0.414 | 0.679 |
| model C=0.1 (best) | 0.96 ± 0.06 | 0.006 | 0.906 | 0.672 | 0.888 |
| model C=0.3 | 0.95 ± 0.06 | 0.006 | 0.900 | 0.666 | 0.892 |
| model C=1.0 | 0.95 ± 0.06 | 0.008 | 0.893 | 0.657 | 0.892 |

**R3 (ONNX, same votes):** the float32 ONNX models reproduce the torch embeddings (cosine 1.00000 on 300 papers;
≥ 0.9998 with float16-stored weights), so the numbers above are unchanged. Rejected: dynamic int8 quantization
(¼ the size, 2× faster): cosine 0.97–0.99, and lower on every metric (top 10 % 0.94, AUC 0.900, ρ 0.657; library
only ρ 0.386). bge only (`--models bge`): the learned model is level (top 10 % 0.97 ± 0.04, AUC 0.909, ρ 0.676)
but the cold start is clearly worse (library only: top 10 % 0.75 ± 0.12, AUC 0.721, ρ 0.336), hence SPECTER2
stays on by default.

## 3. Release decisions
- **License:** MIT (KaTeX, vendored, is MIT). The two models are redistributed converted to ONNX on the GitHub
  release `models-1`, with their licenses and credits in the release notes (SPECTER2 Apache-2.0, bge MIT).
- **Repository:** public on GitHub; installers on GitHub Releases; no PyPI.
- **Versioning:** SemVer, `0.x` until the data format settles. The version is `zenith_papers.__version__` (`X.Y.Z.devN`
  between releases), equal to `[tool.briefcase] version` and to the tag `vX.Y.Z` (both checked); shown on the
  start screen and in Settings. Separate internal versions: DB schema (`user_version`) and model (`learn.VERSION`, retrain on mismatch).
- **Distribution:** installers built with BeeWare Briefcase by `.github/workflows/release.yml`: `.dmg` (Apple
  Silicon, macOS ≥ 14, as onnxruntime's wheels), `.msi` (per user, no admin), `.deb` (Ubuntu 24.04; system
  Python, WebKitGTK from apt). Each is installed and run with `--selftest` in CI. On a tag the workflow makes a
  draft release with the CHANGELOG section; publishing it is a manual step. Unsigned: the install guide explains
  Gatekeeper (Privacy & Security → "Open Anyway") and SmartScreen ("More info → Run anyway"). The start screen
  says when GitHub has a newer release (`updates.py`, once a day, can be switched off). `mac.yml` rebuilds the
  `.dmg` of an existing tag and adds it to the release (macOS runners are often busy). Windows: pywebview's
  window icon must be an `.ico`, so none is passed (the app has its own).
- **Docs:** user guide in `docs/` (MkDocs Material), published to GitHub Pages by `.github/workflows/docs.yml`
  (<https://ruggero-valli.github.io/Zenith/>, redirected to the owner's custom domain). `?` in the top bar opens
  the guide at the current page's section.
- **Own window:** pywebview (WebKit / WebView2 / WebKitGTK) with the server in the same process; own pages open
  in the same window, other links in the system browser, downloads through a Save dialog. The window is the only
  way to run Zenith; development uses it too (`scripts/zenith-app.sh`, `--test` for a copy of the data).
- **No PyTorch in the installers:** both models as ONNX (SPECTER2 with its adapter in the graph), run with ONNX
  Runtime on the CPU, downloaded once (440 MB, SHA-256 checked, with progress) from the release `models-1` into a
  models folder shared by all data folders (`paths.models_dir()`). The user can switch SPECTER2 off (bge only:
  220 MB, 2× faster); embeddings are cached per model. Keep only the better model once the data decides (§5).
- **Bibliography import:** BibTeX and RIS (arXiv id, DOI, ADS bibcode, title, authors, abstract, date added);
  missing abstracts from arXiv by id (OpenAlex for DOI-only: optional). Each file is a named import.
- **Moving data:** `.zenith` backup + restore (replace); readable exports as BibTeX (reading list) and CSV
  (ratings).

### 3.1 Target layout
```
pyproject.toml  LICENSE  CHANGELOG.md  README.md  docs/
src/zenith_papers/
  app.py            # pywebview window + in-process server; --browser for development
  cli.py            # zenith-papers [fetch|import|embed|train|evaluate|export|import-backup|stats]
  paths.py          # per-user data folder (platformdirs), --data-dir (replaces test mode)
  settings.py       # defaults + user settings (stored in the data folder / DB, edited in the UI)
  store/            # connection, schema, migrations, queries, backup export/import
  sources/          # arxiv.py, schedule.py, bibtex.py, ris.py
  embed/            # backend interface; onnx.py
  model/            # labels, pairs, features, ranker, evaluate
  jobs.py           # background fetch / embed / train with progress (no blocking requests)
  server/           # FastAPI routers: lists, votes, reading, training, settings, jobs, backup
  web/              # static, no build step
tests/
```

## 4. Roadmap

| # | Phase | Left to do |
|---|---|---|
| R7 ◐ | First release | 0.1.3 published (all six installers self-tested; tried by hand on Linux, Mac and Windows); left: 2–3 friends as beta, feedback through GitHub issues |
| M8 | Daily use | 2–3 weeks of tier votes; compare with the baseline; then decide the open questions below |
| P1 | Speed | int8 language models again (rejected in R3: §2.4 and §5): re-run `zenith-papers evaluate` with today's ratings; if the loss stays small, release `models-2` and re-embed |
| P2 | Size | leave sympy (from onnxruntime), huggingface_hub and hf_xet (from tokenizers) out of the installers: unused, ~45 MB of the ~350 MB installed (Briefcase cleanup); the self-test must still pass |
| P3 | Size | scikit-learn and SciPy (~180 MB installed) replaced by numpy: the logistic regression in `learn.fit`, `roc_auc_score` and `spearmanr` in `learn.evaluate`; same `zenith-papers evaluate` numbers before and after |
| U1 | Mac: key beeps | on macOS a key the page does not `preventDefault` goes back to AppKit, which beeps (`noResponderFor:`). The vote keys 1–4 beep although they work (`vote` returns before `preventDefault` in `web/app.js`), and so does any key that does nothing. Fix: `preventDefault` for the vote keys; decide whether to silence the rest too (in the page, keeping Page Up/Down and Home/End scrolling, or natively in pywebview's Cocoa window); check on a Mac |
| S2 | Stats: judging the model | try other plots and metrics (pair accuracy, stars in the first N, NDCG over the viewed part, learning curve: train on earlier lists, test on the next) and keep the ones that say most about the ranking |

Development caveat: "Zenith App" runs this checkout's code on the real data, so opening it while editing runs
half-finished code there. Use `scripts/zenith-app.sh app --test` meanwhile.

## 5. Open questions
- SPECTER2 vs bge only: decide with ≥ 1 month of tier votes (`zenith-papers evaluate --models bge`). So far: level once
  trained, SPECTER2 clearly better at cold start (§2.4); so perhaps SPECTER2 for new users and an offer to
  switch it off after a few weeks.
- int8 models: half the download (220 MB for both) and ~2× faster embedding (a day's list ~20 s instead of
  ~45 s), for a small loss on every metric, largest at cold start (§2.4). Re-evaluate with more votes, or if
  friends find the download or the wait too long. Switching means re-embedding all papers (a new release
  `models-2` and a model-version check on the stored embeddings).
- Fit the long/short memory mix on held-out votes instead of 50/50 (needs months of votes).
- If star metrics plateau: cross-list pairs (a star vs non-stars of other lists of the same weeks) and weak pairs
  "star > unseen papers far below it".
- Weight library papers by date added.
- Extra weight for the user's own papers, if they can be detected in the library.
- Merging the data of two computers used in parallel (backup/restore replaces).
