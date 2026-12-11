"""Learn a ranking from your tier votes, with author features and time weighting.

Labels. Every paper you rated gets a tier:
    1 not for me · 2 neutral · 3 interesting   (vote keys 1–3)
    4 to read                                  (star: key 4, the ☆ button or key s)
A star overrides a vote.

Training signal: pairs "a should rank above b" between rated papers of the same list, for every two
papers in different tiers. A list is read from the top and may be abandoned early, so a paper to read
that sinks is far worse than an uninteresting one that rises. Each pair is therefore weighted by the gain
difference of its tiers (gains 0, 1, 3, 7: like NDCG's 2^tier − 1): "to read" above "not for me" counts 7×
as much as "neutral" above "not for me".

Features per paper
  knn      similarity to the library (Zotero): mean of the 20 most similar, SPECTER2 and bge
  authors  library affinity: max / first / last author's number of library papers, number of known authors;
           vote affinity: mean tier of *other* rated papers sharing an author, and how many there are
  specter2, bge   the embeddings themselves

Model: linear scorer, pairwise logistic loss (logistic regression on feature differences, L2).
Changing interests: every pair is also weighted by 2^(−age / half-life). Two models are trained, with a long
and a short half-life, and their scores are mixed (config [learning]).
"""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import authors as A
from . import embed

STAR = 4                                  # tier of a starred paper; votes are tiers 1..3
GAIN = {1: 0.0, 2: 1.0, 3: 3.0, 4: 7.0}   # 2^(tier − 1) − 1
CENTER = 2                                # "neutral": author-vote features are tiers relative to it
K = 20
N_AUTH = 6
VERSION = "m7"                            # m7: embeddings of the int8 models

DEFAULTS = {"C": 0.1, "half_life_long_days": 730, "half_life_short_days": 60, "short_weight": 0.5}


def settings(cfg=None):
    s = dict(DEFAULTS)
    s.update((cfg or {}).get("learning", {}))
    return s


def _unit(m):
    return m / np.linalg.norm(m, axis=1, keepdims=True).clip(1e-9)


def _now():
    return datetime.now(timezone.utc)


def _age_days(iso, now):
    return max(0.0, (now - datetime.fromisoformat(iso)).total_seconds() / 86400)


# ------------------------------------------------------------------ training data

def labels(con, include_excluded=False):
    """{list_id: {paper_id: (tier, labelled_at)}} for every rated paper (active vote and/or star).

    A paper belongs to the list it was voted in (else the one it was starred in); stars made outside a
    list (reading list, history) count in the list of the paper's vote, or not at all.
    Ratings and lists excluded from training are left out unless `include_excluded`.
    """
    ex = "" if include_excluded else " AND excluded_at IS NULL"
    out, where = {}, {}
    for lid, pid, vote, t in con.execute(
            "SELECT list_id, paper_id, vote, created_at FROM votes "
            f"WHERE undone_at IS NULL AND list_id IS NOT NULL{ex} ORDER BY id"):
        if pid in where:                       # a newer vote replaces an older one
            out[where[pid]].pop(pid, None)
        where[pid] = lid
        out.setdefault(lid, {})[pid] = (vote, t)
    for pid, lid, t in con.execute(
            f"SELECT paper_id, list_id, MIN(created_at) FROM opens WHERE undone_at IS NULL{ex} GROUP BY paper_id"):
        lid = where.get(pid, lid)
        if lid is not None:
            out.setdefault(lid, {})[pid] = (STAR, t)
    if not include_excluded:
        for (lid,) in con.execute("SELECT id FROM lists WHERE excluded_at IS NOT NULL"):
            out.pop(lid, None)
    return {lid: d for lid, d in out.items() if d}


def pairs_from_labels(items):
    """[(better, worse, when, weight)] for every two papers of one list in different tiers.
    `when` = the later of the two labels (when the comparison became known)."""
    items = sorted(items.items(), key=lambda kv: -kv[1][0])
    out = []
    for i, (a, (ta, wa)) in enumerate(items):
        for b, (tb, wb) in items[i + 1:]:
            if ta > tb:
                out.append((a, b, max(wa, wb), GAIN[ta] - GAIN[tb]))
    return out


def all_pairs(con, lab=None):
    pairs = []
    for items in (labels(con) if lab is None else lab).values():
        pairs += pairs_from_labels(items)
    return pairs


def vote_targets(con, lab=None):
    """{paper_id: (tier − CENTER, labelled_at)}: input of the author-vote features."""
    return {pid: (t - CENTER, when) for items in (labels(con) if lab is None else lab).values()
            for pid, (t, when) in items.items()}


def decay_weights(pairs, half_life_days, now=None):
    now = now or _now()
    return np.array([0.5 ** (_age_days(p[2], now) / half_life_days) for p in pairs])


def pair_weights(pairs, half_life_days, now=None):
    """Time decay × tier-gain difference."""
    return decay_weights(pairs, half_life_days, now) * np.array([p[3] for p in pairs])


# ------------------------------------------------------------------ features

class Featurizer:
    """Builds the feature matrix. Library and author statistics are computed once per instance.

    `votes` ({paper_id: (target, created_at)}) feeds the author-vote features; a paper's own vote is
    always left out (leave-one-out), so the feature never contains the paper's own label.
    Columns: one library-kNN similarity per model, the author features, then each model's embedding.
    """

    def __init__(self, con, votes=None, half_life_days=730, models=embed.MODELS):
        self.con = con
        self.models = tuple(models)
        lib = [r[0] for r in con.execute("SELECT DISTINCT paper_id FROM active_library")]
        self.ref = {}
        for m in self.models:
            got, mat = embed.load(con, m, lib)
            self.ref[m] = (got, {pid: j for j, pid in enumerate(got)}, _unit(mat))
        self.lib_counts, self.lib_keys = A.library_counts(con)
        self.half_life = half_life_days
        self.set_votes(vote_targets(con) if votes is None else votes)
        n_knn = len(self.models)
        self.n_scalar = n_knn + N_AUTH
        self.groups = {"knn": list(range(0, n_knn)), "authors": list(range(n_knn, self.n_scalar))}
        for k, m in enumerate(self.models):
            start = self.n_scalar + 768 * k
            self.groups[m] = list(range(start, start + 768))
        self.width = self.n_scalar + 768 * n_knn

    def set_votes(self, votes):
        """Index voted papers by author: key -> [(paper_id, target, weight)]."""
        now = _now()
        self.votes = votes
        self.by_author = {}
        if not votes:
            return
        ids = list(votes)
        for i in range(0, len(ids), 900):
            part = ids[i:i + 900]
            for pid, auth in self.con.execute(
                    f"SELECT id, authors FROM papers WHERE id IN ({','.join('?' * len(part))})", part):
                t, when = votes[pid]
                w = 0.5 ** (_age_days(when, now) / self.half_life)
                for k in A.keys(json.loads(auth or "[]")):
                    self.by_author.setdefault(k, []).append((pid, t, w))

    def _knn(self, model, ids, C):
        ref_ids, pos, R = self.ref[model]
        S = C @ R.T
        for i, pid in enumerate(ids):
            if pid in pos:
                S[i, pos[pid]] = -1.0
        k = min(K, S.shape[1])
        return np.partition(S, -k, axis=1)[:, -k:].mean(axis=1)

    def author_features(self, ids, auth_lists):
        out = np.zeros((len(ids), N_AUTH), np.float32)
        for i, (pid, auth) in enumerate(zip(ids, auth_lists)):
            ks = A.keys(auth)
            if not ks:
                continue
            own = set(self.lib_keys.get(pid, ()))          # leave the paper itself out of library counts
            cnt = [self.lib_counts.get(k, 0) - (k in own) for k in ks]
            lc = np.log1p(cnt)
            out[i, 0] = lc.max()
            out[i, 1] = lc[0]
            out[i, 2] = lc[-1] if len(ks) > 1 else 0.0
            out[i, 3] = np.log1p(sum(c > 0 for c in cnt))
            seen, num, den = set(), 0.0, 0.0
            for k in ks:
                for qid, t, w in self.by_author.get(k, ()):
                    if qid != pid and qid not in seen:     # leave-one-out
                        seen.add(qid)
                        num += w * t
                        den += w
            if den:
                out[i, 4] = num / (den + 1.0)               # shrunk towards 0 for few papers
                out[i, 5] = np.log1p(len(seen))
        return out

    def __call__(self, ids):
        ids = list(ids)
        mats = {}
        for m in self.models:
            got, mat = embed.load(self.con, m, ids)
            assert got == ids, "missing embeddings"
            mats[m] = _unit(mat)
        auth = {}
        for i in range(0, len(ids), 900):
            part = ids[i:i + 900]
            auth.update({pid: json.loads(a or "[]") for pid, a in self.con.execute(
                f"SELECT id, authors FROM papers WHERE id IN ({','.join('?' * len(part))})", part)})
        cols = [self._knn(m, ids, mats[m])[:, None] for m in self.models]
        cols.append(self.author_features(ids, [auth.get(pid, []) for pid in ids]))
        cols += [mats[m] for m in self.models]
        return np.hstack(cols).astype(np.float32)

    def keep(self, drop):
        return [j for j in range(self.width) if not any(j in self.groups.get(g, ()) for g in drop)]


def library_score(F, n_knn):
    """Baseline without votes: similarity to the library (the kNN features, standardised)."""
    z = lambda s: (s - s.mean()) / (s.std() or 1)
    return sum(z(F[:, k]) for k in range(n_knn))


# ------------------------------------------------------------------ model

def fit(F, a, b, w, C, tol=1e-6, max_iter=50):
    """Pairwise logistic regression without intercept: row a[i] of F is better than row b[i], with weight w[i].
    Minimises |coef|^2 / 2 + 2C sum_i w_i log(1 + exp(-(F[a_i] - F[b_i]) . coef)), the L2-regularised logistic
    loss of the difference vectors in both orientations, by Newton's method. The pairs join few papers, so
    each step works on those papers (F[u]) and on the pairs as a weighted graph between them (its Laplacian),
    never on one row per pair."""
    u, inv = np.unique(np.r_[a, b], return_inverse=True)
    G, ia, ib, n = F[u], inv[:len(a)], inv[len(a):], len(u)
    cw = 2 * C * np.asarray(w, float)
    coef = np.zeros(F.shape[1])
    K = G @ G.T if n < G.shape[1] else None
    for _ in range(max_iter):
        s = G @ coef
        p = 0.5 * (1 - np.tanh((s[ia] - s[ib]) / 2))           # sigmoid(-margin), without overflow
        r = np.bincount(ia, cw * p, n) - np.bincount(ib, cw * p, n)
        grad = coef - G.T @ r
        h = cw * p * (1 - p)
        L = np.zeros((n, n))
        np.add.at(L, (ia, ia), h)
        np.add.at(L, (ib, ib), h)
        np.add.at(L, (ia, ib), -h)
        np.add.at(L, (ib, ia), -h)
        # the Newton step H^-1 grad, H = I + G' L G: with fewer papers than features, through the papers'
        # n x n system (I + G' L G)^-1 = I - G' (I + L G G')^-1 L G
        if n < G.shape[1]:
            step = grad - G.T @ np.linalg.solve(np.eye(n) + L @ K, L @ (G @ grad))
        else:
            H = G.T @ (L @ G)
            H[np.diag_indices_from(H)] += 1
            step = np.linalg.solve(H, grad)
        coef -= step
        if np.abs(step).max() <= tol * max(1.0, np.abs(coef).max()):
            break
    return coef


class Scaler:
    """Standardise scalar features (embeddings are already unit vectors)."""

    def __init__(self, F, n_scalar):
        self.n = n_scalar
        self.mu = F[:, :n_scalar].mean(axis=0)
        self.sd = F[:, :n_scalar].std(axis=0) + 1e-6

    def __call__(self, F):
        F = F.copy()
        F[:, :self.n] = (F[:, :self.n] - self.mu) / self.sd
        return F


def _pair_rows(index, pairs):
    """Rows of the better and of the worse paper of each pair."""
    return (np.array([index[p] for p, *_ in pairs], int), np.array([index[q] for _, q, *_ in pairs], int))


def _pair_acc(score, index, pairs):
    if not pairs:
        return float("nan")
    return sum(score[index[p[0]]] > score[index[p[1]]] for p in pairs) / len(pairs)


def _ranks(x):
    """Ranks 1..n, ties sharing their average rank."""
    x = np.asarray(x, float)
    order = np.argsort(x, kind="stable")
    ranks = np.empty(len(x))
    ranks[order] = np.arange(1, len(x) + 1)
    _, inv, counts = np.unique(x, return_inverse=True, return_counts=True)
    sums = np.bincount(inv, ranks)
    return (sums / counts)[inv]


def _auc(score, y):
    """Area under the ROC curve: the chance that a positive scores above a negative (ties count half)."""
    y = np.asarray(y, bool)
    n1, n0 = y.sum(), len(y) - y.sum()
    if not (n1 and n0):
        return float("nan")
    return float((_ranks(score)[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def _spearman(x, y):
    rx, ry = _ranks(x), _ranks(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def evaluate(con, Cs=(0.1, 0.3, 1.0), folds=5, seed=0, log=print, drop=(), pairs=None, models=embed.MODELS):
    """Cross-validation over rated papers: learned model vs the library-similarity baseline.

    Metrics (on the papers held out in each fold):
      star_top10   share of stars ranked in the top 10 % of their list. The list is ranked as at
                   training time minus the papers whose labels the model saw, so held-out stars compete
                   with the unrated rest of the list (what the ranking is for).
      star_median  median percentile of those stars (0 = top of the list)
      star_auc     stars vs other rated papers
      tier_rho     Spearman correlation between score and tier
      pair_acc     share of held-out pairs in the right order
    `drop`: feature groups to leave out ("knn", "authors", "specter2", "bge").
    `models`: the embedding models the features use (as with the setting embedding.specter2).
    `pairs`: training pairs [(better, worse, when, weight)] to use instead of the tier pairs (to compare
    labelling schemes; held-out metrics still use the tiers). Author-vote features use training-fold
    labels only.
    """
    t0 = time.time()
    lab = labels(con)
    pairs = all_pairs(con, lab) if pairs is None else pairs
    tier = {pid: t for items in lab.values() for pid, (t, _) in items.items()}
    targets = vote_targets(con, lab)
    rated = sorted(tier)
    stars = {pid for pid, t in tier.items() if t == STAR}
    fz = Featurizer(con, votes={}, models=models)
    lids = list(lab)
    members = {lid: [r[0] for r in con.execute("SELECT paper_id FROM list_items WHERE list_id = ?", (lid,))]
               for lid in lids}
    ids = sorted(set(rated) | {pid for m in members.values() for pid in m} | {p for pr in pairs for p in pr[:2]})
    index = {pid: i for i, pid in enumerate(ids)}
    F0 = fz(ids)
    base_score = library_score(F0, len(fz.models))
    keep = fz.keep(drop)
    w_all = pair_weights(pairs, settings()["half_life_long_days"])
    list_of = {pid: lid for lid, items in lab.items() for pid in items}

    rng = np.random.default_rng(seed)
    fold_of = {pid: f for pid, f in zip(rated, rng.permutation(len(rated)) % folds)}
    log(f"{len(rated)} rated papers ({len(stars)} to read) in {len(lids)} lists, {len(pairs)} pairs, "
        f"{len(keep)} features (without {', '.join(drop) or 'nothing'})")

    keys_ = ("top10", "pct", "auc", "rho", "acc")
    res = {C: {k: [] for k in keys_} for C in Cs}
    base = {k: [] for k in keys_}

    def record(r, s, test, test_pairs):
        tv = sorted(test)
        st = s[[index[p] for p in tv]]
        r["auc"].append(_auc(st, np.array([p in stars for p in tv])))
        r["rho"].append(_spearman(st, [tier[p] for p in tv]))
        r["acc"].append(_pair_acc(s, index, test_pairs))
        pcts = []
        for p in tv:
            if p in stars:
                cand = [q for q in members[list_of[p]] if q not in tier or q in test]
                if p in cand:
                    pcts.append(np.mean([s[index[q]] > s[index[p]] for q in cand]))
        r["top10"].append(np.mean([x < 0.1 for x in pcts]) if pcts else np.nan)
        r["pct"] += pcts

    for f in range(folds):
        test = {pid for pid in rated if fold_of[pid] == f}
        train_idx = [i for i, p in enumerate(pairs) if p[0] not in test and p[1] not in test]
        test_pairs = [p for p in all_pairs(con, lab) if p[0] in test or p[1] in test]
        fz.set_votes({pid: v for pid, v in targets.items() if pid not in test})
        F = F0.copy()
        F[:, fz.groups["authors"]] = fz.author_features(ids, _authors_of(con, ids))
        Fs = Scaler(F, fz.n_scalar)(F)[:, keep]
        record(base, base_score, test, test_pairs)
        a, b = _pair_rows(index, [pairs[i] for i in train_idx])
        for C in Cs:
            record(res[C], Fs @ fit(Fs, a, b, w_all[train_idx], C), test, test_pairs)

    def summary(r):
        out = {"star_top10": float(np.nanmean(r["top10"])), "star_top10_sd": float(np.nanstd(r["top10"])),
               "star_median": float(np.median(r["pct"])) if r["pct"] else float("nan")}
        out.update({name: float(np.nanmean(r[k])) for name, k in
                    (("star_auc", "auc"), ("tier_rho", "rho"), ("pair_acc", "acc"))})
        return out

    report = {"baseline": summary(base), "model": {C: summary(r) for C, r in res.items()},
              "n_rated": len(rated), "n_stars": len(stars), "n_pairs": len(pairs), "seconds": time.time() - t0}
    report["best_C"] = max(Cs, key=lambda C: report["model"][C]["star_top10"])
    return report


def _authors_of(con, ids):
    auth = {}
    for i in range(0, len(ids), 900):
        part = ids[i:i + 900]
        auth.update({pid: json.loads(a or "[]") for pid, a in con.execute(
            f"SELECT id, authors FROM papers WHERE id IN ({','.join('?' * len(part))})", part)})
    return [auth.get(pid, []) for pid in ids]


# ------------------------------------------------------------------ deployed model

def model_path(db_path):
    db_path = Path(db_path)
    return db_path.with_name(db_path.stem + "_model.npz")


def training_signature(con):
    """Changes whenever votes, stars, exclusions or the library change (used to decide when to retrain)."""
    q = lambda sql: list(con.execute(sql).fetchone())
    return json.dumps([
        q("SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(MAX(undone_at), ''), COUNT(excluded_at) FROM votes"),
        q("SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(MAX(undone_at), ''), COUNT(excluded_at) FROM opens"),
        q("SELECT COUNT(excluded_at), COALESCE(MAX(excluded_at), '') FROM lists"),
        hashlib.sha1(repr([tuple(r) for r in con.execute(
            "SELECT paper_id, import_id FROM active_library ORDER BY 1, 2")]).encode()).hexdigest(),
    ])


def train(con, path, cfg=None, log=print):
    """Train the long- and short-memory models on all labels and save them. None if there are no pairs."""
    s = settings(cfg)
    models = embed.active_models(cfg)
    lab = labels(con)
    pairs = all_pairs(con, lab)
    if not pairs:
        return None
    t0 = time.time()
    fz = Featurizer(con, votes=vote_targets(con, lab), half_life_days=s["half_life_long_days"], models=models)
    ids = sorted({p[0] for p in pairs} | {p[1] for p in pairs})
    embedded = " ".join("AND id IN (SELECT paper_id FROM embeddings WHERE model = ?)" for _ in models)
    sample = [r[0] for r in con.execute(           # papers fetched but never shown have no embeddings
        f"SELECT id FROM papers WHERE origin = 'arxiv' {embedded} ORDER BY id LIMIT 3000",
        [embed.key(m) for m in models])]
    scaler = Scaler(fz(sample), fz.n_scalar)
    index = {pid: i for i, pid in enumerate(ids)}
    F = scaler(fz(ids))
    a, b = _pair_rows(index, pairs)
    coef_long = fit(F, a, b, pair_weights(pairs, s["half_life_long_days"]), s["C"])
    coef_short = fit(F, a, b, pair_weights(pairs, s["half_life_short_days"]), s["C"])
    meta = {"created": _now().isoformat(timespec="seconds"),
            "n_votes": sum(len(v) for v in lab.values()), "n_pairs": len(pairs),
            "settings": s, "n_scalar": fz.n_scalar, "models": list(models), "embedding_set": embed.model_set(),
            "version": VERSION,
            "signature": training_signature(con)}
    np.savez(path, coef_long=coef_long, coef_short=coef_short, mu=scaler.mu, sd=scaler.sd, meta=json.dumps(meta))
    log(f"model saved to {path}: {meta['n_votes']} rated papers, {len(pairs)} pairs, {time.time() - t0:.1f} s")
    return meta


class Model:
    def __init__(self, path):
        z = np.load(path)
        self.coef_long, self.coef_short = z["coef_long"], z["coef_short"]
        self.mu, self.sd = z["mu"], z["sd"]
        self.meta = json.loads(str(z["meta"]))
        self.version = f"{VERSION}-{self.meta['created']}"
        self.short_weight = self.meta["settings"]["short_weight"]
        self.models = tuple(self.meta.get("models", embed.MODELS))

    def compatible(self, fz):
        """False if the feature layout or the labelling changed (then the model is retrained)."""
        return (fz.models == self.models and self.meta.get("embedding_set", "int8") == embed.model_set()
                and fz.n_scalar == len(self.mu) and len(self.coef_long) == fz.width
                and self.meta.get("version") == VERSION)

    def score(self, fz, ids):
        if not self.compatible(fz):
            raise ValueError("model features no longer match; retrain")
        F = fz(ids)
        n = len(self.mu)
        F[:, :n] = (F[:, :n] - self.mu) / self.sd
        return (1 - self.short_weight) * (F @ self.coef_long) + self.short_weight * (F @ self.coef_short)


def is_current(model, con, models=embed.MODELS, cfg=None):
    """True if `model` was trained on the current labels, feature layout and embedding models, and (with
    `cfg`) the current learning settings."""
    if model is None or model.meta.get("signature") != training_signature(con):
        return False
    if cfg is not None and model.meta.get("settings") != settings(cfg):
        return False
    return model.compatible(Featurizer(con, models=models))


def load_model(path):
    if not Path(path).exists():
        return None
    try:
        return Model(path)
    except Exception:
        return None
