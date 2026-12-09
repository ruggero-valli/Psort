#!/usr/bin/env bash
# Start Psort for development: `psort serve` on the project's data/ folder, inside the psort conda env.
cd "$(dirname "$0")"
PY="$(mamba env list | awk '$1=="psort"{print $NF}')/bin/python"
PYTHONPATH="$PWD/src" exec "$PY" -m psort --data-dir data serve "$@"
