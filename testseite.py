"""Erzeugt die Kontroll-Testseite (A4) zum Vermessen der Scanner-Verzerrung.

Aufbau (alle Maße in mm, Ursprung unten links):
- Punktraster: 9 x 12 schwarze Punkte, Durchmesser 3 mm, Abstand 20 mm,
  Mittelpunkte x = 25..185, y = 40..260. Wird später maschinell ausgewertet.
- Orientierungsmarke: Der Punkt oben links (25, 260) ist ein gefülltes Quadrat.
- Prüfquadrat 140 x 140 mm (35..175 / 50..190) liegt zwischen den Punkten
  und berührt keinen davon -> visuelle Kontrolle (Quadrat vs. Raute).
- Lineale unten und links zum Nachmessen des Ausdrucks.

Benötigt zusätzlich reportlab (nur zum Neuerzeugen der PDF): .venv/bin/pip install reportlab
Aufruf: .venv/bin/python testseite.py [ausgabe.pdf]
"""

import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

GRID_X = [25 + 20 * i for i in range(9)]   # 25 .. 185
GRID_Y = [40 + 20 * j for j in range(12)]  # 40 .. 260
DOT_D = 3.0
MARKER = 6.0
SQUARE = (35, 50, 140)  # x0, y0, Kantenlänge


def ruler(c, x0, y0, length, horizontal):
    c.setLineWidth(0.2)
    for i in range(length + 1):
        tick = 4 if i % 10 == 0 else (2.5 if i % 5 == 0 else 1.5)
        if horizontal:
            c.line((x0 + i) * mm, y0 * mm, (x0 + i) * mm, (y0 + tick) * mm)
        else:
            c.line(x0 * mm, (y0 + i) * mm, (x0 + tick) * mm, (y0 + i) * mm)
        if i % 10 == 0:
            c.setFont("Helvetica", 5)
            if horizontal:
                c.drawCentredString((x0 + i) * mm, (y0 - 2.5) * mm, str(i))
            else:
                c.drawRightString((x0 - 0.8) * mm, (y0 + i - 0.8) * mm, str(i))
    if horizontal:
        c.line(x0 * mm, y0 * mm, (x0 + length) * mm, y0 * mm)
    else:
        c.line(x0 * mm, y0 * mm, x0 * mm, (y0 + length) * mm)


def main(out):
    c = canvas.Canvas(out, pagesize=A4)
    c.setTitle("SquareScan Kontroll-Testseite")
    c.setFillColorRGB(0, 0, 0)
    c.setStrokeColorRGB(0, 0, 0)

    # Kopf
    c.setFont("Helvetica-Bold", 13)
    c.drawString(20 * mm, 284 * mm, "SquareScan – Kontroll-Testseite")
    c.setFont("Helvetica", 7.5)
    c.drawString(20 * mm, 279.5 * mm,
                 "Drucken mit 100 % / \"Tatsächliche Größe\" (NICHT \"An Seite anpassen\"). "
                 "Prüfquadrat nachmessen: beide Kanten 140 mm.")
    c.drawString(20 * mm, 276 * mm,
                 "Scannen: 300 dpi, Farbe oder Graustufen, automatische Begradigung/Zuschnitt AUS. "
                 "Seite mit dem schwarzen Quadrat oben links einlegen.")
    c.drawRightString(190 * mm, 284 * mm, "Raster 20 mm · Punkt Ø 3 mm")

    # Punktraster + Orientierungsmarke
    for y in GRID_Y:
        for x in GRID_X:
            if (x, y) == (GRID_X[0], GRID_Y[-1]):
                h = MARKER / 2
                c.rect((x - h) * mm, (y - h) * mm, MARKER * mm, MARKER * mm,
                       stroke=0, fill=1)
            else:
                c.circle(x * mm, y * mm, DOT_D / 2 * mm, stroke=0, fill=1)

    # Prüfquadrat
    x0, y0, s = SQUARE
    c.setLineWidth(0.5)
    c.rect(x0 * mm, y0 * mm, s * mm, s * mm, stroke=1, fill=0)
    c.setFont("Helvetica", 6)
    c.drawCentredString((x0 + s / 2) * mm, (y0 + s + 1.2) * mm, "140 mm")
    c.saveState()
    c.translate((x0 + s + 1.2) * mm, (y0 + s / 2) * mm)
    c.rotate(-90)
    c.drawCentredString(0, 0, "140 mm")
    c.restoreState()

    # Lineale
    ruler(c, 25, 22, 160, horizontal=True)
    ruler(c, 12, 40, 220, horizontal=False)

    # Fußzeile
    c.setFont("Helvetica", 6.5)
    c.drawString(20 * mm, 12 * mm,
                 "Gerät: ______________________   Modus: Flachbett / Einzug   "
                 "Datum: ____________")

    c.showPage()
    c.save()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "testseite.pdf")
