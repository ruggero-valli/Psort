#!/usr/bin/env bash
# Start Psort: python -m psort serve, inside the psort conda env.
cd "$(dirname "$0")"
exec "$(mamba env list | awk '$1=="psort"{print $NF}')/bin/python" -m psort serve "$@"
