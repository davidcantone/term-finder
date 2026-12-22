#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$SCRIPT_DIR"

ARCH="$(uname -m)"
VENV_PY="$SCRIPT_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PY" ]]; then
    echo "Creating virtual environment .venv..."
    python3 -m venv "$SCRIPT_DIR/.venv"
fi

echo "Installing dependencies and PyInstaller..."
"$VENV_PY" -m pip install --upgrade pip --quiet
"$VENV_PY" -m pip install -r "$SCRIPT_DIR/requirements-dev.txt"

echo "Building standalone macOS application ($ARCH)..."
"$VENV_PY" -m PyInstaller \
    --noconfirm \
    --clean \
    --windowed \
    --onedir \
    --name "Term Finder" \
    --paths "$SCRIPT_DIR/src" \
    --collect-submodules pymupdf \
    --collect-submodules openpyxl \
    --collect-submodules docx \
    "$SCRIPT_DIR/scripts/pyinstaller_entry.py"

ZIP_PATH="$SCRIPT_DIR/dist/Term-Finder-macOS-${ARCH}.zip"
rm -f "$ZIP_PATH"
echo "Packaging .app bundle into $ZIP_PATH..."
ditto -c -k --sequesterRsrc --keepParent "$SCRIPT_DIR/dist/Term Finder.app" "$ZIP_PATH"

echo ""
echo "Done:"
echo "  App: $SCRIPT_DIR/dist/Term Finder.app"
echo "  Zip: $ZIP_PATH"
