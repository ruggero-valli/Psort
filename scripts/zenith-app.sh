#!/usr/bin/env bash
# Open Zenith in its own window, from this checkout, in the zenith conda env, on the per-user data folder
# (~/.local/share/zenith-papers). Arguments go to `zenith-papers`, e.g. --data-dir DIR, app --debug.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV="$HOME/.local/miniforge3/envs/zenith"
# The conda env has GTK but not WebKitGTK: the system's typelibs (gir1.2-webkit2-4.x) are used too.
SYS_GI="$(dirname "$(ls /usr/lib/*/girepository-1.0/WebKit2-4.*.typelib 2>/dev/null | head -1)")"
export GI_TYPELIB_PATH="$ENV/lib/girepository-1.0${SYS_GI:+:$SYS_GI}"
PYTHONPATH="$ROOT/src" exec "$ENV/bin/python" -m zenith_papers "$@"
