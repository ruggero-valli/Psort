"""Cold-start ranking, "why" explanations, search and exploration."""
import numpy as np

from zenith_papers import db, embed, ranker
from conftest import DIM, fake_query_vec, put_embedding


def test_cold_start_puts_library_like_papers_first(world):
    scored = ranker.score(world.con, world.arxiv)
    assert set(scored) == set(world.arxiv)
    order = sorted(scored, key=lambda p: -scored[p]["score"])
    assert set(order[:len(world.interesting)]) == set(world.interesting)


def test_why_names_known_author_and_similar_paper(world):
    scored = ranker.score(world.con, world.arxiv[:6])
    why = scored[world.arxiv[0]]["why"]
    assert why["author"]["name"] == "Selma E. de Mink" and why["author"]["n"] == 30
    assert why["similar_to"]["id"] in world.library
    assert "author" not in scored[world.arxiv[5]]["why"]


def test_keywords_shift_the_cold_score_and_explain(world):
    kw = "eccentric mass transfer"
    target = world.boring[0]
    put_embedding(world.con, target, fake_query_vec(kw) * 5, models=("bge",))
    plain = ranker.score(world.con, world.arxiv)
    assert "keywords" not in plain[target]["why"]
    db.set_keywords(world.con, [kw])
    with_kw = ranker.score(world.con, world.arxiv)
    rank = lambda s: sorted(s, key=lambda p: -s[p]["score"]).index(target)
    assert rank(with_kw) < rank(plain)
    assert with_kw[target]["why"]["keywords"] == [kw]


def test_only_frequent_library_authors_are_named():
    from collections import Counter
    counts = Counter({f"a{k}": 200 - k for k in range(200)})          # a0: 200 papers ... a199: 1
    assert ranker.known_author_min(counts) == 200 - (ranker.KNOWN_AUTHORS - 1)
    assert ranker.known_author_min(Counter({"x": 5, "y": 1})) == 3       # small library: at least 3
    assert ranker._known_author(["X"], Counter({"x": 4}), set(), min_n=5) is None


def test_learned_model_replaces_cold_score(world):
    class Fixed:
        models = ("specter2", "bge")

        def score(self, fz, ids):
            return np.arange(len(ids), dtype=float)
    scored = ranker.score(world.con, world.arxiv[:5], learned=Fixed())
    assert [scored[p]["score"] for p in world.arxiv[:5]] == [0, 1, 2, 3, 4]


def test_search_rules(world, monkeypatch):
    ids = world.arxiv
    # author (also by family name alone)
    hits = ranker.search(world.con, "de Mink", ids)
    assert set(hits) == set(ids[:5]) and hits[ids[0]]["why"]["match"] == "author Selma E. de Mink"
    # exact phrase
    hits = ranker.search(world.con, "eccentric mass transfer", ids)
    assert set(hits) >= set(world.interesting)
    assert hits[world.interesting[7]]["why"]["match"] == "contains the phrase"
    # all words, in any order
    hits = ranker.search(world.con, "clusters galaxy", ids)
    assert set(hits) == set(world.boring)
    assert hits[world.boring[0]]["why"]["match"] == "contains all the words"
    # similar meaning: a paper whose embedding matches the query, without the words
    put_embedding(world.con, world.boring[3], fake_query_vec("wolf rayet winds") * 5, models=("bge",))
    hits = ranker.search(world.con, "wolf rayet winds", ids)
    assert list(hits) == [world.boring[3]] and hits[world.boring[3]]["why"]["match"] == "similar meaning"
    # nothing matches: no words in common and a query unrelated to every paper
    monkeypatch.setattr(embed, "encode_queries", lambda texts: np.zeros((len(texts), DIM), np.float32))
    assert ranker.search(world.con, "zzzz qqqq", ids) == {}


def test_search_words():
    assert ranker._words("Martín-Navarro, É. Selma de Mink") == ["martin-navarro", "e", "selma", "de", "mink"]
    w = ranker._words("We study common-envelope and common envelope evolution")
    assert ranker._contains(w, ["common", "envelope"])
    assert not ranker._contains(w, ["envelope", "common"])
    assert not ranker._contains(w, [])


def test_add_exploration():
    order = [f"p{k}" for k in range(200)]
    new, explored = ranker.add_exploration(order, every=10, seed=1)
    assert sorted(new) == sorted(order)                        # nothing lost or duplicated
    slots = [k for k, pid in enumerate(new) if pid in explored]
    assert slots == list(range(9, 190, 10))                    # every 10th slot, to the end
    for k in slots[:7]:                                        # early on: drawn from well below the slot
        assert explored[new[k]] - 1 >= 2 * k + 20
    for k in slots:                                            # always from further down than the slot
        assert explored[new[k]] - 1 > k
    rest = [pid for pid in new if pid not in explored]
    assert rest == [pid for pid in order if pid not in explored]   # others keep their order
    assert ranker.add_exploration(order, every=10, seed=1) == (new, explored)   # reproducible
    assert ranker.add_exploration(order[:8], every=10) == (order[:8], {})
    assert ranker.add_exploration(order, every=0) == (order, {})
