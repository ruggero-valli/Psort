"""Text embeddings, cached in the `embeddings` table (float16).

Models:
  specter2 — allenai/specter2_base + "proximity" adapter. Paper <-> paper similarity
             (trained on citations). Input: title [SEP] abstract. CLS token, 768-d.
  bge      — BAAI/bge-base-en-v1.5. Short query <-> paper retrieval (search, keywords).
             Queries get bge's retrieval instruction prefix. 768-d, L2-normalised.
"""
import time

import numpy as np

MODELS = ("specter2", "bge")
BGE_NAME = "BAAI/bge-base-en-v1.5"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
SPECTER_BASE = "allenai/specter2_base"
SPECTER_ADAPTER = "allenai/specter2"

_loaded = {}


def _local(repo):
    """The model's folder in the Hugging Face cache, or the repo name if it has not been downloaded yet.
    Loading from the folder never touches the network (by name, the libraries first ask huggingface.co
    for updates, which takes a minute on a bad connection)."""
    from huggingface_hub import snapshot_download
    try:
        return snapshot_download(repo, local_files_only=True)
    except Exception:
        return repo


def device():
    import torch
    return "cuda" if torch.cuda.is_available() else "cpu"


class Specter2:
    def __init__(self):
        import logging
        import torch
        # spurious "adapters available but none are activated" warning on every forward pass
        logging.getLogger("adapters.model_mixin").setLevel(logging.ERROR)
        logging.getLogger("adapters").setLevel(logging.ERROR)
        from adapters import AutoAdapterModel
        from transformers import AutoTokenizer
        self.torch = torch
        base, adapter = _local(SPECTER_BASE), _local(SPECTER_ADAPTER)
        self.tok = AutoTokenizer.from_pretrained(base)
        self.model = AutoAdapterModel.from_pretrained(base)
        self.model.load_adapter(adapter, source=None if adapter != SPECTER_ADAPTER else "hf",
                                load_as="proximity", set_active=True)
        self.dev = device()
        self.model.to(self.dev).eval()
        if self.dev == "cuda":
            self.model.half()

    def encode(self, texts, batch_size=32):
        out = []
        with self.torch.inference_mode():
            for i in range(0, len(texts), batch_size):
                enc = self.tok(texts[i:i + batch_size], padding=True, truncation=True,
                               max_length=512, return_tensors="pt", return_token_type_ids=False)
                enc = {k: v.to(self.dev) for k, v in enc.items()}
                cls = self.model(**enc).last_hidden_state[:, 0, :].float()
                out.append(cls.cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0, 768), np.float32)


class Bge:
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(_local(BGE_NAME), device=device())
        if device() == "cuda":
            self.model.half()

    def encode(self, texts, batch_size=64, query=False):
        if query:
            texts = [BGE_QUERY_PREFIX + t for t in texts]
        return self.model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False).astype(np.float32)


def get_model(name):
    if name not in _loaded:
        _loaded[name] = {"specter2": Specter2, "bge": Bge}[name]()
    return _loaded[name]


def paper_text(name, title, abstract):
    abstract = abstract or ""
    if name == "specter2":
        sep = get_model("specter2").tok.sep_token
        return f"{title}{sep}{abstract}"
    return f"{title}. {abstract}".strip()


def embed_missing(con, names=MODELS, chunk=512, progress=None):
    """Embed every paper that has no cached vector for the given models. Returns {model: (n, seconds)}."""
    report = {}
    for name in names:
        rows = con.execute(
            "SELECT id, title, abstract FROM papers WHERE id NOT IN "
            "(SELECT paper_id FROM embeddings WHERE model = ?) ORDER BY id", (name,)).fetchall()
        if not rows:
            report[name] = (0, 0.0)
            continue
        if progress:
            progress(name, 0, len(rows))           # (loading the model can take a few seconds)
        model = get_model(name)
        t0 = time.time()
        for i in range(0, len(rows), chunk):
            part = rows[i:i + chunk]
            vecs = model.encode([paper_text(name, r["title"], r["abstract"]) for r in part])
            con.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                            [(r["id"], name, v.astype(np.float16).tobytes()) for r, v in zip(part, vecs)])
            con.commit()
            if progress:
                progress(name, min(i + chunk, len(rows)), len(rows))
        report[name] = (len(rows), time.time() - t0)
    return report


def load(con, name, ids=None):
    """Return (ids, matrix float32) of cached embeddings, optionally restricted to `ids` (order kept)."""
    if ids is None:
        rows = con.execute("SELECT paper_id, vec FROM embeddings WHERE model = ?", (name,)).fetchall()
    else:
        ids = list(ids)
        rows = []
        for i in range(0, len(ids), 900):
            part = ids[i:i + 900]
            q = ",".join("?" * len(part))
            rows += con.execute(f"SELECT paper_id, vec FROM embeddings WHERE model = ? AND paper_id IN ({q})",
                                [name, *part]).fetchall()
        order = {pid: k for k, pid in enumerate(ids)}
        rows.sort(key=lambda r: order[r[0]])
    out_ids = [r[0] for r in rows]
    mat = (np.stack([np.frombuffer(r[1], dtype=np.float16) for r in rows]).astype(np.float32)
           if rows else np.zeros((0, 768), np.float32))
    return out_ids, mat


def encode_queries(texts):
    """bge embeddings for short queries (search terms, keywords)."""
    return get_model("bge").encode(list(texts), query=True)
