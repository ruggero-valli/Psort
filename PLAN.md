# Zenith — roadmap

What Zenith does for its user is in the [README](README.md) and the [user guide](docs/); what changed and when,
in the [CHANGELOG](CHANGELOG.md). This file holds what is left to do and the questions still open.

## Goal and constraints

A personal arXiv sorter: fetch each astro-ph announcement, rank it by predicted interest, collect one-key
ratings, learn from them. For a few astronomers on Mac, Windows and Linux, not necessarily Python users.

- Fully local. Network only for arXiv, the update check and the model download.
- Respect arXiv's terms: ≤ 1 API request / 3 s, descriptive User-Agent.
- All data in one SQLite file. Ratings are never lost; the model can always be rebuilt from them.
- A day's list is ready in under 30 seconds on a laptop CPU. Retraining in a few seconds.

## Roadmap

| # | Phase | Left to do |
|---|---|---|
| R7 ◐ | First release | 2–3 friends as beta testers, feedback through GitHub issues |
| M8 | Daily use | 2–3 weeks of tier votes; compare with the reference numbers below; then decide the open questions |
| U1 ◐ | Mac: key beeps | check the fix (0.3.0) on a Mac |
| G1 ◐ | Mac: embeddings on the GPU (next release) | measure on a real Mac (CI has no GPU), with `zenith-papers embed` (papers/s; the log has the Core ML compile time) and `evaluate` in each Settings → device: papers/s, first-use compile time, evaluate vs int8. Then decide: `MLComputeUnits` CPUAndGPU or ALL (Neural Engine), padding to fixed shapes (`GPU_WIDTHS`, full batches) kept or not, batch size; if the GPU is not faster, back to int8 on the CPU. Reference: 15 papers/s per model on the CPU (i9-13900H) |
| S2 | Stats: judging the model | try other plots and metrics (pair accuracy, stars in the first N, NDCG over the viewed part, learning curve: train on earlier lists, test on the next) and keep the ones that say most about the ranking |

## Reference numbers

`zenith-papers evaluate` on 775 rated papers, with the int8 models of release `models-2`:

| | stars in top 10 % | star AUC | tier ρ | pair acc |
|---|---|---|---|---|
| library only | 0.83 | 0.764 | 0.405 | — |
| model (C = 0.1) | 0.96 | 0.923 | 0.696 | 0.892 |

The float models score 1–2 points higher on each metric, within the spread between folds.

bge only (`--models bge`, float models, 733 rated papers): the learned model is level with both models (top 10 %
0.97, AUC 0.909, ρ 0.676), but the cold start is clearly worse (library only: top 10 % 0.75, AUC 0.721, ρ 0.336
instead of 0.88, 0.773, 0.414).

## Open questions
- SPECTER2 vs bge only: decide with ≥ 1 month of tier votes (`zenith-papers evaluate --models bge`), then keep
  only the better model. So far: level once trained, SPECTER2 clearly better at cold start; so perhaps SPECTER2
  for new users and an offer to switch it off after a few weeks.
- If star metrics plateau: cross-list pairs (a star vs non-stars of other lists of the same weeks) and weak pairs
  "star > unseen papers far below it".
- Weight library papers by date added.
- Extra weight for the user's own papers, if they can be detected in the library.
- Merging the data of two computers used in parallel (backup/restore replaces).
- GPU embeddings on Windows and Linux (after G1): NVIDIA via the CUDA execution provider, used only when CUDA 12 +
  cuDNN 9 are found on the host (but onnxruntime-gpu would replace onnxruntime in the installers, much bigger); any
  GPU on Windows via Windows ML (Windows 11 24H2+; its Python support is immature: EPs must be registered with
  onnxruntime by hand); DirectML is in maintenance mode. Drawbacks: untestable in CI, driver-dependent failures,
  slightly different embeddings per device.
