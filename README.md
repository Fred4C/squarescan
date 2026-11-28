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

**Nachher**: der korrigierte Scan. Die Zeilen liegen gerade im Raster.

![SquareScan: Scan nach der Korrektur](bilder/app-nachher.png)

<sub>Die Aufnahmen stammen von einer früheren Version, die bei diesem Scan nur die Drehung korrigiert hat. Die aktuelle Version erkennt hier auch die Scherung von 0,17°.</sub>

## App auf dem Mac (Intel, ab macOS 12 Monterey)

### Herunterladen

GitHub baut die App bei jedem Hochladen automatisch auf einem Intel-Mac.

1. Auf GitHub unter [Actions](https://github.com/Fred4C/squarescan/actions) den obersten Lauf mit grünem Haken öffnen.
2. Ganz unten unter **Artifacts** auf `SquareScan-macOS-Intel` klicken.
3. Zweimal entpacken: Der Download enthält `SquareScan-x86_64.zip`, und darin liegt die App.
4. `SquareScan.app` in den Ordner **Programme** ziehen. Eine ältere Version vorher in den Papierkorb legen.

Downloads unter „Artifacts“ löscht GitHub nach 90 Tagen.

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
| `bilder/` | Beispielbilder für die README (Benutzername unkenntlich gemacht) |
| `bildschirmfotos/` | Original-Bildschirmfotos der Mac-App (nur lokal, nicht auf GitHub) |
