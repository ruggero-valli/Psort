"""How well the ranking did, list by list, and how sure each number is.

Three measures per list, each with a 90 % range, and the same pooled over the last WINDOW lists that have it:
  acc    share of the rated pairs (two papers in different tiers) in the right order. Range: resampling
         the rated papers of each list (bootstrap).
  topN   share of the stars the model ranked in the first N % of the list. Range: Wilson interval.
  depth  rank of the deepest star, as a share of the list. The good papers reach at least that deep; if
         the k stars were k random draws from [0, D], D is below depth / 0.1^(1/k) with 90 % confidence.
A star is counted at the model's rank (by score), also when it was shown for exploration.
"""
import numpy as np

WINDOW = 3                 # lists pooled in the trend
LEVEL = 0.90
Z = 1.6449                 # normal quantile for LEVEL
RESAMPLES = 1000
MIN_PAIRS = 10             # fewer pairs say too little about a list
TOPS = (5, 10, 20)         # the "first N %" shares


def wilson(k, n):
    """LEVEL interval of the share k / n."""
    if not n:
        return None
    p = k / n
    d = 1 + Z * Z / n
    mid = (p + Z * Z / (2 * n)) / d
    half = Z * np.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return [max(0.0, mid - half), min(1.0, mid + half)]


def depth_range(depth, k):
    """How deep the good papers of a list may reach, given its deepest of k stars at `depth`."""
    return [depth, min(1.0, depth / (1 - LEVEL) ** (1 / k))]


def pair_draws(rated, rng):
    """rated: [(position, tier)] -> (right, pairs) arrays over RESAMPLES draws of the rated papers.

    A draw counts paper i c_i times; the pairs of a draw are then sum c_i c_j over pairs i, j in
    different tiers, the right ones those where the better paper sits higher."""
    pos = np.array([p for p, _ in rated])
    tier = np.array([t for _, t in rated])
    differ = np.triu(tier[:, None] != tier[None, :], 1)
    right = differ & ((pos[:, None] < pos[None, :]) == (tier[:, None] > tier[None, :]))
    counts = rng.multinomial(len(rated), np.full(len(rated), 1 / len(rated)), size=RESAMPLES).astype(float)
    return (np.einsum("bi,ij,bj->b", counts, right.astype(float), counts),
            np.einsum("bi,ij,bj->b", counts, differ.astype(float), counts))


def _quantiles(x):
    x = x[np.isfinite(x)]
    return [float(np.quantile(x, (1 - LEVEL) / 2)), float(np.quantile(x, (1 + LEVEL) / 2))] if len(x) else None


def add_measures(lists, seed=0):
    """Add the measures to `lists` (oldest first), each with "rated" [(position, tier)] of the papers not
    shown for exploration and "star_depths" [model rank / list size]. The same data give the same
    ranges (fixed seed)."""
    rng = np.random.default_rng(seed)
    with_acc, with_stars = [], []
    for l in lists:
        rated, stars = l["rated"], l["star_depths"]
        l["pairs_right"], l["pairs"] = pairs(rated)
        if l["pairs"] >= MIN_PAIRS:
            l["_draws"] = pair_draws(rated, rng)
            with_acc.append(l)
            win = with_acc[-WINDOW:]
            r = sum(m["_draws"][0] for m in win)
            n = sum(m["_draws"][1] for m in win)
            l["acc"] = l["pairs_right"] / l["pairs"]
            with np.errstate(invalid="ignore", divide="ignore"):
                l["acc_range"] = _quantiles(l["_draws"][0] / l["_draws"][1])
                l["acc_trend_range"] = _quantiles(r / n)
            l["acc_trend"] = sum(m["pairs_right"] for m in win) / sum(m["pairs"] for m in win)
        if stars:
            with_stars.append(l)
            win = with_stars[-WINDOW:]
            pooled = [x for m in win for x in m["star_depths"]]
            for top in TOPS:
                k = sum(x < top / 100 for x in stars)
                kp = sum(x < top / 100 for x in pooled)
                l[f"top{top}"], l[f"top{top}_range"] = k / len(stars), wilson(k, len(stars))
                l[f"top{top}_trend"], l[f"top{top}_trend_range"] = kp / len(pooled), wilson(kp, len(pooled))
            l["depth"] = max(stars)
            l["depth_range"] = depth_range(l["depth"], len(stars))
            ranges = [depth_range(max(m["star_depths"]), len(m["star_depths"])) for m in win]
            l["depth_trend"] = sum(max(m["star_depths"]) for m in win) / len(win)
            l["depth_trend_range"] = [sum(r[0] for r in ranges) / len(win), sum(r[1] for r in ranges) / len(win)]
    for l in lists:
        l.pop("_draws", None)
    return lists


def pairs(rated):
    """rated: [(position, tier)] -> (right, pairs): the pairs in different tiers, and those with the
    better paper placed higher."""
    right = n = 0
    for k, (pa, ta) in enumerate(rated):
        for pb, tb in rated[k + 1:]:
            if ta != tb:
                n += 1
                right += (pa < pb) == (ta > tb)
    return right, n
