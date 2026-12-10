#!/usr/bin/env bash
# Install "Zenith App" (this checkout, in the zenith conda env, on the per-user data folder) in the
# applications menu, and on the Desktop with --desktop.
#   install-desktop.sh [--desktop]
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APPS="$HOME/.local/share/applications"
NAME=zenith-app
DESK_COPY=
for arg in "$@"; do
    case "$arg" in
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
