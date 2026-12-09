#!/usr/bin/env bash
# Install the Psort launcher in the applications menu (and on the Desktop with --desktop).
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
sed "s|@ROOT@|$ROOT|g" "$ROOT/scripts/psort.desktop.in" >"$APPS/psort.desktop"
chmod +x "$APPS/psort.desktop"
update-desktop-database "$APPS" 2>/dev/null
echo "installed $APPS/psort.desktop"
if [ "$1" = "--desktop" ]; then
    DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
    cp "$APPS/psort.desktop" "$DESK/psort.desktop"
    chmod +x "$DESK/psort.desktop"
    gio set "$DESK/psort.desktop" metadata::trusted true 2>/dev/null
    echo "installed $DESK/psort.desktop"
fi
