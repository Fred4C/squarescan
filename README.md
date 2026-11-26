# SquareScan

Rückt Scans automatisch gerade und entzerrt sie, z. B. wenn der Scanner aus einem Quadrat eine Raute macht.
Jede Seite wird einzeln bewertet:

- **Drehung** wird an den Textzeilen erkannt.
- **Scherung** (Raute) wird an Kanten erkannt, die senkrecht übereinander liegen: linker Textrand, Spalten, senkrechte Linien.

Eine Kalibrierung ist nicht nötig. Wenn eine Seite keine sicheren senkrechten Kanten hat, wird nur gedreht. Bei Fotos oder leeren Seiten wird nichts verändert.

## App auf dem Mac

### Einrichten (einmalig)

1. **Python 3.10 oder neuer** installieren, z. B. von <https://www.python.org/downloads/macos/>
   oder mit `brew install python`. Das vorinstallierte `python3` von Apple ist zu alt.
2. `dist/SquareScan-mac.zip` (erzeugt mit `./mac/paket_erstellen.sh`) auf den Mac kopieren, entpacken und im Terminal ausführen:
   ```bash
   cd ~/Downloads/SquareScan      # bzw. wohin du den Ordner gelegt hast
   ./mac/build_app.sh
   cp -R dist/SquareScan.app /Applications/
   ```
   Alternativ ohne Build starten: Doppelklick auf `mac/starten.command`.
3. Beim ersten Start fragt macOS nach dem Zugriff auf „Dokumente“ → **Erlauben**.

### Scanner einstellen

In **Digitale Bilder** (Image Capture) bzw. HP Smart:

- **Sichern in:** `Dokumente/SquareScan/Eingang`
- **Format:** PDF oder JPEG, **Auflösung:** 300 dpi
- **„Einzelne Objekte erkennen“ / automatisches Begradigen oder Zuschneiden: AUS**

### Benutzung

- **Automatisch** (Schalter „Eingangsordner überwachen“ im Bereich Automatik): Wenn du in den Eingang scannst, wird der Scan korrigiert nach `Dokumente/SquareScan/Korrigiert` gespeichert.
  Das Original kommt in `Eingang/Originale`.
- **Von Hand:** Dateien ins Fenster oder aufs Dock-Symbol ziehen, oder „Dateien öffnen …“ wählen.
- **Kontrolle:**
  - Vorschau aller Seiten untereinander mit mm-Raster. Mit dem **Mausrad** blätterst du durch die Seiten.
  - Die **Leertaste** zeigt vorher bzw. nachher.
  - Zoomen mit ⌘ + Scrollen oder Zwei-Finger-Zoom.
- **Liste aufräumen:** Einträge markieren und **Entf** drücken oder „Ausgewählte entfernen“ wählen. Die Dateien bleiben dabei erhalten.
- **Qualität:**
  - Ergebnisse haben dasselbe Format, dieselbe Auflösung und dieselbe Kompression wie das Original
    (z. B. JPEG im PDF mit denselben JPEG-Einstellungen, TIFF mit derselben Kompression).
  - Seiten ohne Korrektur werden unverändert übernommen.
- **Eingreifen:** Für jede Seite gibt es Regler für Drehung und Scherung.
  - **Automatisch** setzt die Regler auf die erkannten Werte zurück, **Keine Korrektur** setzt beide auf 0.
  - **Datei neu speichern** übernimmt die eingestellten Werte.

## Kommandozeile (Linux/macOS)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python squarescan.py korrigieren dokument.pdf     # -> dokument_korrigiert.pdf
.venv/bin/python squarescan.py schaetzen dokument.pdf       # erkannte Werte je Seite anzeigen
```

Zur Kontrolle der Automatik gibt es eine Testseite: `testseite.pdf` mit 100 % drucken und scannen.
`squarescan.py messen scan.pdf` vermisst den Scan dann exakt.
