#!/usr/bin/env bash
# Install the Psort launcher in the applications menu (and on the Desktop with --desktop).
#   install-desktop.sh [--browser] [--desktop]
# Default: "Psort App" (its own window, per-user data folder). --browser: "Psort", the server in the
# background + the browser, on the project's data/ folder.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APPS="$HOME/.local/share/applications"
NAME=psort-app
DESK_COPY=
for arg in "$@"; do
    case "$arg" in
        --browser) NAME=psort ;;
        --desktop) DESK_COPY=1 ;;
    esac
done
mkdir -p "$APPS"
sed "s|@ROOT@|$ROOT|g" "$ROOT/scripts/$NAME.desktop.in" >"$APPS/$NAME.desktop"
chmod +x "$APPS/$NAME.desktop"
update-desktop-database "$APPS" 2>/dev/null
echo "installed $APPS/$NAME.desktop"
if [ -n "$DESK_COPY" ]; then
    DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
    cp "$APPS/$NAME.desktop" "$DESK/$NAME.desktop"
    chmod +x "$DESK/$NAME.desktop"
    gio set "$DESK/$NAME.desktop" metadata::trusted true 2>/dev/null
    echo "installed $DESK/$NAME.desktop"
fi
