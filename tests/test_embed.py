"""The ONNX encoder and the model download, with a tiny stand-in model (no real language model).

The stand-in "model" maps each token to a fixed 768-d vector and returns the vector of the first token
([CLS]) plus the mean of the token vectors, so different texts give different vectors.
"""
import hashlib

import numpy as np
import pytest

from zenith_papers import embed

onnx = pytest.importorskip("onnx")
from onnx import TensorProto, helper  # noqa: E402

VOCAB = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "binary", "stars", "mass", "transfer", "galaxy", "clusters",
         "represent", "this", "sentence", "for", "searching", "relevant", "passages", ":", "."]


def tiny_model(path):
    rng = np.random.default_rng(1)
    table = rng.normal(size=(len(VOCAB), 768)).astype(np.float32)
    nodes = [
        helper.make_node("Gather", ["table", "input_ids"], ["tok"]),                      # B, L, 768
        helper.make_node("Cast", ["attention_mask"], ["m"], to=TensorProto.FLOAT),
        helper.make_node("Unsqueeze", ["m", "axis2"], ["m3"]),
        helper.make_node("Mul", ["tok", "m3"], ["masked"]),
        helper.make_node("ReduceSum", ["masked", "axis1"], ["sum"], keepdims=0),
        helper.make_node("ReduceSum", ["m", "axis1"], ["count"], keepdims=1),
        helper.make_node("Div", ["sum", "count"], ["mean"]),
        helper.make_node("Gather", ["tok", "zero"], ["first"], axis=1),
        helper.make_node("Add", ["first", "mean"], ["cls"]),
    ]
    graph = helper.make_graph(
        nodes, "tiny",
        [helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["b", "l"]),
         helper.make_tensor_value_info("attention_mask", TensorProto.INT64, ["b", "l"])],
        [helper.make_tensor_value_info("cls", TensorProto.FLOAT, ["b", 768])],
        [helper.make_tensor("table", TensorProto.FLOAT, table.shape, table.flatten()),
         helper.make_tensor("axis1", TensorProto.INT64, [1], [1]),
         helper.make_tensor("axis2", TensorProto.INT64, [1], [2]),
         helper.make_tensor("zero", TensorProto.INT64, [], [0])])
    # IR 8, opset 17: the format of the published models, readable by every onnxruntime Zenith supports
    onnx.save(helper.make_model(graph, ir_version=8, opset_imports=[helper.make_opsetid("", 17)]), path)


def tiny_tokenizer(path):
    from tokenizers import Tokenizer, models, pre_tokenizers, processors
    tok = Tokenizer(models.WordLevel({w: i for i, w in enumerate(VOCAB)}, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    tok.add_special_tokens(["[PAD]", "[UNK]", "[CLS]", "[SEP]"])
    tok.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)])
    tok.save(str(path))


@pytest.fixture
def release(tmp_path, monkeypatch):
    """A local stand-in for the GitHub release, and an empty models folder."""
    rel = tmp_path / "release"
    rel.mkdir()
    files = {}
    for name in embed.MODELS:
        tiny_model(rel / f"{name}-model.onnx")
        tiny_tokenizer(rel / f"{name}-tokenizer.json")
        files[name] = {f: ((rel / f"{name}-{f}").stat().st_size,
                           hashlib.sha256((rel / f"{name}-{f}").read_bytes()).hexdigest())
                       for f in ("model.onnx", "tokenizer.json")}
    monkeypatch.setattr(embed, "RELEASE", rel.as_uri())
    monkeypatch.setattr(embed, "MODEL_FILES", files)
    monkeypatch.setenv("ZENITH_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setattr(embed, "_loaded", {})
    return rel


def test_download_checks_and_encodes(release, tmp_path, monkeypatch):
    seen = []
    folder = embed.ensure_files("bge", progress=lambda d, t: seen.append((d, t)))
    assert sorted(p.name for p in folder.iterdir()) == ["model.onnx", "tokenizer.json"]
    assert seen and seen[-1][0] == seen[-1][1]
    enc = embed.OnnxEncoder("bge", folder)
    texts = ["binary stars", "galaxy clusters mass transfer binary stars", "mass transfer"]
    X = enc.encode(texts, batch_size=2)                         # sorted by length, then put back in order
    one_by_one = np.stack([enc.encode([t])[0] for t in texts])
    assert np.allclose(X, one_by_one, atol=1e-5)
    assert np.allclose(np.linalg.norm(X, axis=1), 1, atol=1e-5)                  # bge is normalised
    assert not np.allclose(enc.encode(["stars"], query=True), enc.encode(["stars"]))   # query prefix
    s = embed.OnnxEncoder("specter2", embed.ensure_files("specter2"))
    assert not np.allclose(np.linalg.norm(s.encode(texts), axis=1), 1)                # specter2 is not


def test_files_are_downloaded_once_and_verified(release, tmp_path):
    folder = embed.ensure_files("specter2")
    stamp = (folder / "model.onnx").stat().st_mtime_ns
    embed.ensure_files("specter2")
    assert (folder / "model.onnx").stat().st_mtime_ns == stamp                # present: not downloaded again
    (folder / "model.onnx").write_bytes(b"truncated")                        # wrong size: downloaded again
    embed.ensure_files("specter2")
    assert (folder / "model.onnx").stat().st_size == embed.MODEL_FILES["specter2"]["model.onnx"][0]


def test_damaged_or_unreachable_download(release, tmp_path, monkeypatch):
    size, _ = embed.MODEL_FILES["bge"]["tokenizer.json"]
    monkeypatch.setitem(embed.MODEL_FILES["bge"], "tokenizer.json", (size, "0" * 64))
    with pytest.raises(embed.ModelUnavailable, match="damaged"):
        embed.ensure_files("bge")
    assert not list((tmp_path / "models" / "bge").glob("*.part"))
    monkeypatch.setattr(embed, "RELEASE", (tmp_path / "nowhere").as_uri())
    with pytest.raises(embed.ModelUnavailable, match="could not download"):
        embed.ensure_files("specter2")


def test_embed_missing_with_the_stand_in(release, con, monkeypatch):
    from zenith_papers import db
    for k, title in enumerate(["Binary stars", "Galaxy clusters", "Mass transfer"]):
        db.upsert_paper(con, {"id": f"2612.0000{k}", "title": title, "abstract": "binary stars .", "authors": ["A. B."],
                              "origin": "arxiv"})
    monkeypatch.setattr(embed, "get_model", lambda name, progress=None: embed.OnnxEncoder(name, embed.ensure_files(name, progress)))
    stages = []
    rep = embed.embed_missing(con, progress=lambda s, d, t, unit="": stages.append((s, unit)))
    assert {m: n for m, (n, _) in rep.items()} == {"specter2": 3, "bge": 3}
    assert ("Downloading the specter2 model", "MB") in stages and ("Computing embeddings (bge)", "") in stages
    ids, mat = embed.load(con, "bge")
    assert len(ids) == 3 and mat.shape == (3, 768)
    assert embed.embed_missing(con)["bge"][0] == 0                            # nothing left to do


def test_embed_missing_only_what_is_needed(con, monkeypatch):
    """With ids: those, the library and the lists' papers; papers fetched but never shown wait."""
    from zenith_papers import db
    for pid in ("2612.00001", "2612.00002", "2612.00003", "lib1"):
        db.upsert_paper(con, {"id": pid, "title": pid, "abstract": "", "authors": [], "origin": "arxiv"})
    iid = db.new_import(con, "bibtex", "x.bib")
    con.execute("INSERT INTO library (paper_id, import_id, source) VALUES ('lib1', ?, 'bibtex')", (iid,))

    class Model:
        def encode(self, texts):
            return np.ones((len(texts), 768), np.float32)
    monkeypatch.setattr(embed, "get_model", lambda name, progress=None: Model())
    embed.embed_missing(con, ("bge",), ids=["2612.00001"])
    assert sorted(embed.load(con, "bge")[0]) == ["2612.00001", "lib1"]
    embed.embed_missing(con, ("bge",))                               # no ids: everything
    assert len(embed.load(con, "bge")[0]) == 4


def test_one_download_at_a_time(release, monkeypatch):
    """A second caller waits for the download in progress, sees its progress, and downloads nothing."""
    import threading
    import urllib.request
    opened, started, go = [], threading.Event(), threading.Event()
    real = urllib.request.urlopen

    def slow_urlopen(url, timeout):
        opened.append(url)
        started.set()
        go.wait(5)
        return real(url, timeout=timeout)
    monkeypatch.setattr(embed.urllib.request, "urlopen", slow_urlopen)
    first = threading.Thread(target=embed.ensure_files, args=("bge",))
    first.start()
    started.wait(5)
    embed._downloading["bge"] = (3, 10)                # as the first download reports it
    seen = []
    threading.Timer(0.8, go.set).start()
    folder = embed.ensure_files("bge", progress=lambda d, t: seen.append((d, t)))
    first.join(5)
    assert (folder / "model.onnx").exists() and not embed.missing_files("bge")
    assert len(opened) == len(embed.MODEL_FILES["bge"])  # each file once
    assert (3, 10) in seen and "bge" not in embed._downloading


def test_embed_missing_while_another_connection_writes(con, tmp_path, monkeypatch):
    """Papers stored by another job (a list fetching from arXiv) while the model loads: the embeddings are
    still written."""
    from zenith_papers import db
    db.upsert_paper(con, {"id": "2612.00001", "title": "t", "abstract": "", "authors": [], "origin": "arxiv"})
    con.commit()
    other = db.connect(tmp_path / "t.sqlite")

    class Model:
        def encode(self, texts):
            return np.ones((len(texts), 768), np.float32)

    def load_model(name, progress=None):
        db.upsert_paper(other, {"id": "2612.00009", "title": "u", "abstract": "", "authors": [], "origin": "arxiv"})
        other.commit()
        return Model()
    monkeypatch.setattr(embed, "get_model", load_model)
    embed.embed_missing(con, ("bge",), ids=["2612.00001"])
    assert embed.load(con, "bge")[0] == ["2612.00001"]
    other.close()


@pytest.fixture
def fp16(monkeypatch):
    """The fp16 set in use, as on a Mac with Core ML (the GPU itself is not there: see the tests below)."""
    monkeypatch.setattr(embed, "_state", {"set": "fp16", "gpu": True, "fallback": None})
    monkeypatch.setattr(embed, "_loaded", {})


def test_the_model_set_follows_the_device_setting(monkeypatch):
    monkeypatch.setattr(embed, "_state", {"set": "int8", "gpu": False, "fallback": None})
    monkeypatch.setattr(embed, "gpu_available", lambda: True)
    assert embed.configure({"embedding": {"device": "auto"}}) == "fp16" and embed.key("bge") == "bge-fp16"
    assert embed.device()["device"] == "gpu"
    assert embed.configure({"embedding": {"device": "cpu"}}) == "int8" and embed.key("bge") == "bge"
    monkeypatch.setattr(embed, "gpu_available", lambda: False)
    assert embed.configure({}) == "int8" and embed.device()["device"] == "cpu"


def test_each_set_has_its_own_files_and_embeddings(release, con, fp16, monkeypatch):
    from zenith_papers import db
    files = {name: dict(embed.MODEL_FILES[name]) for name in embed.MODELS}
    monkeypatch.setattr(embed, "RELEASE_FP16", release.as_uri())
    monkeypatch.setattr(embed, "MODEL_FILES_FP16", files)
    assert embed.ensure_files("bge").name == "bge-fp16"
    db.upsert_paper(con, {"id": "2612.00001", "title": "Binary stars", "abstract": "", "authors": [], "origin": "arxiv"})
    con.execute("INSERT INTO embeddings VALUES ('2612.00001', 'bge', ?)", (np.zeros(768, np.float16).tobytes(),))
    con.commit()

    class Model:
        def encode(self, texts):
            return np.ones((len(texts), 768), np.float32)
    monkeypatch.setattr(embed, "get_model", lambda name, progress=None: Model())
    assert embed.embed_missing(con, ("bge",))["bge"][0] == 1           # int8's vector is not fp16's
    assert [r[0] for r in con.execute("SELECT model FROM embeddings")] == ["bge-fp16"]   # and is gone
    assert embed.load(con, "bge")[1][0, 0] == 1


def test_without_core_ml_the_cpu(release, monkeypatch):
    """No Core ML (any system but macOS): the same files on the CPU, and the reason is kept."""
    monkeypatch.setattr(embed, "_state", {"set": "int8", "gpu": True, "fallback": None})
    enc = embed.OnnxEncoder("bge", embed.ensure_files("bge"), gpu=True)
    assert not enc.gpu and enc.encode(["binary stars"]).shape == (1, 768)
    assert embed.device()["device"] == "cpu" and embed.device()["fallback"]


def test_gpu_shapes_and_failure(release, monkeypatch):
    """On the GPU texts are padded to a few shapes, with the same vectors; if a run fails there, the CPU
    takes over."""
    monkeypatch.setattr(embed, "_state", {"set": "int8", "gpu": True, "fallback": None})
    enc = embed.OnnxEncoder("specter2", embed.ensure_files("specter2"))
    texts = ["binary stars", "galaxy clusters mass transfer binary stars", "mass transfer"]
    plain = enc.encode(texts, batch_size=2)
    shapes, real = [], enc.session

    class Gpu:
        def run(self, out, feeds):
            shapes.append(feeds["input_ids"].shape)
            return real.run(out, feeds)
    enc.gpu, enc.session = True, Gpu()
    assert np.allclose(enc.encode(texts, batch_size=2), plain, atol=1e-5)
    assert set(shapes) <= {(2, w) for w in embed.GPU_WIDTHS}

    class Broken:
        def run(self, out, feeds):
            raise RuntimeError("Core ML failed")
    enc.session = Broken()
    assert np.allclose(enc.encode(texts, batch_size=2), plain, atol=1e-5)
    assert not enc.gpu and "failed" in embed.device()["fallback"]
