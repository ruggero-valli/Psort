"""Shared fixtures: a small synthetic world with no network and no language models.

`world` holds 120 arXiv papers announced on the listings of Mon 2 – Fri 6 Nov 2026 and a 30-paper library.
Embeddings are fake but structured: library papers and the first 20 arXiv papers ("interesting") lie
close to a hidden direction, the others are random. So a working ranker must put the interesting
papers first, and a working learner must learn it from votes.
"""
import hashlib
from datetime import date

import numpy as np
import pytest

from zenith_papers import db, embed, ranker

DIM = 768
LISTINGS = [date(2026, 11, d) for d in (2, 3, 4, 5, 6)]
N_ARXIV, N_INTERESTING, N_LIB = 120, 20, 30


def unit(v):
    return v / np.linalg.norm(v)


def fake_query_vec(text):
    """Deterministic unit vector for a query string (stands in for bge's query encoder)."""
    seed = int(hashlib.sha1(text.encode()).hexdigest()[:8], 16)
    return unit(np.random.default_rng(seed).normal(size=DIM)).astype(np.float32)


def put_embedding(con, pid, vec, models=embed.MODELS):
    for m in models:
        con.execute("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                    (pid, m, unit(vec).astype(np.float16).tobytes()))


class World:
    """Ids and helpers of the synthetic database."""

    def __init__(self, con):
        self.con = con
        self.arxiv = [f"2611.{k:05d}" for k in range(N_ARXIV)]
        self.interesting = self.arxiv[:N_INTERESTING]
        self.boring = self.arxiv[N_INTERESTING:]
        self.library = [f"zot:lib{k:03d}" for k in range(N_LIB)]


def build_world(con, seed=0):
    rng = np.random.default_rng(seed)
    direction = unit(rng.normal(size=DIM))
    w = World(con)
    for k, pid in enumerate(w.arxiv):
        interesting = pid in w.interesting
        db.upsert_paper(con, {
            "id": pid, "arxiv_id": pid, "version": "v1",
            "title": (f"Mass transfer in binary star {k}" if interesting else f"Galaxy cluster survey {k}"),
            "abstract": ("We model eccentric mass transfer in massive binaries." if interesting
                         else "We measure the dark matter content of galaxy clusters."),
            "authors": (["Selma E. de Mink", f"Author {k}"] if k < 5 else [f"Someone {k}", f"Other {k}"]),
            "categories": ["astro-ph.SR"] if interesting else ["astro-ph.CO"],
            "primary_category": "astro-ph.SR" if interesting else "astro-ph.CO",
            "published": f"{LISTINGS[k % 5].isoformat()}T10:00:00+00:00",
            "announced": LISTINGS[k % 5].isoformat(), "origin": "arxiv",
        })
        vec = direction * 30 + rng.normal(size=DIM) if interesting else rng.normal(size=DIM)
        put_embedding(con, pid, vec)
    w.import_id = db.new_import(con, "zotero", "Zotero library")
    for k, pid in enumerate(w.library):
        db.upsert_paper(con, {"id": pid, "title": f"Library paper {k}", "abstract": "Binary stars.",
                              "authors": ["S. de Mink", f"Lib Author {k}"], "origin": "zotero", "year": 2020})
        con.execute("INSERT INTO library (paper_id, import_id, source, date_added) VALUES (?, ?, 'zotero', '2024-01-01')",
                    (pid, w.import_id))
        put_embedding(con, pid, direction * 30 + rng.normal(size=DIM))
    con.commit()
    w.direction = direction
    return w


@pytest.fixture(autouse=True)
def own_data_dir(tmp_path, monkeypatch):
    """No test may touch the user's data folder."""
    monkeypatch.setenv("ZENITH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))    # the default folders (and Psort's) too
    monkeypatch.delenv("ZENITH_TEST", raising=False)


@pytest.fixture(autouse=True)
def no_models(monkeypatch):
    """No test may load a language model."""
    def refuse(name):
        raise AssertionError(f"test tried to load the {name} model")
    monkeypatch.setattr(embed, "get_model", refuse)
    monkeypatch.setattr(embed, "encode_queries", lambda texts: np.stack([fake_query_vec(t) for t in texts]))
    ranker._cache.clear()
    yield
    ranker._cache.clear()


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "t.sqlite")
    yield c
    c.close()


@pytest.fixture
def world(con):
    return build_world(con)


@pytest.fixture
def client(world, tmp_path, monkeypatch):
    """FastAPI test client on the synthetic database; arXiv fetching is switched off."""
    from fastapi.testclient import TestClient

    from zenith_papers import fetch, server
    cfg = {**server.CFG, "data": {"dir": str(tmp_path), "db": str(tmp_path / "t.sqlite")}, "test_mode": False,
           "ranking": {"explore_every": 10}}
    monkeypatch.setattr(server, "CFG", cfg)
    monkeypatch.setattr(server, "MODEL_FILE", tmp_path / "t_model.npz")
    monkeypatch.setattr(fetch, "fetch_latest", lambda con, cfg, progress=None: (None, []))
    monkeypatch.setattr(fetch, "fetch_range", lambda con, cfg, a, b, progress=None: 0)
    with TestClient(server.app) as c:
        c.world = world
        yield c
