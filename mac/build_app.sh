#!/bin/bash
# Baut dist/SquareScan.app auf einem Mac – für den Prozessor dieses Macs (Intel: x86_64).
# Voraussetzung: Python 3.10+ (python.org-Installer oder `brew install python`).
set -euo pipefail
cd "$(dirname "$0")/.."

MACOS="$(sw_vers -productVersion)"
ARCH="$(uname -m)"
echo "== macOS $MACOS, Prozessor $ARCH"

# Python 3.10+ suchen (Apples /usr/bin/python3 ist 3.9 und reicht nicht)
PY=""
for k in "${PYTHON:-}" python3.13 python3.12 python3.11 python3.10 \
         /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
         /usr/local/bin/python3 /opt/homebrew/bin/python3 python3; do
  [ -z "$k" ] && continue
  if command -v "$k" >/dev/null 2>&1 && "$k" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$(command -v "$k")"; break
  fi
done
if [ -z "$PY" ]; then
  echo "FEHLER: Python 3.10 oder neuer fehlt. Installieren: https://www.python.org/downloads/macos/"
  exit 1
fi
echo "== Python: $PY ($("$PY" --version))"

rm -rf .venv-mac build dist/SquareScan.app
"$PY" -m venv .venv-mac
.venv-mac/bin/pip install --upgrade pip
# Feste Versionen, die noch unter macOS 12 (Monterey) laufen – unabhängig davon, auf welchem macOS gebaut wird
MIN_MACOS="12.0"
.venv-mac/bin/pip install --only-binary=:all: -r requirements.txt -c mac/macos12-versionen.txt pyinstaller

echo "== Selbsttest der Bibliotheken"
.venv-mac/bin/python -c "import cv2, numpy, pymupdf, PIL, PySide6, squarescan; print('ok', cv2.__version__, PySide6.__version__, pymupdf.VersionBind)"

.venv-mac/bin/pyinstaller --noconfirm --clean --windowed \
  --name SquareScan \
  --osx-bundle-identifier local.squarescan \
  squarescan_app.py

echo "== Mindestversion prüfen (macOS $MIN_MACOS)"
.venv-mac/bin/python mac/pruefe_macos_version.py dist/SquareScan.app "$MIN_MACOS"
plutil -replace LSMinimumSystemVersion -string "$MIN_MACOS" dist/SquareScan.app/Contents/Info.plist

# Ad-hoc signieren, damit macOS die lokal gebaute App startet
codesign --force --deep --sign - dist/SquareScan.app

echo "== Startprobe"
dist/SquareScan.app/Contents/MacOS/SquareScan & PID=$!
sleep 8
if kill -0 "$PID" 2>/dev/null; then kill "$PID"; echo "App startet ✓"; else echo "WARNUNG: App hat sich sofort beendet"; exit 1; fi

( cd dist && rm -f "SquareScan-$ARCH.zip" && ditto -c -k --keepParent SquareScan.app "SquareScan-$ARCH.zip" )
echo
echo "Fertig: $(pwd)/dist/SquareScan.app  (Archiv: dist/SquareScan-$ARCH.zip)"
echo "Installieren: cp -R dist/SquareScan.app /Applications/"
