#!/usr/bin/env bash
# Desktop launcher: start the Psort server in the background (if it is not already running)
# and open it in the browser.   psort-launch.sh [--stop]
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$HOME/.local/miniforge3/envs/psort/bin/python"
PORT="$(sed -n 's/^port *= *\([0-9]*\).*/\1/p' "$ROOT/src/psort/defaults.toml" | head -1)"
PORT="${PORT:-8765}"
URL="http://127.0.0.1:$PORT/"
PIDFILE="$ROOT/data/server.pid"
LOG="$ROOT/data/server.log"

up() { curl -fs -o /dev/null --max-time 2 "${URL}api/options"; }

if [ "$1" = "--stop" ]; then
    if [ -f "$PIDFILE" ] && kill "$(cat "$PIDFILE")" 2>/dev/null; then
        rm -f "$PIDFILE"
        notify-send -i "$ROOT/src/psort/web/logo.svg" Psort "Server stopped" 2>/dev/null
    else
        notify-send -i "$ROOT/src/psort/web/logo.svg" Psort "Server was not running" 2>/dev/null
    fi
    exit 0
fi

# A server started before the code last changed runs old code: restart it (only our own background server).
if up && [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null \
        && [ -n "$(find "$ROOT/src/psort" -newer "$PIDFILE" -print -quit)" ]; then
    kill "$(cat "$PIDFILE")"
    for _ in $(seq 1 20); do up || break; sleep 0.25; done
fi

if ! up; then
    cd "$ROOT" || exit 1
    PYTHONPATH="$ROOT/src" nohup "$PY" -m psort --data-dir "$ROOT/data" serve --no-browser >>"$LOG" 2>&1 &
    echo $! >"$PIDFILE"
    for _ in $(seq 1 120); do          # the first start loads the language models (~10-20 s)
        up && break
        if ! kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
            notify-send -i "$ROOT/src/psort/web/logo.svg" Psort "Server failed to start: see data/server.log" 2>/dev/null
            exit 1
        fi
        sleep 0.5
    done
fi
xdg-open "$URL" >/dev/null 2>&1 &
