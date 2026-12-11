"""Ranking.

With votes, the score is the learned model's (learn.py). Without (cold start):
    score = z(kNN_specter2) + z(kNN_bge) + 0.5 · z(prior)
  kNN_*  : mean cosine similarity to the 20 most similar papers in your library (Zotero + opened)
  prior  : bge similarity to your keywords (above each keyword's background in the list)
z(·) is standardised within the candidate list. This was the best combination in the M2 check.

Each paper also gets a "why": the keywords it matches best and the most similar library paper.
"""
import json
import random
import re
import threading
import unicodedata

import numpy as np

from . import authors as A
from . import db, embed

MODEL_VERSION = "m3-cold"
K = 20
PRIOR_WEIGHT = 0.5
WHY_THRESHOLD = 0.16   # bge similarity above the keyword's median in the list: ~5 % of papers get a keyword; below,
                      # matches are mostly shared words ("stars", "transfer") rather than the meaning

KNOWN_AUTHORS = 150   # authors named in explanations: your 150 most frequent library authors

_lock = threading.Lock()
_cache = {}


def _unit(m):
    return m / np.linalg.norm(m, axis=1, keepdims=True).clip(1e-9)


def _reference_ids(con):
    """Absolute positives: library items + papers you starred (both unless excluded from training)."""
    rows = con.execute(
        "SELECT paper_id FROM active_library UNION "
        "SELECT paper_id FROM opens WHERE undone_at IS NULL AND excluded_at IS NULL").fetchall()
    return sorted(r[0] for r in rows)


def _reference(con, models=embed.MODELS):
    """Library embeddings, cached until the set of reference papers (or of models) changes."""
    ids = _reference_ids(con)
    key = hash((tuple(ids), tuple(embed.key(m) for m in models)))
    if _cache.get("ref_key") != key:
        ref = {}
        for model in models:
            got, mat = embed.load(con, model, ids)
            ref[model] = (got, _unit(mat))
        titles = dict(con.execute(
            f"SELECT id, title FROM papers WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()) \
            if ids else {}
        _cache.update(ref_key=key, ref=ref, titles=titles)
    return _cache["ref"], _cache["titles"]


def _keywords(con):
    """The keywords and their bge query vectors (encoded once per set of keywords)."""
    kws = tuple(db.keywords(con))
    if _cache.get("keywords") != kws:
        Q = embed.encode_queries(list(kws)) if kws else np.zeros((0, 768), np.float32)
        _cache.update(keywords=kws, keyword_vecs=Q)
    return _cache["keywords"], _cache["keyword_vecs"]


def _z(s):
    sd = s.std()
    return (s - s.mean()) / sd if sd > 0 else s * 0


def _knn(C, R, ref_ids, cand_ids, k=K):
    """Mean of the top-k similarities to reference papers, ignoring a paper's similarity to itself."""
    if len(ref_ids) == 0:
        return np.zeros(len(C)), np.full(len(C), -1)
    S = C @ R.T
    pos = {pid: j for j, pid in enumerate(ref_ids)}
    for i, pid in enumerate(cand_ids):
        if pid in pos:
            S[i, pos[pid]] = -1.0
    k = min(k, S.shape[1])
    top = np.partition(S, -k, axis=1)[:, -k:]
    return top.mean(axis=1), S.argmax(axis=1)


def score(con, ids, learned=None, models=embed.MODELS):
    """Return {paper_id: {"score": float, "why": {...}}} for the given candidate ids.

    With a `learned` model (learn.Model) the score is the model's; otherwise the cold-start score.
    The "why" explanation is the same in both cases. `models`: the embedding models in use (bge always).
    """
    with _lock:
        embed.embed_missing(con, models, ids=ids)  # papers fetched since the last embed
        ref, titles = _reference(con, models)
        kws, Q = _keywords(con)
        parts, nearest = [], None
        cand = {}
        for model in models:
            got, C = embed.load(con, model, ids)
            assert got == list(ids), "missing embeddings"
            C = _unit(C)
            cand[model] = C
            s, near = _knn(C, ref[model][1], ref[model][0], ids)
            parts.append(_z(s))
            if model == "bge":
                nearest = [ref[model][0][j] if j >= 0 else None for j in near]
        total = sum(parts)
        contrib = None
        if len(kws):
            S = cand["bge"] @ Q.T
            base = np.median(S, axis=0) if len(ids) > 20 else 0.5
            excess = S - base                      # similarity above each keyword's background
            contrib = np.clip(excess, 0, None)
            total = total + PRIOR_WEIGHT * _z(contrib.sum(axis=1))
        if learned is not None:
            from . import learn
            total = learned.score(learn.Featurizer(con, models=learned.models), ids)

    lib_counts, lib_keys = A.library_counts(con)
    min_n = known_author_min(lib_counts)
    auth = {}
    for j in range(0, len(ids), 900):
        part = list(ids)[j:j + 900]
        auth.update({r[0]: json.loads(r[1] or "[]") for r in con.execute(
            f"SELECT id, authors FROM papers WHERE id IN ({','.join('?' * len(part))})", part)})
    out = {}
    for i, pid in enumerate(ids):
        why = {}
        best = _known_author(auth.get(pid, []), lib_counts, set(lib_keys.get(pid, ())), min_n)
        if best:
            why["author"] = best
        if contrib is not None:
            top = np.argsort(-excess[i])[:3]
            why["keywords"] = [kws[j] for j in top if excess[i, j] > WHY_THRESHOLD]
        if nearest and nearest[i]:
            why["similar_to"] = {"id": nearest[i], "title": titles.get(nearest[i], "")}
        out[pid] = {"score": float(total[i]), "why": why}
    return out


def known_author_min(lib_counts):
    """Papers an author needs in your library to be named in the explanation: as many as your
    KNOWN_AUTHORS-th most frequent author, and at least 3. Names further down are mostly co-authors
    you would not recognise."""
    top = sorted(lib_counts.values(), reverse=True)
    return max(3, top[KNOWN_AUTHORS - 1] if len(top) >= KNOWN_AUTHORS else 0)


def _known_author(names, lib_counts, own, min_n=3):
    """The author of this paper with the most papers in your library (excluding the paper itself)."""
    best = None
    for name in names[:20] + names[20:][-5:]:
        k = A.norm(name)
        n = lib_counts.get(k, 0) - (k in own)
        if n >= min_n and (best is None or n > best["n"]):
            best = {"name": name, "n": n}
    return best


SEMANTIC_MARGIN = 0.12   # bge similarity above the list's median that counts as "similar meaning"


def _words(text):
    """Lower-case words with accents removed ("Martín" -> "martin")."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", text.lower())


def _contains(words, phrase_words):
    """True if phrase_words occur consecutively in words."""
    n = len(phrase_words)
    return n > 0 and any(words[i:i + n] == phrase_words for i in range(len(words) - n + 1))


def search(con, query, ids):
    """Filter `ids` to papers matching a free-text query (the caller keeps the list's own order).

    A paper matches if
      (1) title/abstract contain the exact phrase, or an author's name matches it
          ("de Mink", "Selma de Mink", "Mink"),
      (2) title/abstract/authors contain all words of the query, or
      (3) its bge similarity to the query stands out from the list (median + SEMANTIC_MARGIN).
    Returns {paper_id: {"score", "why"}} for matching papers only.
    """
    with _lock:
        embed.embed_missing(con, ("bge",), ids=ids)
        q = embed.encode_queries([query])[0]
        got, C = embed.load(con, "bge", ids)
    if not got:
        return {}
    sim = _unit(C) @ q
    cut = float(np.median(sim)) + SEMANTIC_MARGIN
    qw = _words(query)
    rows = {r[0]: (r[1] or "", r[2] or "", json.loads(r[3] or "[]")) for r in con.execute(
        f"SELECT id, title, abstract, authors FROM papers WHERE id IN ({','.join('?' * len(got))})", got)}
    out = {}
    for i, pid in enumerate(got):
        title, abstract, authors = rows[pid]
        text = _words(f"{title} {abstract}")
        names = [_words(a) for a in authors]
        author_hit = next((a for a, w in zip(authors, names) if _contains(w, qw)), None)
        if author_hit:
            strength, how = 3, f"author {author_hit}"
        elif _contains(text, qw):
            strength, how = 2, "contains the phrase"
        elif qw and set(qw) <= set(text).union(*map(set, names)):
            strength, how = 1, "contains all the words"
        elif sim[i] >= cut:
            strength, how = 0, "similar meaning"
        else:
            continue
        out[pid] = {"score": float(strength + sim[i]), "why": {"search": query, "match": how}}
    return out


def add_exploration(order, every, seed=None):
    """Put a paper from much lower in the ranking at every `every`-th position.

    The explored paper is drawn at random from those originally ranked well below the slot
    (at least 2× deeper, +20), so it is a real look at the rest of the list. Further down, where no
    paper is that deep any more, it is drawn from the lower half of the papers not yet placed, so
    exploration continues to the end of the list.
    Returns (new_order, {paper_id: original_rank (1-based)}).
    """
    if not every or len(order) < every:
        return list(order), {}
    rng = random.Random(seed)
    rank = {pid: k for k, pid in enumerate(order)}
    remaining = list(order)               # still to place, in ranked order
    out, explored = [], {}
    while remaining:
        slot = len(out)
        if (slot + 1) % every == 0:
            deep = [pid for pid in remaining if rank[pid] >= 2 * slot + 20]
            if not deep and len(remaining) >= 4:
                deep = remaining[len(remaining) // 2:]
            if deep:
                pick = rng.choice(deep)
                remaining.remove(pick)
                out.append(pick)
                explored[pick] = rank[pick] + 1
                continue
        out.append(remaining.pop(0))
    return out, explored
