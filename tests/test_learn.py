"""Tier labels, training pairs, features and the learned model."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from zenith_papers import authors, db, learn


def make_list(con, ids, kind="daily"):
    lid = con.execute("INSERT INTO lists (created_at, kind) VALUES (?, ?)", (db.now(), kind)).lastrowid
    con.executemany("INSERT INTO list_items (list_id, position, paper_id) VALUES (?, ?, ?)",
                    [(lid, k, pid) for k, pid in enumerate(ids)])
    con.commit()
    return lid


def vote(con, lid, pid, v, when="2026-12-01T10:00:00+00:00"):
    con.execute("INSERT INTO votes (list_id, paper_id, vote, created_at) VALUES (?, ?, ?, ?)", (lid, pid, v, when))
    con.commit()


def star(con, lid, pid, when="2026-12-01T10:00:00+00:00"):
    con.execute("INSERT INTO opens (paper_id, list_id, kind, created_at) VALUES (?, ?, 'star', ?)", (pid, lid, when))
    con.commit()


def test_labels(world):
    con, a = world.con, world.arxiv
    lid = make_list(con, a)
    other = make_list(con, a)
    vote(con, lid, a[0], 1)
    vote(con, lid, a[0], 3)                                    # newer vote replaces the older one
    vote(con, lid, a[1], 2)
    star(con, lid, a[1])                                       # star overrides the vote
    star(con, lid, a[2])                                       # star without a vote
    star(con, None, a[3])                                      # star outside any list: no label
    vote(con, other, a[4], 1)
    star(con, lid, a[4])                                       # starred elsewhere: counts in the vote's list
    con.execute("INSERT INTO votes (list_id, paper_id, vote, created_at, undone_at) "
                "VALUES (?, ?, 3, 'x', 'y')", (lid, a[5]))      # undone: ignored
    lab = learn.labels(con)
    tiers = {lid_: {p: t for p, (t, _) in d.items()} for lid_, d in lab.items()}
    assert tiers == {lid: {a[0]: 3, a[1]: 4, a[2]: 4}, other: {a[4]: 4}}


def test_pairs_follow_tiers_with_gain_weights():
    items = {"read": (4, "t3"), "int": (3, "t1"), "neu": (2, "t2"), "no": (1, "t1"), "no2": (1, "t4")}
    pairs = {(a, b): (when, w) for a, b, when, w in learn.pairs_from_labels(items)}
    assert len(pairs) == 9                                     # every pair in different tiers, no ties
    assert ("no", "no2") not in pairs and ("no2", "no") not in pairs
    assert pairs[("read", "no")] == ("t3", 7.0)                # sinking a paper to read costs most
    assert pairs[("read", "int")][1] == 4.0
    assert pairs[("int", "no")][1] == 3.0
    assert pairs[("neu", "no")][1] == 1.0
    assert pairs[("read", "no2")][0] == "t4"                   # known when the later label was given


def test_decay_and_pair_weights():
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    pairs = [("a", "b", (now - timedelta(days=120)).isoformat(), 7.0), ("a", "b", now.isoformat(), 1.0)]
    assert np.allclose(learn.decay_weights(pairs, 120, now), [0.5, 1.0])
    assert np.allclose(learn.pair_weights(pairs, 120, now), [3.5, 1.0])


def test_vote_targets_are_centered(world):
    lid = make_list(world.con, world.arxiv)
    vote(world.con, lid, world.arxiv[0], 2)
    star(world.con, lid, world.arxiv[1])
    t = learn.vote_targets(world.con)
    assert t[world.arxiv[0]][0] == 0 and t[world.arxiv[1]][0] == 2


def test_author_names():
    assert authors.norm("Selma E. de Mink") == authors.norm("S. de Mink") == "de mink s"
    assert authors.norm("Ylva Götberg") == "gotberg y"
    assert authors.norm("John Smith Jr.") == "smith j"
    assert authors.norm("") == ""
    assert authors.keys(["A. B", "C. D", "A. B"]) == ["b a", "d c"]
    long = [f"X. {a}{b}son" for a in "abcdefgh" for b in "abcde"]
    assert len(authors.keys(long)) == 25


def test_features(world):
    fz = learn.Featurizer(world.con)
    F = fz(world.arxiv)
    assert F.shape == (len(world.arxiv), fz.width)
    knn = F[:, fz.groups["knn"]]
    assert knn[:20].mean() > knn[20:].mean() + 0.3            # interesting papers resemble the library
    lib_auth = F[:, fz.groups["authors"][0]]
    assert (lib_auth[:5] > 0).all() and (lib_auth[5:] == 0).all()
    with pytest.raises(AssertionError):
        fz(["no-such-paper"])                                  # missing embeddings are an error


def rate_world(world, lid):
    """Star half the interesting papers, vote the first boring ones down."""
    for pid in world.interesting[:10]:
        star(world.con, lid, pid)
    for pid in world.interesting[10:13]:
        vote(world.con, lid, pid, 3)
    for pid in world.boring[:30]:
        vote(world.con, lid, pid, 1)


def test_train_and_score(world, tmp_path):
    path = tmp_path / "m.npz"
    assert learn.train(world.con, path) is None               # no labels yet
    lid = make_list(world.con, world.arxiv)
    rate_world(world, lid)
    meta = learn.train(world.con, path, log=lambda *a: None)
    assert meta["n_votes"] == 43 and meta["n_pairs"] == 10 * 33 + 3 * 30
    model = learn.load_model(path)
    assert model.version.startswith(learn.VERSION + "-")
    fz = learn.Featurizer(world.con)
    assert model.compatible(fz)
    s = dict(zip(world.arxiv, model.score(fz, world.arxiv)))
    unseen_good = world.interesting[13:]
    unseen_bad = world.boring[30:]
    assert min(s[p] for p in unseen_good) > max(s[p] for p in unseen_bad)   # it generalises
    assert meta["signature"] == learn.training_signature(world.con)


def test_train_ignores_papers_without_embeddings(world, tmp_path):
    """Papers fetched but never shown in a list have no embeddings: training works without them."""
    lid = make_list(world.con, world.arxiv)
    rate_world(world, lid)
    world.con.execute("INSERT INTO papers (id, title, authors, origin, fetched_at) VALUES ('0000.00001', 'T', '[]', 'arxiv', 'x')")
    assert learn.train(world.con, tmp_path / "m.npz", log=lambda *a: None) is not None


def test_signature_changes_with_any_label(world):
    lid = make_list(world.con, world.arxiv)
    sigs = [learn.training_signature(world.con)]
    vote(world.con, lid, world.arxiv[0], 3)
    sigs.append(learn.training_signature(world.con))
    star(world.con, lid, world.arxiv[1])
    sigs.append(learn.training_signature(world.con))
    world.con.execute("UPDATE votes SET undone_at = 'now'")
    sigs.append(learn.training_signature(world.con))
    assert len(set(sigs)) == 4


def test_incompatible_or_broken_model_files(world, tmp_path):
    assert learn.load_model(tmp_path / "missing.npz") is None
    bad = tmp_path / "bad.npz"
    bad.write_bytes(b"not a model")
    assert learn.load_model(bad) is None
    lid = make_list(world.con, world.arxiv)
    rate_world(world, lid)
    path = tmp_path / "m.npz"
    learn.train(world.con, path, log=lambda *a: None)
    model = learn.load_model(path)
    model.meta["version"] = "older"
    assert not model.compatible(learn.Featurizer(world.con))
    with pytest.raises(ValueError):
        model.score(learn.Featurizer(world.con), world.arxiv)


def test_evaluate(world):
    lid = make_list(world.con, world.arxiv)
    rate_world(world, lid)
    r = learn.evaluate(world.con, Cs=(0.1,), folds=3, log=lambda *a: None)
    assert r["n_rated"] == 43 and r["n_stars"] == 10
    m = r["model"][0.1]
    assert m["star_auc"] > 0.9 and m["star_top10"] >= 0.5 and m["pair_acc"] > 0.9
    for key in ("star_top10", "star_median", "star_auc", "tier_rho", "pair_acc"):
        assert key in r["baseline"]
    ablated = learn.evaluate(world.con, Cs=(0.1,), folds=3, log=lambda *a: None, drop=("specter2", "bge"))
    assert ablated["model"][0.1]["star_auc"] > 0.5


def test_exclusions_remove_labels_and_library(world, tmp_path):
    con, a = world.con, world.arxiv
    lid = make_list(con, a)
    other = make_list(con, a)
    vote(con, lid, a[0], 3)
    vote(con, lid, a[1], 1)
    star(con, lid, a[2])
    vote(con, other, a[3], 3)
    sig = learn.training_signature(con)
    con.execute("UPDATE votes SET excluded_at = 'x' WHERE paper_id = ?", (a[0],))
    con.execute("UPDATE opens SET excluded_at = 'x' WHERE paper_id = ?", (a[2],))
    con.execute("UPDATE lists SET excluded_at = 'x' WHERE id = ?", (other,))
    assert {lid_: set(d) for lid_, d in learn.labels(con).items()} == {lid: {a[1]}}
    assert set(learn.labels(con, include_excluded=True)[lid]) == {a[0], a[1], a[2]}
    assert learn.training_signature(con) != sig
    # library: excluding the import empties the reference set used by features and ranking
    sig = learn.training_signature(con)
    con.execute("UPDATE imports SET excluded_at = 'x'")
    assert con.execute("SELECT COUNT(*) FROM active_library").fetchone()[0] == 0
    assert learn.Featurizer(con).ref["bge"][0] == []
    assert learn.training_signature(con) != sig
    con.execute("UPDATE imports SET excluded_at = NULL")
    con.execute("UPDATE library SET excluded_at = 'x' WHERE paper_id = ?", (world.library[0],))
    assert len(learn.Featurizer(con).ref["bge"][0]) == len(world.library) - 1


def test_model_is_current_until_labels_or_settings_change(world, tmp_path):
    lid = make_list(world.con, world.arxiv)
    rate_world(world, lid)
    path = tmp_path / "m.npz"
    cfg = {"learning": {"half_life_short_days": 120}}
    learn.train(world.con, path, cfg, log=lambda *a: None)
    model = learn.load_model(path)
    assert learn.is_current(model, world.con) and learn.is_current(model, world.con, cfg=cfg)
    assert not learn.is_current(model, world.con, cfg={"learning": {}})        # settings changed since
    vote(world.con, lid, world.boring[40], 2)
    assert not learn.is_current(model, world.con)
    assert not learn.is_current(None, world.con)
    assert learn.settings()["half_life_short_days"] == 60


def test_bge_only(world, tmp_path):
    """embedding.specter2 = false: the features and the cold start use bge alone; switching retrains."""
    from zenith_papers import embed, ranker
    assert embed.active_models({"embedding": {"specter2": False}}) == ("bge",)
    assert embed.active_models({}) == ("specter2", "bge")
    world.con.execute("DELETE FROM embeddings WHERE model = 'specter2'")     # never computed in this mode
    fz = learn.Featurizer(world.con, models=("bge",))
    F = fz(world.arxiv)
    assert F.shape == (len(world.arxiv), 1 + learn.N_AUTH + 768) and fz.groups["knn"] == [0]
    lid = make_list(world.con, world.arxiv)
    rate_world(world, lid)
    cfg = {"embedding": {"specter2": False}}
    path = tmp_path / "m.npz"
    learn.train(world.con, path, cfg, log=lambda *a: None)
    model = learn.load_model(path)
    assert model.models == ("bge",) and learn.is_current(model, world.con, ("bge",))
    assert not learn.is_current(model, world.con, embed.MODELS)                # SPECTER2 back on: retrain
    scored = ranker.score(world.con, world.arxiv, model, ("bge",))
    top = sorted(scored, key=lambda p: -scored[p]["score"])[:15]
    assert len(set(top) & set(world.interesting)) >= 12
    cold = ranker.score(world.con, world.arxiv, None, ("bge",))
    top = sorted(cold, key=lambda p: -cold[p]["score"])[:15]
    assert set(top) <= set(world.interesting)
    r = learn.evaluate(world.con, Cs=(0.1,), folds=3, log=lambda *a: None, models=("bge",))
    assert r["model"][0.1]["star_auc"] > 0.9


def test_rank_metrics_with_ties():
    # AUC: positives 0.8, 0.5 vs negatives 0.5, 0.1 -> pairs won 1 + 1 + 0.5 (tie) + 1 = 3.5 of 4
    assert learn._auc(np.array([0.8, 0.5, 0.5, 0.1]), np.array([1, 1, 0, 0])) == pytest.approx(3.5 / 4)
    assert np.isnan(learn._auc(np.array([0.1, 0.2]), np.array([1, 1])))
    assert list(learn._ranks([3, 1, 3, 2])) == [3.5, 1, 3.5, 2]
    assert learn._spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1)
    assert learn._spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1)
    # ranks [1, 2, 3, 4] vs [1.5, 1.5, 3, 4]: Pearson of the ranks
    assert learn._spearman([1, 2, 3, 4], [5, 5, 6, 7]) == pytest.approx(np.corrcoef([1, 2, 3, 4], [1.5, 1.5, 3, 4])[0, 1])


def test_fit_reaches_the_optimum():
    rng = np.random.default_rng(1)
    F = rng.normal(size=(40, 6))
    truth = rng.normal(size=6)
    a, b = rng.integers(0, 40, 300), rng.integers(0, 40, 300)
    keep = a != b
    a, b = a[keep], b[keep]
    better = F[a] @ truth > F[b] @ truth
    a, b = np.where(better, a, b), np.where(better, b, a)        # a: the better paper of each pair
    w, C = rng.uniform(0.2, 1, len(a)), 0.5
    coef = learn.fit(F, a, b, w, C)
    X = F[a] - F[b]
    p = 1 / (1 + np.exp(X @ coef))
    grad = coef - 2 * C * X.T @ (w * p)                          # of |coef|^2/2 + 2C sum w log(1 + exp(-X coef))
    assert np.abs(grad).max() < 1e-6
    assert coef @ truth / np.linalg.norm(coef) / np.linalg.norm(truth) > 0.9   # it learned the ordering
