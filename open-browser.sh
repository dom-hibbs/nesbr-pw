#!/usr/bin/env bash
# Opens the browser Never Ending Stuff Buying Robot works in (open-browser.bat
# is the Windows equivalent): your own Chrome or Edge, started with a
# remote-debugging port so the app can find and drive it, and with its own
# profile folder (Chrome/Edge ignore that port on your everyday profile).
# Run with --make-shortcut to instead put a "Restock Watcher Browser"
# shortcut that does the same on your desktop (macOS only).
set -u
cd "$(dirname "$0")"
APP_DIR="$(pwd)"

EXE=""
NAME=""
if [ "$(uname)" = "Darwin" ]; then
    for app in "/Applications" "$HOME/Applications"; do
        if [ -z "$EXE" ] && [ -x "$app/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
            EXE="$app/Google Chrome.app/Contents/MacOS/Google Chrome"; NAME="chrome"
        fi
        if [ -z "$EXE" ] && [ -x "$app/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" ]; then
            EXE="$app/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"; NAME="msedge"
        fi
    done
else
    for candidate in google-chrome google-chrome-stable microsoft-edge microsoft-edge-stable chromium chromium-browser; do
        if [ -z "$EXE" ] && command -v "$candidate" >/dev/null 2>&1; then
            EXE="$(command -v "$candidate")"
            case "$candidate" in
                google-chrome*) NAME="chrome" ;;
                microsoft-edge*) NAME="msedge" ;;
                *) NAME="chromium" ;;
            esac
        fi
    done
fi

if [ -z "$EXE" ]; then
    echo "Could not find Google Chrome or Microsoft Edge."
    echo "Install one of them, then try again."
    exit 1
fi

if [ "${1:-}" = "--make-shortcut" ]; then
    if [ "$(uname)" != "Darwin" ] || [ ! -d "$HOME/Desktop" ]; then
        exit 0
    fi
    SHORTCUT="$HOME/Desktop/Restock Watcher Browser.command"
    printf '#!/usr/bin/env bash\nexec "%s/open-browser.sh"\n' "$APP_DIR" > "$SHORTCUT"
    chmod +x "$SHORTCUT"
    exit 0
fi

# Port 9222 must match DEBUG_PORT in app/browser_manager.py. Launching the
# binary directly (rather than `open -a`) starts a separate instance on its
# own profile even if your everyday Chrome/Edge is already running.
nohup "$EXE" \
    --remote-debugging-port=9222 \
    --user-data-dir="$APP_DIR/data/browser_profiles/shared-$NAME" \
    --no-first-run --no-default-browser-check --start-maximized \
    "http://127.0.0.1:8000" >/dev/null 2>&1 &
disown
