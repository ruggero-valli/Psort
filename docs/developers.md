# For developers

Zenith is a Python package (`src/zenith_papers`) with a FastAPI server and plain HTML/JavaScript pages (no build step),
shown in a pywebview window. The source is on [GitHub](https://github.com/ruggero-valli/Zenith); the roadmap is in
[PLAN.md](https://github.com/ruggero-valli/Zenith/blob/main/PLAN.md), the changes in
[CHANGELOG.md](https://github.com/ruggero-valli/Zenith/blob/main/CHANGELOG.md).

## Running from the repository

With [mamba](https://mamba.readthedocs.io) (or conda):

```bash
git clone https://github.com/ruggero-valli/Zenith.git && cd Zenith
mamba env create -f environment.yml          # later, after a dependency changed: mamba env update -f environment.yml
./scripts/install-desktop.sh                 # "Zenith App" in the applications menu (--desktop: also on the Desktop)
```

On Linux the conda environment has GTK but not WebKitGTK: install the system's,
`sudo apt install gir1.2-webkit2-4.1`. Then start Zenith from the menu, or:

```bash
./scripts/zenith-app.sh                       # the window, on your data folder
./scripts/zenith-app.sh app --test            # on a copy of your data (--reset-test: a fresh copy)
./scripts/zenith-app.sh --data-dir ~/zenith-dev    # on another data folder (empty: the welcome page)
```

`scripts/zenith-app.sh` takes the same arguments as `zenith-papers` ([Command line](command-line.md)). It runs the code
of the checkout as it is, so a change shows the next time you start it. "Zenith App" and an installed Zenith
use the same data folder: never run both at once, and keep in mind that a newer Zenith may convert the database
to a format an older installed one refuses. While editing, `--test` or another `--data-dir` keeps your real
data out of it.

## Tests

```bash
python -m pytest tests                       # in the zenith environment
```

They run offline and without the language models (embeddings are synthetic), in a few seconds, and on every
push on Linux, macOS and Windows (`.github/workflows/tests.yml`).

## Where things are

| | |
|---|---|
| `src/zenith_papers/__main__.py` | the command line |
| `src/zenith_papers/app.py` | the window (pywebview, the server in the same process on a free port) and `--selftest` |
| `src/zenith_papers/server.py`, `jobs.py` | the JSON API and the background jobs (new list, import, retraining) with progress |
| `src/zenith_papers/logs.py`, `web/report.js` | `zenith.log` and the problem reports (the "Report this problem" links) |
| `src/zenith_papers/web/` | the pages |
| `src/zenith_papers/fetch.py`, `schedule.py` | arXiv: API, RSS, the announcement schedule |
| `src/zenith_papers/bibfiles.py`, `imports.py` | `.bib` / `.ris` files and the library |
| `src/zenith_papers/embed.py` | the language models (ONNX Runtime) and the embeddings |
| `src/zenith_papers/ranker.py`, `learn.py` | ranking: the cold start and the learned model |
| `src/zenith_papers/db.py`, `backup.py` | the SQLite database, its migrations, backups |
| `src/zenith_papers/config.py`, `defaults.toml` | settings: the defaults, and the changed values stored in the database |

## The language models

SPECTER2 (with its proximity adapter) and bge-base-en-v1.5, exported to ONNX by `scripts/export_onnx.py`
(needs `pip install -e ".[export]"`: torch, transformers, adapters) and published as files of the GitHub
release `models-2` after `scripts/quantize_models.py` quantized their weights to int8 (about twice as fast and a
smaller download, for a slightly lower ranking quality). On a Mac with Core ML (setting `embedding.device` =
`auto`), Zenith uses instead the files as `export_onnx.py` writes them (float16 weights, release `models-1`),
on the GPU through onnxruntime's Core ML execution provider, and falls back to the CPU with the same files if
that fails. Each computer downloads only its set, on first use, and checks the files' size and SHA-256
(`MODEL_FILES`, `MODEL_FILES_FP16` in `embed.py`). The two sets give different embeddings: they are stored
under different names (`bge`, `bge-fp16`), and the learned model is retrained after a switch.

## Installers

The installers are built with [Briefcase](https://briefcase.readthedocs.io) (`[tool.briefcase]` in
`pyproject.toml`) by `.github/workflows/release.yml`: a `.deb` for each supported Ubuntu release, a Flatpak, a
`.dmg` and a `.msi`. Each is installed and started with `--selftest` before it is kept.

- **Run by hand** (Actions → Release → Run workflow): the installers as workflow artifacts.
- **On a tag `vX.Y.Z`**: also a draft GitHub release with the installers and the CHANGELOG section of that
  version, to check and publish. The tag must match `__version__` in `src/zenith_papers/__init__.py`, and the
  Briefcase `version` in `pyproject.toml` must match too (a test checks it).
- **No macOS runner free** (the Mac build waits, then is cancelled): Actions → macOS installer → Run workflow
  with the tag builds the `.dmg` again and adds it to the release.

## This guide

The guide is `docs/` ([MkDocs Material](https://squidfunk.github.io/mkdocs-material/)), published to GitHub
Pages by `.github/workflows/docs.yml` on every push to `main` that changes it. To preview it:

```bash
pip install mkdocs-material && mkdocs serve  # http://127.0.0.1:8000
```
