"""Export the two embedding models to ONNX (run once, by the developer; needs torch, transformers, adapters).

    python scripts/export_onnx.py OUT_DIR

Writes OUT_DIR/<model>/model.onnx (input_ids, attention_mask -> the CLS vector, 768-d) and tokenizer.json:
  specter2: allenai/specter2_base with the "proximity" adapter active (the adapter is part of the graph)
  bge:      BAAI/bge-base-en-v1.5 (Zenith L2-normalises the vector itself)
The weights are stored as float16 and cast to float32 when the model is loaded (ONNX Runtime folds the
casts): half the download (~220 MB per model), computation in float32, the same embeddings as the
original models (cosine 1.00000 to the torch ones on 300 papers). int8 quantization was tried and rejected:
slightly worse on every `zenith-papers evaluate` metric (PLAN.md §9.9).
Zenith itself runs them with onnxruntime + tokenizers (src/zenith_papers/embed.py), without torch.
Then: upload OUT_DIR/<model>/<file> as <model>-<file> to the GitHub release and update embed.MODEL_FILES
(sizes and SHA-256 are printed).
"""
import argparse
import logging
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from zenith_papers import embed  # noqa: E402

BGE_NAME = "BAAI/bge-base-en-v1.5"
SPECTER_BASE = "allenai/specter2_base"
SPECTER_ADAPTER = "allenai/specter2"


def _local(repo):
    """The model's folder in the Hugging Face cache (no network), or the repo name to download it."""
    from huggingface_hub import snapshot_download
    try:
        return snapshot_download(repo, local_files_only=True)
    except Exception:
        return repo


class Cls(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask):
        return self.model(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state[:, 0, :]


def load(name):
    from transformers import AutoModel, AutoTokenizer
    if name == "bge":
        path = _local(BGE_NAME)
        return AutoTokenizer.from_pretrained(path), AutoModel.from_pretrained(path)
    logging.getLogger("adapters").setLevel(logging.ERROR)
    from adapters import AutoAdapterModel
    base, adapter = _local(SPECTER_BASE), _local(SPECTER_ADAPTER)
    model = AutoAdapterModel.from_pretrained(base)
    model.load_adapter(adapter, source=None if adapter != SPECTER_ADAPTER else "hf",
                       load_as="proximity", set_active=True)
    return AutoTokenizer.from_pretrained(base), model


def export(name, out):
    tok, model = load(name)
    model.eval()
    out.mkdir(parents=True, exist_ok=True)
    tok.backend_tokenizer.save(str(out / "tokenizer.json"))
    full = out / "model.float32.onnx"
    enc = tok(["A title[SEP]An abstract with some words.", "Short"], padding=True, return_tensors="pt",
              return_token_type_ids=False)
    torch.onnx.export(Cls(model), (enc["input_ids"], enc["attention_mask"]), str(full),
                      input_names=["input_ids", "attention_mask"], output_names=["cls"],
                      dynamic_axes={"input_ids": {0: "batch", 1: "seq"}, "attention_mask": {0: "batch", 1: "seq"},
                                    "cls": {0: "batch"}},
                      opset_version=17, dynamo=False)
    half_weights(full, out / "model.onnx")
    full.unlink()


def half_weights(src, dst):
    """Store the large float32 weights as float16, each followed by a Cast back to float32."""
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    m = onnx.load(str(src))
    g = m.graph
    halves, casts = [], []
    for init in list(g.initializer):
        if init.data_type == TensorProto.FLOAT and np.prod(init.dims) >= 1024:
            h = numpy_helper.from_array(numpy_helper.to_array(init).astype(np.float16), init.name + "__f16")
            halves.append(h)
            casts.append(helper.make_node("Cast", [h.name], [init.name], to=TensorProto.FLOAT))
            g.initializer.remove(init)
    g.initializer.extend(halves)
    for c in reversed(casts):
        g.node.insert(0, c)
    onnx.save(m, str(dst))


def report(out, name):
    import hashlib
    for f in ("model.onnx", "tokenizer.json"):
        p = out / f
        print(f'    "{f}": ({p.stat().st_size}, "{hashlib.sha256(p.read_bytes()).hexdigest()}"),   # {name}')


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    for name in embed.MODELS:
        export(name, a.out / name)
        report(a.out / name, name)
