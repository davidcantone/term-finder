#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=========================================="
echo "  Term Finder (100% Offline)"
echo "=========================================="

find_python() {
    local candidates=(
        "/Library/Frameworks/Python.framework/Versions/Current/bin/python3"
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"
        "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"
        "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3"
        "/Library/Frameworks/Python.framework/Versions/3.10/bin/python3"
        "/opt/homebrew/bin/python3"
        "/usr/local/bin/python3"
        "$(command -v python3 2>/dev/null || true)"
    )

    for py in "${candidates[@]}"; do
        if [[ -n "$py" && -x "$py" ]]; then
            if "$py" -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
                echo "$py"
                return 0
            fi
        fi
    done
    return 1
}

PYTHON_BIN="$(find_python || true)"

if [[ -z "$PYTHON_BIN" ]]; then
    MSG="Python 3.10 or newer with Tkinter was not found on this Mac.\n\nDownload and install Python for macOS from:\nhttps://www.python.org/downloads/macos/\n\nOnce installed, double-click Start (Mac).command again."
    echo ""
    echo -e "$MSG"
    if command -v osascript >/dev/null 2>&1; then
        osascript -e "display alert \"Python Required\" message \"$MSG\" as warning" >/dev/null 2>&1 || true
    fi
    read -r -p "Press Enter to close this window..."
    exit 1
fi

VENV_DIR="$SCRIPT_DIR/.venv"
VENV_PY="$VENV_DIR/bin/python"

if [[ ! -x "$VENV_PY" ]]; then
    echo "First run: creating local virtual environment in .venv..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

if ! "$VENV_PY" -c "import pymupdf, openpyxl, docx" >/dev/null 2>&1; then
    echo "Installing local dependencies (PyMuPDF, openpyxl, python-docx)..."
    echo "(Internet is only needed on this first run; afterward Term Finder runs 100% offline.)"
    "$VENV_PY" -m pip install --upgrade pip --quiet
    "$VENV_PY" -m pip install -r "$SCRIPT_DIR/requirements.txt"
fi

echo "Launching Term Finder..."
export PYTHONPATH="$SCRIPT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$VENV_PY" -m term_finder
