#!/bin/bash
# Packt alles, was der Mac zum Bauen braucht, nach dist/SquareScan-mac.zip (läuft unter Linux oder macOS).
set -euo pipefail
cd "$(dirname "$0")/.."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/SquareScan/mac" dist
cp squarescan_app.py squarescan.py testseite.py testseite.pdf requirements.txt \
   README.md CLAUDE.md "$TMP/SquareScan/"
cp mac/build_app.sh mac/starten.command mac/MAC-BAUEN.md mac/macos12-versionen.txt mac/pruefe_macos_version.py "$TMP/SquareScan/mac/"
rm -f dist/SquareScan-mac.zip
(cd "$TMP" && zip -qr - SquareScan) > dist/SquareScan-mac.zip
echo "Erstellt: $(pwd)/dist/SquareScan-mac.zip"
