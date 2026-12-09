# Psort — personal arXiv paper sorter

A local, Benty-Fields-like tool: fetch new arXiv papers, rank them by predicted interest,
show them one at a time in the browser, collect fast votes, and learn from them.

---

## 1. Requirements

### 1.1 Functional

**Fetching**
- F1. Fetch **all `astro-ph.*` categories, including cross-listings from other archives**
  (roughly 100–200 papers per announcement day). The category list lives in config.
- F2. **Fetching is triggered by choosing a date range in the UI**: "last announcement", "last 2 days",
  "last 7 days" or a custom range. Already-stored papers are not fetched again, so repeated choices are instant.
- F3. Store each paper once (dedupe by arXiv ID; keep the latest version's metadata; flag replacements).
- F4. Store: id, version, title, abstract, full author list (ordered), categories, primary category,
  submitted/announced dates, comments, journal-ref, links.

**Sorting / learning**
- A1. Score uses title, abstract and authors.
- A2. Cold start from the `preferences` file + imported Benty Fields papers + Zotero library (§4).
- A3. Learns from votes; the ranking improves as votes accumulate.
- A4. **`preferences` becomes optional:** once the learned model performs as well without it
  (measured on held-out votes), its weight goes to zero and the file can be deleted or left empty.
- A5. Handles drift: stable core interests + niche interests that appear/fade.
- A6. Exploration, so new interests can surface.
- A7. **Partial lists:** papers you never reached are *unlabelled*, never treated as negative.
- A8. Explainable: show *why* each paper got its score.
- A9. Retraining takes seconds; it runs automatically after each session.

**Search / focus**
- S1. Type a keyword or phrase (e.g. "eccentric mass transfer", "Wolf-Rayet") and get papers ranked by
  relevance to it, either within the current list or across all stored papers.
- S2. Optionally **pin a search as a temporary interest**: it boosts matching papers in the normal ranking
  for a chosen period (e.g. 4 weeks). It is then dropped, or kept automatically if your votes confirm it.
- S3. Votes cast in search mode train the model too (tagged as search-context so the selection bias can be corrected).

**UI**
- U1. One paper per screen. Title in a **fixed position and fixed-height box**.
- U2. One keystroke votes and advances (relative voting, see §3.4):

  | Key | Action |
  |-----|--------|
  | `1` | much lower |
  | `2` | lower |
  | `3` | right where it is |
  | `4` | higher |
  | `5` | much higher |
  | `Space` | skip (no vote) |
  | `p` / `o` | open PDF / arXiv page in new tab → **"want to read"** signal |
  | `x` | undo the "opened" signal on the current paper (opened by mistake) |
  | `u` / `Backspace` | undo last vote / go back |
  | `/` | search |

- U3. Below the title: authors, categories, date, "why" line, **abstract shown by default**.
- U4. Date-range picker + fetch; progress counter ("12 / 1843").
- U5. Reading list = papers you opened (PDF or arXiv page) + papers rated "much higher". BibTeX / ID export.
  The "opened" mark is shown on the paper and can be removed (`x`, or in the reading list / history).
- U6. History of votes, editable.

### 1.2 Non-functional
- N1. Fully local; network only for arXiv and one-time model downloads.
- N2. One command to start; opens `http://localhost:PORT`.
- N3. Respect arXiv terms (API rate limit ≤ 1 request / 3 s, descriptive User-Agent).
- N4. All data in one SQLite file.
- N5. Embedding a day's papers on the GPU (RTX 4070 Laptop, 8 GB) takes seconds. The whole Zotero library takes about 1 min.
  Ranking itself takes < 1 s. A CPU fallback is kept.
- N6. Votes are never lost; the model can always be rebuilt from the vote log.
- N7. Dedicated conda/mamba env (`psort`): Python 3.11, CUDA PyTorch.

---

## 2. Architecture

```
 arXiv (API + RSS listing) ──► fetcher ──► SQLite (papers, votes, vote context, embeddings)
                                                   │
                                   embedder (background) + ranker
                                                   │
                               FastAPI backend (JSON API + static files)
                                                   │
                                 Browser UI (plain HTML/CSS/JS)
```

- **Fetching:** arXiv API (`export.arxiv.org/api/query`, `cat:astro-ph* AND submittedDate:[…]`). It matches
  cross-listings too and returns full author lists, all categories and dates. Paged at ≤ 1 request / 3 s.
  "Last announcement" uses the RSS listing (`rss.arxiv.org/rss/astro-ph`), which contains exactly the new +
  cross-listed papers of that day. Single papers (imports, missing abstracts) come from the API by ID.
- **Announcement vs. submission date:** one announcement contains papers submitted over 1–3 days
  (e.g. the Thu 3 Dec 2026 listing: submissions from 30 Nov–2 Dec). The UI's "last N days" must mean the last N
  *announcements*. The API only knows submission time, so each paper's announcement date is computed from arXiv's
  schedule (14:00 US-Eastern cutoff, Sun–Thu announcements, holidays aside) and corrected by the RSS date when available. To do in M3.
- **Backend:** FastAPI + uvicorn. **Frontend:** plain HTML/JS, no build step. **Storage:** SQLite.
- **ML:** scikit-learn (+ LightGBM later if useful), `sentence-transformers`.

### 2.1 Language models (to be compared on real votes in M4)

| Model | Size | Strength | Role |
|---|---|---|---|
| **SPECTER2** (`allenai/specter2_base` + proximity adapter) | 110M | Trained on scientific-paper citation links; best at "paper ↔ paper" similarity from title+abstract | Main paper representation for the learned model |
| **bge-base-en-v1.5** (or `bge-small` for speed) | 110M / 33M | Strong general retrieval; handles short query ↔ long abstract well | Keyword search (S1) and matching `preferences` topics to papers |
| astroBERT (`adsabs/astroBERT`) | 110M | Astro vocabulary, but not trained for sentence similarity | Only a fallback to try if the first two miss astro jargon |

Plan: SPECTER2 for paper features, bge for short-text queries (topics, searches). Both run on CPU.
Each paper is embedded once per model and cached (2 × 768 floats ≈ 6 kB per paper → ~250 MB per year of astro-ph).
Both models run on the GPU, which also makes it cheap to try larger embedding models later.

---

### 2.2 M2 results (3 Dec 2026)
- Embedding speed on the RTX 4070: SPECTER2 ~175 papers/s, bge ~235 papers/s. All 4,411 papers took 45 s;
  one listing takes < 2 s. Stored as float16 (~3 kB per paper for both models).
- The SPECTER2 adapter loads correctly. A spurious "no adapter active" warning from the `adapters` library is silenced.
- Sanity check (`scripts/m2_sanity.py`), **no votes used**: 2,253 papers from 19 listings (9 Nov–3 Dec).
  Positives: the 51 papers you marked in Benty/Zotero. Reference: the rest of the Zotero library.

  | Method | AUC | positives in top 10 % of their listing | median percentile |
  |---|---|---|---|
  | random | 0.54 | 8 % | 37 % |
  | SPECTER2 kNN (k=5) | 0.84 | 49 % | 11 % |
  | bge kNN (k=20) | 0.88 | 62 % | 8 % |
  | preferences file only | 0.90 | 65 % | 6 % |
  | **SPECTER2 + bge kNN + preferences** | **0.91** | **75 %** | **5 %** |

  Takeaways: bge does better than SPECTER2 here, but the two combine well, so both are kept as features.
  The preferences file is a strong cold-start signal, as intended.
  Caveat: the Benty positives were picked from Benty's own ranking, which may flatter similar-content methods.
  Real votes will give an unbiased measure.

### 2.3 M3 status (3 Dec 2026)
- `./run.sh` (or `python -m psort serve`) starts the server on http://127.0.0.1:8765 and opens the browser.
- Start screen: last listing / last 2 / last week (5 listings) / last 2 weeks (10) or a custom range of listing
  dates (keys `1`–`4`). Choosing one fetches what is missing, embeds it and ranks it (~7 s the first time, then
  instant). Papers already *seen* in earlier lists are hidden by default (checkbox to include them).
- Ranking is still the cold-start score from M2 (library kNN + preferences); votes are logged but not used yet (M4).
- Every display of a paper is logged (`views`, with dwell time). The "seen before" context of each vote is computed
  server-side from these views. New lists hide only papers you voted on or starred: a paper that was only
  displayed (skipped, tab closed) comes back.
- "Why" line: preference topics are chosen by raw bge similarity (> 0.08 above the topic's background), not by
  level weight. With level weighting, L4 topics appeared on every binary paper.
- Tested in headless Chromium: title position constant across papers; vote / skip / back / back+undo / re-vote /
  open / un-open / search / resume / reading list all work and log correctly; no console errors; TeX renders
  via a local KaTeX copy (web/vendor/katex, v0.19.1).
- Known limits: arXiv holidays are not modelled; the title box is sized for 3 lines (longer titles shrink).

### 2.4 M4 results (3 Dec 2026, 311 votes in one list, 43 stars)
- Pairs from relative votes (`psort/learn.py`): each vote is a target shift (1→−2 … 5→+2, star +1.5). For c shown
  above d: t(c) > t(d) ⇒ c > d (confirms the shown order); t(d) > t(c) ⇒ d > c only if d was close enough to
  overtake (10 positions per step, 40 for two steps, …); equal targets ⇒ no pair. 311 votes → 23k pairs.
- Model: linear scorer, pairwise logistic loss (L2, C = 0.3). Features: kNN similarity to the library
  (SPECTER2, bge) + SPECTER2 and bge embeddings. 5-fold cross-validation over papers:

  | | correlation with vote targets | star AUC (voted papers) | overturn acc | confirm acc |
  |---|---|---|---|---|
  | cold start (M3) | 0.43 | 0.88 | 23 % | 99 % |
  | learned model | **0.58** | **0.93** | **83 %** | 96 % |

  "Overturn" = pairs where you said a lower paper should be above a higher one (corrections); "confirm" = pairs
  that agree with the shown order.
- Ablation: dropping the **preference topics** does not hurt (0.590 vs 0.582): with votes and the library, the
  `preferences` file no longer adds information (A4 met). The model therefore does not use it; it is kept for
  the very first ranking (no votes) and for the topic names in the "why" line. The library kNN features matter
  most (star AUC 0.93 → 0.86 without them); bge > SPECTER2.
- Integration: the model file sits next to the DB (`data/psort_model.npz`; test mode has its own). It is retrained
  automatically (~4–7 s) when a new list is opened and votes/stars changed. Lists record the model version.
  `python -m psort evaluate [--drop …]` reruns the comparison; `python -m psort train` retrains by hand.
- Caveat: all votes come from one list and one day; time decay / drift handling is M5.

### 2.5 M5/M6 status (3 Dec 2026)
- **Author features** (`psort/authors.py`): names are reduced to "family + first initial" ("Selma E. de Mink" →
  `de mink s`, accents removed, particles kept; for big collaborations the first 20 + last 5 authors). Six
  features: log number of library papers for the best-known / first / last author, number of known authors,
  and the decay-weighted mean vote target of *other* voted papers sharing an author (leave-one-out, shrunk
  towards 0; in cross-validation computed from training-fold votes only) + how many there are.
  Result on 311 votes: star AUC 0.939 with vs 0.937 without, correlation 0.59 both: a small gain for now. It should grow
  with more votes (the vote features need repeated authors). The "why" line shows the author with the most
  library papers (≥ 3).
- **Benty Fields list dropped** from the library (and from `import`): its 50 papers came from the same week as
  the first votes, so they leaked into the evaluation. Without it: cold start correlation 0.43 → 0.33, star AUC
  0.88 → 0.81; learned model 0.59 → 0.58, star AUC 0.94 → 0.93. The earlier numbers were optimistic, and the model is barely affected.
  The library is now the Zotero export only (1,750 papers).
- **Changing interests**: each pair is weighted by 2^(−age/T), age = time of the later of its two votes. Two
  models (T = 730 d and 120 d; short memory 60 d since 6 Dec) are trained and their scores mixed 50/50 (`[learning]` in config.toml). The
  mix is fixed, not fitted: with one week of votes there is nothing to fit it on (revisit after ~3 months).
- **No re-ranking during a session**: the model is retrained only when a new list is created.
- **Reading list**: bulk select; "Mark as read" (`opens.archived_at`) hides papers but keeps the star as a
  training signal; "Remove star" (`opens.undone_at`) withdraws it. Read papers can be shown and restored.
- **History** (`/history`): all votes, newest first, filter by text / vote / starred, change or remove a vote
  (a changed vote keeps its original list and position), toggle the star.
- **Stats** (`/stats`): per listing, where starred / up-voted / much-lower papers landed (dot strips),
  median star position, share of stars in the top 10 % and top 50, exploration votes, model info.
- **Desktop launcher**: `scripts/install-desktop.sh [--desktop]` installs `psort.desktop` (applications menu,
  optionally the Desktop). It starts the server in the background if needed (`data/server.pid`, log in
  `data/server.log`) and opens the browser; right-click → "Stop Psort server".

### 2.6 Tier voting (6 Dec 2026), replaces the relative voting of §3.4
- **Why:** a list is read from the top and often abandoned early. A paper to read that sinks is much worse than
  an uninteresting one that rises. Relative votes treated every misplacement alike, a star only added +1.5 to the
  target, and a paper could not "jump" more than 40–150 places, so a star at #120 was never pulled to the top.
- **Tiers:** `1` not for me · `2` neutral · `3` interesting · `4` to read (= the star). Opening the PDF/arXiv page is not a rating.
  One tier per paper: a vote removes the star; a star keeps the vote underneath (it counts again if unstarred).
- **Pairs:** every two rated papers of the same list in different tiers, weighted by the difference of the tier
  gains 0 / 1 / 3 / 7 (NDCG-style 2^(tier−1) − 1) × time decay. No reach limit. `C` 0.3 → 0.1 (pair weights are ~3×
  larger, so the regularisation stays about the same).
- **Migration (schema 1, `PRAGMA user_version`):** old votes 1, 2 → 1; 3 → 2; 4, 5 → 3, original in
  `votes.orig_vote`, a copy of the old database is saved first. Basis: of the 527 relative votes, no paper voted
  1 or 2 was ever starred, 14 % of the 3s and 44 % of the 4s were.
- **Evaluation** (`psort evaluate`) now measures what the tiers aim for: share of held-out stars in the top 10 % of
  their list (ranked against the unrated rest), their median percentile, star AUC, tier correlation.
  On the 527 old votes (4 lists, 50 stars), relative and tier training are level within noise: stars in top 10 %
  0.96 ± 0.05 vs 0.96 ± 0.05, star AUC 0.91 vs 0.91; library similarity alone 0.90 / 0.75. The old votes were cast
  with the relative meaning, so the real test is new tier votes.
- **Removed:** preference-topic features of the learned model (always dropped since M4), `pinned_searches`
  (never implemented), Benty migration, `--config`, `fetch --force`, `train --C`, `embed --model`,
  `scripts/m2_sanity.py`, `scripts/import_zotero.py` (one-off, in git history), `web/logo_proposals.html`,
  unused dependencies (lxml, beautifulsoup4, feedparser, requests).
- **Tests** (`tests/`, 55, ~4 s, offline): a synthetic world (120 papers, 30-paper library, fake embeddings with a
  hidden interest direction) checks fetching/parsing, schedule, storage and migration, cold ranking, search,
  exploration, labels/pairs/training/evaluation, and every API endpoint.

## 3. Sorting algorithm

### 3.1 Overview

```
score(p) = model(p)  +  w_prior · prior(p)  +  Σ_pinned_searches  w_s(t) · sim(p, s)  (+ exploration)
```

- `model(p)`: learned ranker (§3.3), trained on pairwise preferences from votes.
- `prior(p)`: from `preferences` (§3.2).
- `w_prior` is **not** a fixed schedule. It is fitted on held-out recent votes at each retrain. When the
  model alone ranks as well as model+prior, `w_prior → 0`, and the UI shows "preferences file no longer used".
  This meets A4 automatically. Reason: the prior was only scaffolding.
- Pinned searches (S2) add a temporary boost with a weight that fades over their lifetime.

### 3.2 Prior from `preferences`
- Each topic line is embedded with bge. Each paper gets `S_prior = Σ level_weight · soft_threshold(similarity)`,
  plus exact/fuzzy keyword hits (title > abstract).
- The per-topic similarities are also fed **as features** to the learned model. This way the model learns which
  listed topics actually predict your votes, and keeps that knowledge after the file is gone.

### 3.3 Learned ranker
Features: SPECTER2 embedding · TF-IDF of title+abstract · hashed author names (first/last-author boost)
· topic similarities · primary/cross-list categories.

Training signal: **pairwise preferences** ("paper A > paper B") derived from votes (§3.4), plus absolute
positives from opened papers (§3.4b), the Zotero library and Benty Fields imports (§4). Model: pairwise logistic regression (RankNet-style linear model).
This is simple and robust with a few hundred votes. Upgrade to LightGBM LambdaRank later if the data supports it.

Drift: each pair is weighted by `2^(−age/T)`. There are two models, long memory (T ≈ 2 yr) and short memory
(T ≈ 2 months), and their mix is fitted on recent held-out votes.

### 3.4 Relative voting — design (superseded by tiers, §2.6)

You vote on where a paper should sit **relative to the papers already seen in this list**. The list is
shown in descending score, so every paper you have seen ranks above the current one.

How each key becomes training pairs (current paper = *c*, at position *k*):

| Key | Pairs generated |
|---|---|
| **5 much higher** | *c* > most seen papers above it (all of them except those you rated "much higher" yourself); *c* > all unseen papers below |
| **4 higher** | *c* > the last few (e.g. 3–5) seen papers just above it, except those you voted 4/5; *c* > papers below |
| **3 right where it is** | *c* < papers above that you voted ≥3; *c* > the next unseen papers below (weak weight) |
| **2 lower** | *c* < seen papers above it; *c* < some unseen papers below (weak) |
| **1 much lower** | *c* < everything (strong negative; treated like an absolute "not interested") |

**Why this is a good idea:**
- It is exactly the signal a ranker needs: it measures the model's *error* at the current position, so each vote
  corrects the ranking where it is wrong. Votes on papers the model already placed correctly are cheap and quick ("3").
- It is relative to the same day's list, so it automatically adjusts for strong vs. weak days.
  An absolute scale would drift: a paper you'd call "good" on a quiet day you'd call "meh" on a busy one.
- 5 keys are as fast as any absolute scale.

**Risks and how the plan handles them:**
- *Labels depend on the ranking you were shown.* The same paper would get "4" at position 50 and "3" at position 5.
  → Store the **full context** of each vote: list id, position, ids of papers seen before it. Pairs are
  rebuilt from this log at each retrain, never from the raw key alone.
- *Early in a list there are few seen papers to compare to* (at position 1, "higher" means nothing).
  → At the top of the list, 4/5 map to absolute positives and 1/2 to absolute negatives.
- *"Lower" refers to unseen papers.* → These pairs get a lower weight, and only use papers with a much higher
  model score than the current one.
- *Ambiguity in "much".* "Much higher" means roughly "should be in the top few of the day". "Much lower" means "don't show me this kind of paper".

### 3.4b "Opened" = want to read
Opening the PDF or arXiv page is the **strongest positive signal**: you can only read a few papers, so opening one
means "this belongs at the top". It is absolute (independent of position) and goes into the reading list.
- Logged when the link is clicked, with a timestamp. Pressing `x` (or removing it in the history) undoes it.
- Opening and voting are independent: an opened paper you also rate "lower" (e.g. you opened it and it turned out
  disappointing) gives a mixed signal. The vote, which comes later, takes precedence.
- Opening the same paper again later (e.g. from the reading list) is not counted again.

### 3.5 Partial lists and position bias
- Papers below where you stopped are **unlabelled**, never negative. Where you stop is not used as a signal
  (it says more about your time that day than about the papers).
- You only see papers the model already ranks highly (*position bias*). Countermeasures:
  - **Exploration slots:** ~5–10 % of the top 50 are uncertain or novel papers, marked "exploring".
  - Their votes are up-weighted (inverse propensity) because they are the only unbiased look at the rest of the list.
- **Implemented (3 Dec 2026):** every 10th position of a daily list (`explore_every` in config.toml) holds a paper
  drawn at random from those originally ranked at least 2× deeper (+20). It shows an "exploring · originally ranked
  #N" badge, and `list_items.explore` marks it. Further down, where no paper is that deep, it is drawn from the lower half
  of the papers not yet shown, so exploration runs to the end of the list. Search lists keep the exploration
  papers of their parent list.
- Optional "quick skim" mode: show only titles, 10 at a time, to cover more of the list faster.

### 3.6 Search mode
- Search always works **within the current list** and **filters** it. A paper matches if its title/abstract
  (1) contain the exact phrase, (2) contain all the query words, or (3) are clearly closer in meaning than the rest
  of the list (bge similarity ≥ list median + 0.12), or (0) an author's name matches. The matches keep the
  **interest order of the list they come from**, so a relative vote means the same as in the list itself.
  The "why" line says which rule matched.
- The term stays in the search box (highlighted) with × to cancel; × returns to the list at the same position.
- Votes on search results are tagged by their list (`kind = search`), so the selection bias can be corrected.
- Still to do (M5): "pin" a search as a temporary interest.

---

## 4. Training data

Raw exports were parsed once and archived in `data/raw_imports_2026-12-03.tar.gz`
(the Benty pages cannot be downloaded again). The `Training data/` folder has been removed.

### 4.1 Benty Fields → `data/benty_training.jsonl` (50 papers, Nov–Dec 2026)
- Parsed by `scripts/import_benty.py`: arXiv ID, title, authors, abstract (TeX as `$…$`), authors' comments.
- Benty truncates author lists to 8 (flagged `authors_truncated`) and doesn't record *why* a paper is listed
  (vote / thumbs-up / library / PDF click). So:
  - all entries are **positives**, and recent ones, so they count fully for the short-memory model;
  - full metadata is re-fetched from arXiv by ID when they are loaded into the DB.
- The other astro-ph papers announced on the same days are *weak* negatives (probably seen and skipped)
  and get a low weight.

### 4.2 Zotero library → `data/zotero_library.jsonl` (1,753 papers)
- Parsed by `scripts/import_zotero.py` from MODS XML: title, authors (family/given), abstract, year, journal,
  DOI, arXiv ID, ADS bibcode, tags, and `date_added_approx` (Zotero "accessed" date, 2021–2026).
- Coverage: abstract 1,500 · DOI 1,567 · ADS bibcode 1,320 · arXiv ID 293 · date added 1,722.
- Role: a **large set of positives for long-term interests**, used by the long-memory model and as a strong prior.
  This makes the `preferences` file even less necessary.
  - Time weight uses `date_added_approx`, not publication year: a 1971 classic added in 2024 is a 2024 interest.
  - Your tags (BBH, binary star, POPIII, tides, common envelope…) give extra hints about topics.
    They may be used later to label topic clusters in the "why" line.
- No negatives in a library, so it is paired with random astro-ph papers as weak negatives, and votes take over over time.
- Missing abstracts (~250): fetched from arXiv where an arXiv ID exists. The rest are used with title + authors only.

### 4.3 Bootstrap voting
Fetch the last ~2–4 weeks, rank with prior + Benty + Zotero, and vote in the normal UI for ~30–45 minutes.
Exploration is turned up for this session so the labels cover more than the current guess.

---

## 5. Evaluation

- **Offline**, chronological split: NDCG@20, recall@50 of opened / "much higher" papers, pairwise accuracy on
  held-out pairs. Baselines: random, prior-only, model-only, combined. A change is kept only if it improves these.
- **Online** (stats page): for each paper you open or rate 5, where did the model initially rank it?
  This should trend toward the top. Also tracked: fraction of votes that are "3" (higher = model already right).
- **Prior removal check:** model-only vs. combined on held-out votes, recomputed at each retrain (drives A4).
- **Drift simulation:** inject a synthetic new interest and measure how many days until it reaches the top 20.

---

## 6. Project layout (current; the release target is in §9.2)

```
Psort/
├── PLAN.md  README.md  CHANGELOG.md  LICENSE  pyproject.toml
├── environment.yml         # conda env "psort" (CUDA PyTorch; installs psort itself editable)
├── run.sh                  # start the server in the psort env, on the project's data/
├── scripts/                # desktop launcher (Linux): psort-launch.sh, install-desktop.sh, psort.desktop.in
├── src/psort/
│   ├── __main__.py         # CLI: [--data-dir] fetch / import / embed / serve / train / evaluate / stats / export / restore
│   ├── paths.py            # per-user data folder, --data-dir / PSORT_DATA_DIR, test sandbox
│   ├── config.py           # settings: defaults.toml + the user's values in the DB (table settings)
│   ├── defaults.toml       # arXiv categories, exploration, learning half-lives and C, dev port
│   ├── db.py               # schema (PRAGMA user_version) + migrations, upsert, DOI merge
│   ├── fetch.py            # arXiv API (date range) + RSS (last announcement) + by-ID
│   ├── schedule.py         # announcement calendar
│   ├── imports.py          # Zotero .jsonl and .bib/.ris files → library
│   ├── bibfiles.py         # BibTeX / RIS reader and BibTeX writer
│   ├── backup.py           # .psort export / restore (also from a plain psort.sqlite)
│   ├── embed.py            # SPECTER2 + bge, cached as float16
│   ├── authors.py          # name normalisation, library author counts
│   ├── ranker.py           # cold-start score, "why", search, exploration
│   ├── learn.py            # tier labels, pairs, features, pairwise model, evaluation
│   ├── server.py           # FastAPI JSON API + static pages
│   ├── jobs.py             # background tasks with progress (new list, import, retrain)
│   ├── app.py              # the app window (pywebview) + in-process server
│   └── web/                # index (paper view), reading, history, stats, training; plain JS, vendored KaTeX
├── prototype/              # R1 packaging prototype (Briefcase + pywebview)
├── tests/                  # offline tests on a synthetic world (conftest.py); tests/data: old schema
└── data/                   # (git-ignored) the developer's data folder: psort.sqlite (+ .bak copies), model, imports
```

---

## 7. Milestones

| # | Milestone | Done when |
|---|---|---|
| M0 ✅ | Setup | conda env, layout, git repo; Benty + Zotero import |
| M1 ✅ | Fetcher + DB | Fetch any date range of astro-ph (+ cross-lists); Zotero loaded into the DB with metadata/abstracts completed |
| M2 ✅ | Embeddings | SPECTER2 + bge embeddings (GPU) cached for all papers incl. Zotero; timing measured |
| M3 ✅ | UI v1 | One-paper view, date-range selector that triggers fetch, all keys, votes + opens logged with context, undo, search |
| M4 ✅ | Ranker v1 | Prior + pairwise model; offline evaluation; compare model choices; bootstrap voting session |
| M5 ◐ | Drift, exploration | ✅ two-timescale model, exploration slots, author features; ⏳ fitted mix weight (needs months of votes) |
| M6 ◐ | Daily polish | ✅ reading list (bulk), history, stats page, desktop launcher; ⏳ BibTeX/CSV export of ratings |
| M7 ✅ | Tiers + cleanup + tests | tier voting (§2.6) in backend and UI, migration with backup, star metrics in `evaluate`, dead code removed, 55 unit tests (all 7 injected bugs caught); headless-Chromium check of paper view, history, stats and reading list (15 checks, no console errors); real DB migrated 6 Dec (backup `data/psort.sqlite.schema0.bak`) |
| M7b ✅ | Release groundwork (offline, 6 Dec) | MIT `LICENSE` (+ KaTeX's), `pyproject.toml` (wheel builds), version `0.1.0.dev0`, `CHANGELOG.md`; schema 2 (§9.4); `.bib`/`.ris` import as batches; Training data page (exclude lists / ratings / imports, model card, retrain now); `.psort` backup + restore; BibTeX / CSV exports; 78 tests; click-through in headless Chromium on a copy of the real DB: 19 checks (tiers, list/import switches, retrain, .bib upload, backup download + restore, history exclusion, BibTeX export), no console errors |
| M8 | Iterate | 2–3 weeks of daily use with tiers; compare star metrics with the relative-vote baseline (§2.6) |
| R1–R7 | Release to friends | see §9 |

Pinned searches (S2) were dropped from scope (never used; the table was removed in schema 1).

---

## 8. Open questions
- Whether your own papers (if any are in the library) should get extra weight, and whether they can be detected.
- SPECTER2 vs bge only: decide when there is enough data (≥ 1 month of tier votes); `psort evaluate --drop specter2`
  gives the comparison. Until then the user chooses (§9).
- Cross-list pairs (a star vs non-stars of *other* lists of the same weeks) and weak pairs "star > unseen papers far
  below it": possible next steps for the tier model if the star metrics plateau.
- Merging the data of two laptops used in parallel (§9.5): postponed; export/import (replace) comes first.

---

## 9. Release to friends (plan of 6 Dec 2026)

Audience: a few astronomers (astro-ph default is fine), on Mac, Windows and Linux, not necessarily Python users.
Approach: **restructure, not rewrite.** The tested core (fetch, schedule, labels/learning, ranking, exploration)
moves into a new package skeleton; what changes is everything around it (packaging, paths, settings, launch,
onboarding). The 55 tests and the `evaluate` numbers of §2.6 are the regression net.

### 9.1 Decisions
- **License:** MIT (KaTeX, vendored, is MIT too; bge MIT and SPECTER2 Apache-2.0 are downloaded, not redistributed).
- **Repository:** public on GitHub; releases (installers) on GitHub Releases; no PyPI.
- **Versioning:** SemVer, `0.x` until the data format settles; version from the git tag (`vX.Y.Z`) shown in the app;
  `CHANGELOG.md`. Separate internal versions: DB schema (`PRAGMA user_version`, numbered migrations, backup first,
  already in place) and model version (`learn.VERSION`, retrain on mismatch, already in place).
- **Distribution:** standalone installers, built by GitHub Actions on each tag: `.dmg` (Mac), `.msi`/`.exe`
  (Windows), `.deb` (Linux; AppImage optional). Tool: BeeWare Briefcase (fallback: PyInstaller). Unsigned at first:
  the install guide explains Gatekeeper (System Settings → Privacy & Security → "Open Anyway" on macOS 15+; "right-click → Open" before) and SmartScreen ("More info → Run anyway").
  The app checks GitHub Releases at start and says when an update exists.
- **Own window, not the browser:** pywebview (WebKit on Mac, WebView2 on Windows, WebKitGTK on Linux) shows the
  existing HTML/JS; the server runs in the same process, so closing the window ends everything. PDF/arXiv links
  open in the system browser. `--browser` stays for development.
- **No PyTorch in the installers:** both models converted to ONNX (SPECTER2 with its proximity adapter merged,
  exported once and hosted on a GitHub Release; bge from existing ONNX exports), run with ONNX Runtime on CPU
  (installer ~200 MB instead of 1–2 GB). The user chooses "bge only (faster)" or "SPECTER2 + bge" in Settings;
  embeddings are cached per model, so switching only embeds what is missing. Keep only the better one once the
  data decides (§8).
- **Bibliography import:** BibTeX (`.bib`, exported by Zotero, Mendeley, JabRef, BibDesk, Paperpile, ADS, Google
  Scholar), then RIS. Fields: arXiv id (`eprint`/`arxivid`), DOI, ADS bibcode, title, authors, abstract, date added
  (`date-added`/`timestamp`/`urldate`). Missing abstracts from arXiv by id (OpenAlex for DOI-only: optional).
  **Imported papers are the library, not a tier:** they feed the library-similarity and author features (the whole
  ranking at cold start, the strongest features later). Not "to read" (that tier means *now*; hundreds of old
  entries at weight 7 would drown the daily stars) and not "interesting" either (tiers only compare papers of
  the same list, and an old entry is in no list). Possible refinement: weight library papers by date added.
  Each import is a named batch (so it can be excluded, §9.4).
- **Export / move to another laptop:** one file `psort-backup-YYYY-MM-DD.psort` = zip of a consistent SQLite
  snapshot (backup API) + `manifest.json` (app version, schema version, date, counts). Embeddings optional
  (~150 MB per year of astro-ph; recomputed in minutes otherwise); the model is not exported (retrains in seconds).
  Import *replaces* the data after backing up the current one; refuses a backup from a newer Psort; migrates an
  older one. Separate readable export of ratings / reading list as BibTeX and CSV. Not recommended: keeping the
  data folder in Dropbox/Syncthing (SQLite + WAL gets corrupted by file sync).

### 9.2 Target layout
```
pyproject.toml  LICENSE  CHANGELOG.md  README.md  docs/
src/psort/
  app.py            # pywebview window + in-process server; --browser for development
  cli.py            # psort [fetch|import|embed|train|evaluate|export|import-backup|stats]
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

### 9.3 Phases (next steps, in order)
| # | Phase | Done when |
|---|---|---|
| R0 ✅ | Baseline | a few days of real tier votes; current state tagged `v0.0.1`; `evaluate` numbers recorded (§9.6) |
| R1 ◐ | Packaging prototype | a hello-world pywebview + FastAPI app built by GitHub Actions into `.dmg`, `.msi`, `.deb`, and started on each OS (friends test Mac/Windows). Done first: the riskiest part |
| R2 ✅ | Skeleton | (LICENSE, pyproject, version, changelog done) `src/` layout, web/ inside the package, per-user data folder, settings, background jobs with progress, import of the current `data/psort.sqlite`; tests run on Linux/Mac/Windows in CI |
| R3 | Embeddings | ONNX for both models, model choice in Settings, no torch; `evaluate` within noise of R0 |
| R4 | Onboarding | (import itself done, §9.4) first-run wizard: arXiv categories (astro-ph default), `.bib`/`.ris` import, keywords (editor done: Training data page, schema 3), fetch the last week |
| R5 ✅ | Data control | (done, §9.4) export/import backup + BibTeX/CSV export (§9.1); **Training data page**: sessions and import batches with include/exclude toggles (reversible, `excluded_at`), single ratings excluded or deleted, model card (trained when, on what, metrics, "retrain now"); absorbs the History page |
| R6 | Docs | README quickstart; user guide (MkDocs on GitHub Pages): install, first run, **tiers**, reading list, search, exploration, stats, training data, backup, privacy, FAQ; in-app `?` help overlay |
| R7 | Release 0.1.0 | installers on GitHub Releases, update check, 2–3 friends as beta, feedback through GitHub issues |

### 9.4 Done ahead of the restructure (6 Dec 2026, offline)
- **Schema 2** (migrated automatically, copy saved first): `imports` table (one row per bibliography file; the
  existing Zotero library became import 1); `library` keyed by (paper, import); `excluded_at` on `lists`, `votes`,
  `opens`, `library`, `imports`; view `active_library` (entries that count). Exclusions only affect training and
  ranking: excluded ratings still show in History, the reading list and Stats, and still hide papers from new lists.
  `training_signature` includes them, so any change triggers a retrain. Newer databases are refused.
- **`psort/bibfiles.py`**: BibTeX reader (macros, `#` concatenation, braces/quotes, `@comment`) and RIS reader,
  standard library only; LaTeX accents to Unicode, `$math$` kept for KaTeX; arXiv ids from eprint/url/note, DOIs,
  date added (`date-added`, `timestamp`, `urldate`, `added-at`, RIS `Y2`); BibTeX writer.
- **`psort/backup.py`**: `.psort` = zip of a consistent snapshot + manifest; embeddings optional; restore checks
  and migrates the file in a temporary folder first, saves the current database, then copies page by page into the
  live database (safe while the app runs); the model file is deleted (retrained). Missing embeddings are computed
  when the next list is opened.
- **Training data page** (`/training`): model card (stale flag, "Retrain now"), lists with tier counts and an
  on/off switch, imports with on/off and remove, add a bibliography, backup / restore, exports.
- **Caveat found:** the desktop launcher restarts the server whenever `psort/` changed, so opening Psort while code
  is being edited runs the half-finished version (it migrated the real DB to schema 1 and 2 this way; both
  migrations were correct and backed up). During development, use `./run.sh --test` or close Psort.

### 9.6 R0 baseline (9 Dec 2026, tag `v0.0.1`)
`psort evaluate` on 733 rated papers (73 to read) in 7 lists: 527 converted relative votes (4 lists, 3–4 Dec) and
185 tier votes (3 lists, 6–8 Dec); 39,610 pairs, 1,544 features. R3 (ONNX) must stay within noise of these numbers.

| | stars in top 10 % | star median pct | star AUC | tier ρ | pair acc |
|---|---|---|---|---|---|
| library only | 0.88 ± 0.06 | 0.020 | 0.773 | 0.414 | 0.679 |
| model C=0.1 (best) | 0.96 ± 0.06 | 0.006 | 0.906 | 0.672 | 0.888 |
| model C=0.3 | 0.95 ± 0.06 | 0.006 | 0.900 | 0.666 | 0.892 |
| model C=1.0 | 0.95 ± 0.06 | 0.008 | 0.893 | 0.657 | 0.892 |

Level with the relative-vote numbers of §2.6; three tier lists are too few to tell the two apart (that is M8).

### 9.7 R1 status (9 Dec 2026)
- `prototype/`: app `psorthello` (Briefcase config in `prototype/pyproject.toml`): FastAPI on a free localhost port
  in a thread, pywebview window, SQLite in the per-user data folder (platformdirs), arXiv link and button that
  should open the system browser. `--selftest` opens the window, waits until the page has reached the API, writes
  `selftest.txt` to the data folder and exits 0/1.
- Works from source on Linux (WebKitGTK, mamba env `psort-pack`). WebKitGTK's DMA-BUF renderer is switched off
  (`WEBKIT_DISABLE_DMABUF_RENDERER=1`): it fails on some GPUs and can leave the window blank.
- `.github/workflows/r1-prototype.yml`: builds `.deb` (Ubuntu 24.04), `.dmg` (Apple Silicon only), `.msi`, then
  installs each and runs `--selftest`. Needs the repository on GitHub.
- ✅ CI: all three installers build, install and pass `--selftest`.
- ✅ Mac by hand (9 Dec 2026, Apple Silicon, `.dmg` downloaded with the browser): Gatekeeper refuses the
  unsigned app, *Open Anyway* in Privacy & Security starts it; opens fast; "Server reached. Start number 1";
  link and button open the system browser; closing the window ends the process; second start says 2.
  The `.dmg` and app showed Briefcase's default bee icon: `prototype/icons/` now holds Psort's logo.
- ⏳ Windows `.msi` by hand (SmartScreen dialog, link opening); Mac: check the logo on the next build.

### 9.8 R2 status (9 Dec 2026, merged into `main`; daily use switched to the app window)
- ✅ `src/` layout, `web/` inside the package (wheel checked: pages, KaTeX, `defaults.toml` included);
  torch & co. are the optional extra `embed`.
- ✅ Per-user data folder (`paths.py`; no platformdirs needed), `--data-dir` / `PSORT_DATA_DIR`; `serve --test`
  copies the database to `test/` inside the data folder. `run.sh` and the launcher use the project's `data/`.
- ✅ Settings: `defaults.toml` + table `settings` (schema 4), validated against the defaults' types;
  `GET`/`PUT /api/settings`, in effect without a restart. No settings page yet (R4 wizard / Training page).
- ✅ Import of an existing database: `psort --data-dir NEW restore OLD/psort.sqlite` (read-only on the source,
  checked and migrated in a temporary folder). Tried on a copy of the real data: 712 votes, 73 stars, all
  embeddings.
- ✅ Tests on Linux / macOS / Windows × Python 3.11 / 3.12 (`.github/workflows/tests.yml`); `tests/data/` was
  git-ignored by mistake (the `data/` rule) and is now tracked.
- ✅ The app window (`app.py`, ahead of R3/R7): pywebview, server in the same process on a free port;
  `web/desktop.js` sends own pages "in a new tab" to new windows, other links to the system browser, downloads
  to a Save dialog. `psort` without a command opens it. Dev install on Linux: conda `pygobject` + `gtk3` in the
  psort env, WebKitGTK typelibs from the system (`scripts/psort-app.sh` sets `GI_TYPELIB_PATH`); conda's
  gdk-pixbuf reads no SVG, so the window icon is `logo.png`. Exit with `os._exit` (a normal exit can crash in
  GTK while the server thread runs).
- ✅ Background jobs with progress (`jobs.py`; `POST /api/jobs/{list,train,import}`, `GET /api/jobs/<id>`):
  stage + counts + bar in the busy indicator (`web/busy.js`, shared by all pages). The direct endpoints stay
  for the CLI and tests. Real run on a copy of the data: latest listing, 135 papers fetched, embedded
  (GPU), model retrained and ranked in 24 s. The import endpoint was `async` and ran the import on the event
  loop, holding up every other request; it now runs in a thread.
- Daily data moved to the per-user folder (`~/.local/share/psort`) with `restore data/psort.sqlite`; the
  project's `data/` (schema 3) stays as it was and is used only by `./run.sh` from now on.
