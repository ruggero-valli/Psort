"""Text embeddings, cached in the `embeddings` table (float16).

Models (exported to ONNX by scripts/export_onnx.py, run with onnxruntime; no torch):
  specter2 — allenai/specter2_base + "proximity" adapter. Paper <-> paper similarity
             (trained on citations). Input: title [SEP] abstract. CLS token, 768-d.
  bge      — BAAI/bge-base-en-v1.5. Short query <-> paper retrieval (search, keywords).
             Queries get bge's retrieval instruction prefix. CLS token, 768-d, L2-normalised.
Two sets of model files, one per device (configure() chooses):
  int8 — weights quantized to int8 by scripts/quantize_models.py (release models-2): on the CPU.
  fp16 — float16 weights as export_onnx.py writes them (release models-1): on a Mac's GPU, through Core ML
         (setting embedding.device = "auto"). If Core ML fails, the same files run on the CPU.
Each computer downloads only its set, once, into paths.models_dir() (MODEL_FILES: URL, size, SHA-256).
The embeddings of the two sets differ: they are stored under the set's key ("bge", "bge-fp16"), and those of
the other set are deleted when the set in use computes its own. New model files of a set come with a database
migration that deletes the stored embeddings.
"""
import hashlib
import logging
import sys
import threading
import time
import urllib.request

import numpy as np

from . import paths

log = logging.getLogger(__name__)

MODELS = ("specter2", "bge")


def active_models(cfg=None):
    """The models in use: bge always (search and keywords need it), SPECTER2 unless switched off
    (setting embedding.specter2)."""
    use_specter = (cfg or {}).get("embedding", {}).get("specter2", True)
    return MODELS if use_specter else ("bge",)
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 512
RELEASE = "https://github.com/ruggero-valli/Zenith/releases/download/models-2"
# {model: {file: (size in bytes, sha256)}}; the files are RELEASE/<model>-<file> (scripts/export_onnx.py)
MODEL_FILES = {
    "specter2": {
        "model.onnx": (135383366, "977c8e36252bb7fec5104a379319c13e9739abfd047a56dc3a7f8dc88d24c05c"),
        "tokenizer.json": (716830, "fcd3fffca5d8fcc0d5863406f5f491293c1e4658ed503f424a30324b70533c0d"),
    },
    "bge": {
        "model.onnx": (133409683, "bb9579ea374377b9bcc3e39753935e39eb3d5b0b19df464bf3f64a7280a11079"),
        "tokenizer.json": (711396, "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"),
    },
}

RELEASE_FP16 = "https://github.com/ruggero-valli/Zenith/releases/download/models-1"
MODEL_FILES_FP16 = {
    "specter2": {
        "model.onnx": (221102423, "e4ae8bf7f1ffd062c613cd9ee310d1e74a948ab753adae5c80686aafc26b9bbb"),
        "tokenizer.json": (716830, "fcd3fffca5d8fcc0d5863406f5f491293c1e4658ed503f424a30324b70533c0d"),
    },
    "bge": {
        "model.onnx": (218178283, "bddbcbc806a33a2ae320eff370a68b8ed0ddbdfb21fa465e452ff10ea866556d"),
        "tokenizer.json": (711396, "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"),
    },
}
SET_SUFFIX = {"int8": "", "fp16": "-fp16"}
# Core ML: the GPU (and the CPU for what it cannot do), in float16; compiled models kept between starts.
COREML_OPTIONS = {"ModelFormat": "MLProgram", "MLComputeUnits": "CPUAndGPU", "RequireStaticInputShapes": "0",
                  "AllowLowPrecisionAccumulationOnGPU": "1"}
# On the GPU, texts are padded to one of a few lengths: Core ML compiles once per input shape.
GPU_WIDTHS = (32, 64, 128, 256, MAX_TOKENS)

_state = {"set": "int8", "gpu": False, "fallback": None}
_loaded = {}
_download_locks = {}                     # {model: Lock}, held while its files are downloaded
_downloading = {}                       # {model: (done MB, total MB)} of the download in progress


class ModelUnavailable(RuntimeError):
    pass


def gpu_available():
    """A GPU Zenith can use: a Mac's, through Core ML (in the macOS onnxruntime)."""
    if sys.platform != "darwin":
        return False
    try:
        import onnxruntime as ort
        return "CoreMLExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def configure(cfg):
    """Choose the model set from the setting embedding.device: "auto" (the GPU if there is one) or "cpu".
    Returns the set ("int8" or "fp16")."""
    gpu = (cfg or {}).get("embedding", {}).get("device", "auto") == "auto" and gpu_available()
    model_set = "fp16" if gpu else "int8"
    if (model_set, gpu) != (_state["set"], _state["gpu"]):
        log.info("language models: the %s set, on the %s", model_set, "GPU" if gpu else "CPU")
        _state.update(set=model_set, gpu=gpu, fallback=None)
    return model_set


def model_set():
    return _state["set"]


def key(name):
    """Where the model's embeddings are stored (table embeddings, column model) and its files (models folder)."""
    return name + SET_SUFFIX[_state["set"]]


def _release():
    return RELEASE_FP16 if _state["set"] == "fp16" else RELEASE


def _files(name):
    return (MODEL_FILES_FP16 if _state["set"] == "fp16" else MODEL_FILES).get(name, {})


def device():
    """{"set", "device": "gpu" | "cpu", "gpu_available", "fallback": why the GPU is not used, or None}."""
    return {"set": _state["set"], "device": "gpu" if _state["gpu"] and not _state["fallback"] else "cpu",
            "gpu_available": gpu_available(), "fallback": _state["fallback"]}


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def missing_files(name):
    """The model's files that are not downloaded yet (or not completely): {file: (size, sha256)}."""
    folder = paths.models_dir() / key(name)
    return {f: v for f, v in _files(name).items()
            if not (folder / f).exists() or (folder / f).stat().st_size != v[0]}


def ensure_files(name, progress=None):
    """The model's folder, after downloading the files that are missing (checked by size and SHA-256).
    progress(done_mb, total_mb) while downloading, from 0. One download per model at a time: a second
    caller waits for it, with the same progress, and then finds the files there."""
    stored = key(name)
    lock = _download_locks.setdefault(stored, threading.Lock())
    while not lock.acquire(timeout=0.5):
        if progress and stored in _downloading:
            progress(*_downloading[stored])
    try:
        return _download(name, progress)
    finally:
        _downloading.pop(stored, None)
        lock.release()


def _download(name, progress):
    stored = key(name)
    folder = paths.models_dir() / stored
    folder.mkdir(parents=True, exist_ok=True)
    missing = missing_files(name)
    total, done = sum(v[0] for v in missing.values()), 0

    def report():
        _downloading[stored] = (done // 1_000_000, total // 1_000_000)
        if progress:
            progress(*_downloading[stored])
    if missing:
        report()
    for fname, (size, sha) in missing.items():
        part = folder / (fname + ".part")
        try:
            with urllib.request.urlopen(f"{_release()}/{name}-{fname}", timeout=60) as r, open(part, "wb") as out:
                while block := r.read(1 << 20):
                    out.write(block)
                    done += len(block)
                    report()
        except OSError as e:
            part.unlink(missing_ok=True)
            log.warning("download of %s/%s-%s failed: %s", _release(), name, fname, e)
            raise ModelUnavailable(f"could not download the {name} model ({e}); check the internet connection")
        if _sha256(part) != sha:
            part.unlink()
            log.warning("download of %s/%s-%s: wrong SHA-256", _release(), name, fname)
            raise ModelUnavailable(f"the downloaded {name} model is damaged; please try again")
        part.replace(folder / fname)
    if not (folder / "model.onnx").exists():
        raise ModelUnavailable(f"the {name} model is missing in {folder}")
    return folder


class OnnxEncoder:
    """A BERT-type model in ONNX: texts -> CLS vectors (float32, 768-d). With gpu=True, on the GPU through
    Core ML; if that fails (now or later), on the CPU, and the error is logged."""

    def __init__(self, name, folder, gpu=False):
        from tokenizers import Tokenizer
        self.name, self.folder = name, folder
        self.tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tok.enable_truncation(MAX_TOKENS)
        self.tok.no_padding()
        self.gpu = False
        if gpu:
            self.session = self._coreml_session()
        if not self.gpu:
            self.session = self._cpu_session()

    def _cpu_session(self):
        import onnxruntime as ort
        return ort.InferenceSession(str(self.folder / "model.onnx"), providers=["CPUExecutionProvider"])

    def _coreml_session(self):
        """A session on Core ML, or None (logged)."""
        import onnxruntime as ort
        cache = paths.models_dir() / "coreml-cache" / self.folder.name
        options = dict(COREML_OPTIONS, ModelCacheDirectory=str(cache))
        t0 = time.time()
        for opts in (options, {}):                  # {}: an onnxruntime that knows none of the options
            try:
                cache.mkdir(parents=True, exist_ok=True)
                session = ort.InferenceSession(str(self.folder / "model.onnx"),
                                               providers=[("CoreMLExecutionProvider", opts), "CPUExecutionProvider"])
            except Exception as e:
                log.warning("%s: no Core ML session with options %s: %s", self.name, opts, e)
                continue
            if "CoreMLExecutionProvider" not in session.get_providers():
                break
            self.gpu = True
            log.info("%s: Core ML session ready in %.1f s (onnxruntime %s)", self.name, time.time() - t0,
                     ort.__version__)
            return session
        _fall_back(f"{self.name}: Core ML is not available")
        return None

    def _run(self, ids, mask):
        try:
            return self.session.run(None, {"input_ids": ids, "attention_mask": mask})[0]
        except Exception:
            if not self.gpu:
                raise
            log.exception("%s on the GPU failed; on the CPU from now on", self.name)
            _fall_back(f"{self.name}: the GPU failed (see the log)")
            self.gpu, self.session = False, self._cpu_session()
            return self.session.run(None, {"input_ids": ids, "attention_mask": mask})[0]

    def encode(self, texts, batch_size=16, query=False):
        if query:
            texts = [BGE_QUERY_PREFIX + t for t in texts]
        enc = self.tok.encode_batch(list(texts))
        out = np.zeros((len(enc), 768), np.float32)
        order = np.argsort([len(e.ids) for e in enc], kind="stable")   # similar lengths: little padding
        for i in range(0, len(order), batch_size):
            idx = order[i:i + batch_size]
            width = max(len(enc[j].ids) for j in idx)
            rows = len(idx)
            if self.gpu:                             # a few shapes only: full batches, a few lengths
                width = next(w for w in GPU_WIDTHS if w >= width)
                rows = batch_size
            ids = np.zeros((rows, width), np.int64)
            mask = np.zeros((rows, width), np.int64)
            mask[:, 0] = 1                           # the padding rows: one token, ignored
            for k, j in enumerate(idx):
                n = len(enc[j].ids)
                ids[k, :n], mask[k, :n] = enc[j].ids, 1
            out[idx] = self._run(ids, mask)[:len(idx)]
        if self.name == "bge":
            out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
        return out


def _fall_back(why):
    if _state["gpu"] and not _state["fallback"]:
        _state["fallback"] = why
        log.warning("language models on the CPU: %s", why)


def get_model(name, progress=None):
    k = key(name)
    if k not in _loaded:
        _loaded[k] = OnnxEncoder(name, ensure_files(name, progress), gpu=_state["gpu"] and not _state["fallback"])
    return _loaded[k]


def paper_text(name, title, abstract):
    abstract = abstract or ""
    if name == "specter2":
        return f"{title}[SEP]{abstract}"
    return f"{title}. {abstract}".strip()


def embed_missing(con, names=MODELS, chunk=512, progress=None, ids=None):
    """Embed the papers that have no cached vector for the given models. Returns {model: (n, seconds)}.
    All papers, or with `ids` only those, the library and the papers of lists (papers fetched but never
    shown, e.g. the margin around a date range, wait until they are needed).
    progress(stage, done, total, unit=""): "Computing embeddings (<model>)" in papers, or "Downloading the
    <model> model" in MB (unit="MB")."""
    report = {}
    if ids is not None:
        con.execute("CREATE TEMP TABLE IF NOT EXISTS embed_wanted (id TEXT PRIMARY KEY)")
        con.execute("DELETE FROM embed_wanted")
        con.executemany("INSERT OR IGNORE INTO embed_wanted VALUES (?)", [(i,) for i in ids])
        # end this transaction: inside it, the reads below would see the database as it is now, and writing
        # the embeddings after another connection's writes (papers fetched meanwhile) would fail at once
        con.commit()
        scope = ("AND (id IN (SELECT id FROM embed_wanted) OR id IN (SELECT paper_id FROM library) "
                 "OR id IN (SELECT paper_id FROM list_items))")
    else:
        scope = ""
    for name in names:
        other = [name + suffix for suffix in SET_SUFFIX.values() if name + suffix != key(name)]
        q = ",".join("?" * len(other))
        if con.execute(f"SELECT 1 FROM embeddings WHERE model IN ({q}) LIMIT 1", other).fetchone():
            con.execute(f"DELETE FROM embeddings WHERE model IN ({q})", other)   # the other set's: they would
            con.commit()                                                         # only take up room
        rows = con.execute(
            "SELECT id, title, abstract FROM papers WHERE id NOT IN "
            f"(SELECT paper_id FROM embeddings WHERE model = ?) {scope} ORDER BY id", (key(name),)).fetchall()
        if not rows:
            report[name] = (0, 0.0)
            continue
        stage = f"Computing embeddings ({name})"
        if progress:
            progress(stage, 0, len(rows))          # (loading the model can take a few seconds)
        model = get_model(name, progress and (lambda mb, total: progress(f"Downloading the {name} model",
                                                                          mb, total, unit="MB")))
        t0 = time.time()
        for i in range(0, len(rows), chunk):
            part = rows[i:i + chunk]
            vecs = model.encode([paper_text(name, r["title"], r["abstract"]) for r in part])
            con.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                            [(r["id"], key(name), v.astype(np.float16).tobytes()) for r, v in zip(part, vecs)])
            con.commit()
            if progress:
                progress(stage, min(i + chunk, len(rows)), len(rows))
        report[name] = (len(rows), time.time() - t0)
    return report


def load(con, name, ids=None):
    """Return (ids, matrix float32) of cached embeddings (of the set in use), optionally restricted to `ids`
    (order kept)."""
    name = key(name)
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
