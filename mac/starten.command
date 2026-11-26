#!/bin/bash
# Startet die App direkt aus dem Quellcode (ohne .app zu bauen). Doppelklick im Finder genügt.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x .venv-mac/bin/python ]; then
  python3 -m venv .venv-mac
  .venv-mac/bin/pip install -r requirements.txt -c mac/macos12-versionen.txt
fi
exec .venv-mac/bin/python squarescan_app.py
