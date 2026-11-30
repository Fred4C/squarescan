# SquareScan

Rückt Scans automatisch gerade und entzerrt sie, z. B. wenn der Scanner aus einem Quadrat eine Raute macht.
Jede Seite wird einzeln bewertet:

- **Drehung** wird an den Textzeilen erkannt.
- **Scherung** (Raute) wird an Kanten erkannt, die senkrecht übereinander liegen: linker Textrand, Spalten, senkrechte Linien.

Eine Kalibrierung ist nicht nötig. Wenn eine Seite keine sicheren senkrechten Kanten hat, wird nur gedreht. Bei Fotos oder leeren Seiten wird nichts verändert.
Die Größe (Maßstab) wird nicht korrigiert, weil ein normales Dokument sie nicht verrät.

## So sieht es aus

Die App unter macOS 12 mit dem Testscan aus `testdaten/`. Die Vorschau zeigt ein mm-Raster, rechts stehen die erkannten Werte und die Regler.

**Vorher**: der Scan, wie er vom Scanner kommt. Die Textzeilen laufen schräg durch das Raster.

![SquareScan: Scan vor der Korrektur](bilder/app-vorher.png)

**Nachher**: der korrigierte Scan. Erkannt wurden eine Drehung von 0,947° und eine Scherung von 0,170°. Die Zeilen liegen jetzt gerade im Raster.

![SquareScan: Scan nach der Korrektur](bilder/app-nachher.png)

## App auf dem Mac (Intel, ab macOS 12 Monterey)

### Herunterladen

1. Unter [Releases](https://github.com/Fred4C/squarescan/releases/latest) die Datei `SquareScan-x86_64.zip` herunterladen.
2. Per Doppelklick entpacken und `SquareScan.app` in den Ordner **Programme** ziehen. Eine ältere Version vorher in den Papierkorb legen.

Die App ist für Intel-Macs gebaut. Auf Macs mit Apple-Chip läuft sie voraussichtlich über Rosetta 2; getestet ist das nicht.

Jede Code-Änderung baut GitHub zusätzlich automatisch unter [Actions](https://github.com/Fred4C/squarescan/actions). Diese Testversionen
liegen dort unter „Artifacts“, lassen sich nur mit GitHub-Konto herunterladen und werden nach 90 Tagen gelöscht.

### Erster Start

- Die App hat keine Signatur von Apple. Beim ersten Mal deshalb **Rechtsklick → Öffnen → Öffnen**.
- Die Frage nach dem Zugriff auf „Dokumente“ mit **Erlauben** beantworten.
- Startet die App nicht, zeigt dieser Befehl im Terminal die Fehlermeldung:
  ```bash
  /Applications/SquareScan.app/Contents/MacOS/SquareScan
  ```

## Benutzung

- **Automatisch** (Schalter „Eingangsordner überwachen“ im Bereich Automatik): Wenn du in den Eingang scannst, wird der Scan korrigiert nach `Dokumente/SquareScan/Korrigiert` gespeichert.
  Das Original kommt in `Eingang/Originale`.
- **Von Hand:** Dateien ins Fenster oder aufs Dock-Symbol ziehen, oder „Dateien öffnen …“ wählen.
- **Kontrolle:**
  - Vorschau aller Seiten untereinander mit mm-Raster. Mit dem **Mausrad** blätterst du durch die Seiten.
  - Die **Leertaste** zeigt vorher bzw. nachher.
  - Zoomen mit ⌘ + Scrollen (Linux: Strg + Scrollen), Zwei-Finger-Zoom oder den Knöpfen − / +.
- **Eingreifen:** Für jede Seite gibt es Regler für Drehung und Scherung.
  - **Automatisch** setzt die Regler auf die erkannten Werte zurück, **Keine Korrektur** setzt beide auf 0.
  - **Datei neu speichern** übernimmt die eingestellten Werte.
- **Liste aufräumen:** Einträge markieren und **Entf** drücken oder „Ausgewählte entfernen“ wählen. Die Dateien bleiben dabei erhalten.
- **Qualität:** Ergebnisse haben dasselbe Format, dieselbe Auflösung und dieselbe Kompression wie das Original,
  z. B. JPEG im PDF mit denselben JPEG-Einstellungen oder TIFF mit derselben Kompression.
  Seiten ohne Korrektur werden unverändert übernommen.

## Linux

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python squarescan_app.py                              # App
.venv/bin/python squarescan.py korrigieren dokument.pdf         # -> dokument_korrigiert.pdf
.venv/bin/python squarescan.py schaetzen dokument.pdf           # erkannte Werte je Seite anzeigen
```

Die App legt unter Linux ihre Ordner in `~/Dokumente/SquareScan` an.

## Mac-App selbst bauen

Normalerweise baut GitHub die App, siehe [.github/workflows/mac-intel.yml](.github/workflows/mac-intel.yml).
Auf einem Mac geht es auch direkt, dafür ist Python 3.10 oder neuer von [python.org](https://www.python.org/downloads/macos/) nötig:

```bash
./mac/build_app.sh                      # -> dist/SquareScan.app und dist/SquareScan-<Prozessor>.zip
```

Das Skript wählt alle Pakete so aus, dass die App ab **macOS 12** läuft ([mac/macos12-versionen.txt](mac/macos12-versionen.txt)).
Es prüft danach jede Programmdatei der App ([mac/pruefe_macos_version.py](mac/pruefe_macos_version.py)) und macht eine Startprobe.
Neuere Paketversionen setzen macOS 14 oder neuer voraus, deshalb die festen Versionen.

## Testdaten

In [testdaten/](testdaten/) liegen eine DIN-A4-Testseite mit Fließtext, zwei Spalten und Grafiken
(`testseite_vorlage.pdf`, zum Ausdrucken) und ihr Scan vom HP-Scanner (`testseite_scan.pdf`, gescannt unter macOS 12.7.6).
Damit lässt sich die Automatik ausprobieren:

```bash
.venv/bin/python squarescan.py schaetzen testdaten/testseite_scan.pdf
```

## Dateien

| Datei | Inhalt |
|---|---|
| `squarescan.py` | Kern: Erkennung, Korrektur, Speichern wie das Original; Kommandozeile |
| `squarescan_app.py` | App (PySide6) |
| `mac/` | Mac-Build, Startskript, Prüfung der macOS-Version |
| `testdaten/` | Testseite (Vorlage) und ihr Scan |
| `bilder/` | Beispielbilder für die README |
| `LICENSE` | Lizenztext (AGPL-3.0) |

## Lizenz

SquareScan steht unter der **GNU Affero General Public License v3.0** (AGPL-3.0), siehe [LICENSE](LICENSE).
Grund: Die App enthält PyMuPDF, das selbst unter der AGPL-3.0 steht.

Verwendete Bibliotheken und ihre Lizenzen (sie sind in der Mac-App enthalten):

| Bibliothek | Lizenz |
|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) / MuPDF | AGPL-3.0 |
| [Qt for Python (PySide6)](https://www.qt.io/qt-for-python) / Qt | LGPL-3.0 |
| [OpenCV](https://opencv.org) (opencv-python-headless) | Apache-2.0 |
| [NumPy](https://numpy.org) | BSD-3-Clause |
| [Pillow](https://python-pillow.org) | MIT-CMU (HPND) |
| [Python](https://www.python.org) | PSF-Lizenz |
| [PyInstaller](https://pyinstaller.org) (nur zum Bauen der Mac-App) | GPL-2.0 mit Ausnahme für gebaute Programme |

Die Qt-Bibliotheken liegen in der Mac-App als eigene, austauschbare Dateien (`SquareScan.app/Contents/Frameworks`).
