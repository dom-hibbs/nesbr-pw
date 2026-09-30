#!/usr/bin/env bash
# One-click setup + launch for macOS/Linux (start.bat is the Windows equivalent).
set -u
cd "$(dirname "$0")"

mkdir -p data/logs
LOGFILE=data/logs/setup.log
echo "==== $(date) ====" > "$LOGFILE"

# Prefer python3.12 specifically - some packages this app uses don't yet
# ship ready-to-install builds for very new Python versions like 3.13/3.14,
# which causes confusing install failures. Fall back to python3 if 3.12
# isn't found under its own name (e.g. Homebrew's default python3 is 3.12).
PYTHON=""
for candidate in python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
        version=$("$candidate" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")' 2>/dev/null)
        if [ "$version" = "3.12" ]; then
            PYTHON="$candidate"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo "Could not find Python 3.12. Install it from python.org, or with"
    echo "Homebrew: brew install python@3.12"
    echo "Other Python versions installed alongside it are fine."
    read -r -p "Press Enter to exit..." _
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Setting up for the first time - this can take a few minutes..."
    if ! "$PYTHON" -m venv .venv >> "$LOGFILE" 2>&1; then
        echo
        echo "FAILED to create the Python environment. Details were saved to $LOGFILE"
        cat "$LOGFILE"
        read -r -p "Press Enter to exit..." _
        exit 1
    fi
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing required packages - this can take a few minutes the first time..."
python -m pip install --upgrade pip >> "$LOGFILE" 2>&1
if ! pip install -r requirements.txt >> "$LOGFILE" 2>&1; then
    echo
    echo "FAILED to install required packages. Full details were saved to $LOGFILE"
    echo "Showing the last 40 lines below:"
    echo
    tail -n 40 "$LOGFILE"
    read -r -p "Press Enter to exit..." _
    exit 1
fi

# The app works in your own Chrome/Edge, which you open yourself through
# this shortcut - it needs no separate browser download.
chmod +x open-browser.sh
./open-browser.sh --make-shortcut >> "$LOGFILE" 2>&1

echo "Starting Never Ending Stuff Buying Robot..."
if [ "$(uname)" = "Darwin" ]; then
    echo "If you haven't already, open its browser by double-clicking"
    echo "\"Restock Watcher Browser\" on your desktop (or run ./open-browser.sh)."
else
    echo "If you haven't already, open its browser by running ./open-browser.sh"
fi

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

echo
echo "Never Ending Stuff Buying Robot has stopped."
read -r -p "Press Enter to exit..." _
