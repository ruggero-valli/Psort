"""Quantize the exported language models to int8 (run once, by the developer, after scripts/export_onnx.py).

    python scripts/quantize_models.py IN_DIR OUT_DIR

IN_DIR/<model>/model.onnx and tokenizer.json as written by export_onnx.py (float16 weights). Writes
OUT_DIR/<model>/model.onnx with the weights of the matrix products in int8 (dynamic quantization; activations
stay float32) and the other large weights (word and position embeddings) stored as float16, as in IN_DIR (so
they are exactly the original values), and a copy of tokenizer.json. Embedding is about twice as fast on a
CPU and the download smaller, for `zenith-papers evaluate` numbers 1-2 points lower (PLAN.md §2.4). Quantizing
the word embeddings as well would make the download smaller still, with about the same numbers.
Then: upload OUT_DIR/<model>/<file> as <model>-<file> to a new GitHub release and update embed.RELEASE and
embed.MODEL_FILES (sizes and SHA-256 are printed).
"""
import argparse
import hashlib
import shutil
import tempfile
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import helper, numpy_helper
from onnxruntime.quantization import QuantType, quantize_dynamic

MODELS = ("specter2", "bge")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def store_float16(path, min_size=100_000):
    """Large float32 weights become float16 in the file, cast back to float32 when the model is loaded."""
    m = onnx.load(str(path))
    g = m.graph
    for init in list(g.initializer):
        if init.data_type != onnx.TensorProto.FLOAT or np.prod(init.dims) < min_size:
            continue
        arr = numpy_helper.to_array(init)
        name = init.name
        g.initializer.remove(init)
        g.initializer.append(numpy_helper.from_array(arr.astype(np.float16), name + "_fp16"))
        g.node.insert(0, helper.make_node("Cast", [name + "_fp16"], [name], to=onnx.TensorProto.FLOAT,
                                          name=name + "_cast"))
    onnx.save(m, str(path))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inp", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    for name in MODELS:
        (a.out / name).mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            # float32 first: ONNX Runtime's basic optimisations fold the float16 -> float32 casts of the weights
            fp32 = Path(tmp) / "fp32.onnx"
            so = ort.SessionOptions()
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            so.optimized_model_filepath = str(fp32)
            ort.InferenceSession(str(a.inp / name / "model.onnx"), so, providers=["CPUExecutionProvider"])
            quantize_dynamic(str(fp32), str(a.out / name / "model.onnx"), weight_type=QuantType.QInt8,
                             op_types_to_quantize=["MatMul"])
            store_float16(a.out / name / "model.onnx")
        shutil.copy(a.inp / name / "tokenizer.json", a.out / name / "tokenizer.json")
        for f in ("model.onnx", "tokenizer.json"):
            p = a.out / name / f
            print(f'"{name}" "{f}": ({p.stat().st_size}, "{sha256(p)}"),')


if __name__ == "__main__":
    main()
