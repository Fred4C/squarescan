# Auftrag für Claude auf dem Mac: SquareScan.app bauen

Diese Datei ist für Claude Code (Claude Desktop, Tab „Code“) auf einem **Intel-Mac** gedacht.

## Ziel

`dist/SquareScan.app` bauen, testen und nach `/Applications` kopieren.

## Schritte

1. Prüfen, ob Python 3.10 oder neuer vorhanden ist. Apples `/usr/bin/python3` (3.9) reicht nicht.
   - Fehlt es, den Nutzer bitten, den macOS-Installer von https://www.python.org/downloads/macos/ zu installieren, oder mit `brew install python` arbeiten, falls Homebrew vorhanden ist.
   - Nichts herunterladen oder installieren, ohne dass der Nutzer zugestimmt hat.
2. `./mac/build_app.sh` im Projektordner ausführen. Das dauert ein paar Minuten, deshalb im Hintergrund oder mit langem Timeout.
   - Das Skript baut für den Prozessor des Macs (Intel: x86_64), signiert ad-hoc und macht eine Startprobe.
3. Bei Fehlern die Ursache beheben und erneut bauen. Häufige Ursachen:
   - Python zu alt.
   - Für ältere macOS-Versionen fehlen Binärpakete. Das Skript nutzt dann ältere OpenCV-Versionen; falls nötig, andere Pakete ebenfalls auf ältere Versionen festlegen.
4. Nach dem Erfolg `cp -R dist/SquareScan.app /Applications/` ausführen, wenn der Nutzer zustimmt.
5. Dem Nutzer berichten: macOS-Version, Prozessor, Speicherort der App und das Ergebnis der Startprobe.

## Hintergrund

Die App ist ein Python/PySide6-Programm (`squarescan_app.py`, Kern in `squarescan.py`). Sie rückt gescannte Dokumente automatisch gerade und entzerrt sie. Am Programmcode soll nichts geändert werden, nur gebaut werden. Ausnahme: Ein Fehler tritt nur auf dem Mac auf. Dann die Änderung klein halten und dem Nutzer erklären.
