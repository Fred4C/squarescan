"""Entzerrt Scans automatisch: Drehung und Scherung (Quadrat -> Raute) werden pro Seite
aus dem Dokument selbst geschätzt – ohne Kalibrierung.

  korrigieren:  .venv/bin/python squarescan.py korrigieren dokument.pdf [...]
                -> dokument_korrigiert.pdf
  schaetzen:    .venv/bin/python squarescan.py schaetzen dokument.pdf
                -> zeigt die erkannten Werte je Seite
  messen:       .venv/bin/python squarescan.py messen testseite_scan.pdf
                -> exakte Messung anhand der gedruckten Testseite (nur zur Kontrolle)

Schätzung: Die Neigung der Waagrechten kommt aus den Textzeilen (Projektionsprofil aller
Tintenpixel), die Neigung der Senkrechten aus fluchtenden Kanten (linker/rechter Textrand,
Tabellenspalten, senkrechte Linien). Drehung = Mittel beider, Scherung = Differenz.
Ohne fluchtende Kanten wird nur gedreht, ohne erkennbare Struktur gar nicht korrigiert.
"""

import argparse
import math
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf

# Schwellen der Schätzung (Kontrast = Schärfe am besten Winkel / typische Schärfe)
MIN_KONTRAST_WAAG = 1.2     # darunter: keine Textzeilen erkannt (Foto, leere Seite)
MIN_KONTRAST_SENK = 1.5     # darunter: keine fluchtenden Kanten -> nur Drehung (Sicherheit kommt v. a. aus der Spanne)
MAX_SPANNE_SENK = 0.02      # Senkrechte mit 3 Lückengrößen geschätzt; größere Spanne = unsicher
MAX_SCHERUNG = 1.0          # größere Scherung ist unplausibel -> nur Drehung
SCHAETZ_DPI = 200

# Geometrie der Testseite (muss zu testseite.py passen), mm, Ursprung oben links
SEITE_H = 297.0
RASTER = np.array([(25 + 20 * i, SEITE_H - (40 + 20 * j))
                   for j in range(12) for i in range(9)], float)
MARKE = np.array([25.0, SEITE_H - 260.0])
PUNKT_D = 3.0
MARKE_KANTE = 6.0


# ---------------------------------------------------------------- Ein-/Ausgabe

def lade_seiten(pfad, render_dpi=300):
    """Liefert eine Liste (bild_bgr, dpi, seitenrechteck_pt | None)."""
    pfad = Path(pfad)
    if pfad.suffix.lower() != ".pdf":
        img = cv2.imread(str(pfad), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Kann Bild nicht lesen: {pfad}")
        try:
            dpi = pymupdf.Pixmap(str(pfad)).xres or None
        except Exception:
            dpi = None
        return [(img, dpi if dpi and dpi > 72 else None, None)]

    seiten = []
    doc = pymupdf.open(pfad)
    for page in doc:
        bilder = page.get_images(full=True)
        img = None
        if len(bilder) == 1 and not page.rotation:
            daten = doc.extract_image(bilder[0][0])
            img = cv2.imdecode(np.frombuffer(daten["image"], np.uint8), cv2.IMREAD_COLOR)
        if img is not None:
            dpi = img.shape[1] / (page.rect.width / 72.0)
        else:
            pix = page.get_pixmap(dpi=render_dpi)
            img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR if pix.n == 3 else cv2.COLOR_RGBA2BGR)
            dpi = render_dpi
        seiten.append((img, dpi, page.rect))
    return seiten


def _ist_null(werte):
    return abs(werte[0]) < 1e-9 and abs(werte[1]) < 1e-9


def _pil_wie_original(neu_bgr, modus):
    """Korrigiertes BGR-Bild in den Farbmodus des Originals bringen."""
    from PIL import Image
    rgb = Image.fromarray(cv2.cvtColor(neu_bgr, cv2.COLOR_BGR2RGB))
    if modus == "1":
        return rgb.convert("L").point(lambda v: 255 if v >= 128 else 0).convert("1", dither=Image.Dither.NONE)
    if modus in ("L", "CMYK"):
        return rgb.convert(modus)
    return rgb


def kodiere_wie_original(neu_bgr, original):
    """Kodiert neu_bgr im selben Format, Farbmodus, dpi und mit derselben Kompression wie `original`
    (Bytes oder Pfad). JPEG: gleiche Quantisierungstabellen und Farb-Unterabtastung.
    Rückgabe: (bytes, format)."""
    import io

    from PIL import Image, JpegImagePlugin
    orig = Image.open(io.BytesIO(original) if isinstance(original, (bytes, bytearray)) else original)
    fmt = orig.format if orig.format in ("JPEG", "PNG", "TIFF") else "PNG"
    modus = orig.mode if orig.mode in ("RGB", "L", "CMYK", "1") else "RGB"
    if fmt == "JPEG" and modus == "1":
        modus = "L"
    opt = {k: orig.info[k] for k in ("dpi", "icc_profile") if orig.info.get(k)}
    if fmt == "JPEG":
        opt["qtables"] = orig.quantization
        sampling = JpegImagePlugin.get_sampling(orig)
        if sampling != -1:
            opt["subsampling"] = sampling
        if orig.info.get("progressive") or orig.info.get("progression"):
            opt["progressive"] = True
        if orig.info.get("exif"):
            opt["exif"] = orig.info["exif"]
    elif fmt == "TIFF":
        kompression = orig.info.get("compression")
        if kompression and kompression != "raw":
            opt["compression"] = kompression
    puffer = io.BytesIO()
    _pil_wie_original(neu_bgr, modus).save(puffer, format=fmt, **opt)
    return puffer.getvalue(), fmt


def korrigiere_datei(quelle, werte, ziel):
    """Schreibt `quelle` mit den Korrekturwerten [(drehung, scherung) je Seite] nach `ziel`.

    Ergebnis wie das Original: gleiches Dateiformat, gleiche Pixelzahl, dpi und Seitengröße,
    gleiche Kompression (JPEG mit denselben Quantisierungstabellen und derselben Unterabtastung,
    PNG/Flate bzw. TIFF-Kompression wie im Original), gleicher Farbmodus.
    Seiten ohne Korrektur werden bitgenau übernommen. Interpolation: Lanczos.
    """
    quelle, ziel = Path(quelle), Path(ziel)
    if quelle.resolve() == ziel.resolve():
        raise ValueError(f"Ziel wäre die Quelldatei selbst: {ziel}")
    seiten = lade_seiten(quelle)
    if len(werte) != len(seiten):
        raise ValueError("Anzahl der Korrekturwerte passt nicht zur Seitenzahl.")

    if quelle.suffix.lower() == ".pdf":
        src = pymupdf.open(quelle)
        out = pymupdf.open()
        for i, ((img, _, rect), w) in enumerate(zip(seiten, werte)):
            if _ist_null(w):
                out.insert_pdf(src, from_page=i, to_page=i)   # bitgenau übernehmen
                continue
            neu = korrigiere_bild(img, A_aus_parametern(*w))
            bilder = src[i].get_images(full=True)
            if len(bilder) == 1 and not src[i].rotation:
                # eingebettetes Bild in seiner Originalkodierung (JPEG bleibt DCT, sonst PNG/Flate)
                daten, _ = kodiere_wie_original(neu, src.extract_image(bilder[0][0])["image"])
            else:
                _, png = cv2.imencode(".png", neu)   # Seite war gerendert -> verlustfrei
                daten = png.tobytes()
            page = out.new_page(width=rect.width, height=rect.height)
            page.insert_image(page.rect, stream=daten)
        if src.metadata:
            out.set_metadata({k: v for k, v in src.metadata.items() if v and k != "format"})
        out.save(ziel, garbage=3, deflate=True)
        return ziel

    if _ist_null(werte[0]):
        shutil.copy2(quelle, ziel)
        return ziel
    neu = korrigiere_bild(seiten[0][0], A_aus_parametern(*werte[0]))
    daten, _ = kodiere_wie_original(neu, quelle)
    ziel.write_bytes(daten)
    return ziel


# ------------------------------------------------------------- Geometrie

def drehung(grad):
    r = math.radians(grad)
    return np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])


def A_aus_parametern(drehung_grad, scherung_grad):
    """Verzerrung Seite -> Scan: Waagrechte um drehung+scherung/2 geneigt,
    Senkrechte um drehung-scherung/2. Ihre Umkehrung ist die Korrektur."""
    h = math.radians(scherung_grad)
    return drehung(drehung_grad + scherung_grad / 2) @ np.array([[1.0, math.sin(h)],
                                                                 [0.0, math.cos(h)]])


def korrigiere_bild(img, A, interpolation=cv2.INTER_LANCZOS4):
    """Entzerrt um die Bildmitte: Ausgabepixel o holt sich den Wert von A @ (o - c) + c."""
    A = np.asarray(A, float)
    h, w = img.shape[:2]
    c = np.array([w / 2, h / 2])
    M = np.hstack([A, (c - A @ c)[:, None]])
    return cv2.warpAffine(img, M, (w, h),
                          flags=interpolation | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))


# ------------------------------------------------------------- Schätzung

def _schaerfe(a, b, vz, winkel):
    """Projektion u = a + vz*b*tan(w); Schärfe = Summe der quadrierten Histogrammwerte."""
    t = np.tan(np.radians(winkel))
    u = np.round(a[None, :] + vz * b[None, :] * t[:, None]).astype(np.int64)
    u -= u.min(axis=1, keepdims=True)
    return np.array([np.square(np.bincount(r)).astype(np.float64).sum() for r in u])


def _suche_winkel(a, b, vz, bereich=3.0):
    grob = np.arange(-bereich, bereich + 1e-9, 0.05)
    s = np.concatenate([_schaerfe(a, b, vz, grob[i:i + 20]) for i in range(0, len(grob), 20)])
    best = grob[s.argmax()]
    fein = np.arange(best - 0.08, best + 0.08 + 1e-9, 0.002)
    sf = np.concatenate([_schaerfe(a, b, vz, fein[i:i + 20]) for i in range(0, len(fein), 20)])
    i = int(sf.argmax())
    t = fein[i]
    if 0 < i < len(sf) - 1:  # parabolische Verfeinerung
        y0, y1, y2 = sf[i - 1:i + 2]
        n = y0 - 2 * y1 + y2
        if n != 0:
            t += (y0 - y2) / (2 * n) * 0.002
    return float(t), float(sf.max() / np.median(s))


def _seitenkanten(tinte, luecke):
    """Tintenpixel mit mindestens `luecke` weißen Pixeln links oder rechts davon."""
    cs = np.cumsum(np.pad(tinte, ((0, 0), (luecke + 1, luecke + 1))), axis=1, dtype=np.int32)
    xi = np.arange(tinte.shape[1]) + luecke + 1
    links = cs[:, xi - 1] - cs[:, xi - luecke - 1]
    rechts = cs[:, xi + luecke] - cs[:, xi]
    return (tinte == 1) & ((links == 0) | (rechts == 0))


def schaetze_verzerrung(img, dpi, rand_mm=6, luecken_mm=(3, 4, 6), max_punkte=250000):
    """Schätzt Drehung und Scherung einer Seite aus ihrem Inhalt.

    Rückgabe: dict mit drehung, scherung (Grad), waag, senk (Neigungen oder None),
    stufe ("voll" | "nur_drehung" | "keine") und hinweis (Text für die Anzeige).
    """
    grau = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    f = SCHAETZ_DPI / (dpi or 300)
    g = cv2.resize(grau, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    r = int(rand_mm / 25.4 * SCHAETZ_DPI)      # Scannerränder/Schatten ignorieren
    g = g[r:-r, r:-r]
    otsu, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    tinte = (g < min(otsu, 160)).astype(np.uint8)
    rng = np.random.default_rng(0)

    def punkte(maske):
        ys, xs = np.nonzero(maske)
        if len(xs) > max_punkte:
            i = rng.choice(len(xs), max_punkte, replace=False)
            xs, ys = xs[i], ys[i]
        return xs.astype(float), ys.astype(float)

    keine = {"drehung": 0.0, "scherung": 0.0, "waag": None, "senk": None, "stufe": "keine"}
    xh, yh = punkte(tinte)
    if len(xh) < 2000:
        return {**keine, "hinweis": "Kein Inhalt erkannt – nicht korrigiert."}
    waag, k_waag = _suche_winkel(yh, xh, -1)
    if k_waag < MIN_KONTRAST_WAAG:
        return {**keine, "hinweis": "Keine Textzeilen erkannt (Foto?) – nicht korrigiert."}

    # Senkrechte: mit mehreren Lückengrößen schätzen; nur ein stabiles Ergebnis zählt
    ergebnisse = []
    for luecke_mm in luecken_mm:
        xv, yv = punkte(_seitenkanten(tinte, int(luecke_mm / 25.4 * SCHAETZ_DPI)))
        if len(xv) < 500:
            break
        ergebnisse.append(_suche_winkel(xv, yv, +1))
    senk = None
    if len(ergebnisse) == len(luecken_mm):
        winkel = np.array([w for w, _ in ergebnisse])
        if (np.ptp(winkel) <= MAX_SPANNE_SENK
                and np.median([k for _, k in ergebnisse]) >= MIN_KONTRAST_SENK
                and abs(waag - np.median(winkel)) <= MAX_SCHERUNG):
            senk = float(np.median(winkel))
    if senk is None:
        return {"drehung": waag, "scherung": 0.0, "waag": waag, "senk": None, "stufe": "nur_drehung",
                "hinweis": "Senkrechte nicht sicher erkennbar – nur Drehung korrigiert."}
    return {"drehung": (waag + senk) / 2, "scherung": waag - senk, "waag": waag, "senk": senk,
            "stufe": "voll", "hinweis": "Drehung und Scherung automatisch erkannt."}


# -------------------------------------------------- Testseite (nur Kontrolle)

def finde_punkte(grau, px):
    _, bw = cv2.threshold(grau, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    n, _, st, cen = cv2.connectedComponentsWithStats(bw)
    flaeche_punkt = math.pi * (PUNKT_D / 2 * px) ** 2
    flaeche_marke = (MARKE_KANTE * px) ** 2
    punkte, marken = [], []
    for i in range(1, n):
        _, _, w, h, a = st[i]
        seiten = w / h
        fuell = a / (w * h)
        if 0.5 * flaeche_punkt < a < 1.6 * flaeche_punkt and 0.7 < seiten < 1.4 and fuell > 0.65:
            punkte.append(cen[i])
        elif 0.6 * flaeche_marke < a < 1.6 * flaeche_marke and 0.6 < seiten < 1.6 and fuell > 0.75:
            marken.append(cen[i])
    return np.array(punkte), marken


def messe(img, dpi):
    """Passt das Punktraster der Testseite an. Liefert dict mit A (Seite -> Bild, dimensionslos)."""
    px = dpi / 25.4
    punkte, marken = finde_punkte(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), px)
    if len(marken) == 0 or len(punkte) < 20:
        raise ValueError(f"Testseite nicht erkannt ({len(punkte)} Punkte, {len(marken)} Marken).")
    alle = np.vstack([punkte, *marken])
    bestes = None
    for marke_px in marken[:12]:
        for k in range(4):  # Seite kann in 90°-Schritten gedreht eingelegt sein
            R = drehung(90 * k)
            M = np.hstack([px * R, (marke_px - px * R @ MARKE)[:, None]])
            for _ in range(6):
                d = np.linalg.norm((RASTER @ M[:, :2].T + M[:, 2])[:, None] - alle[None], axis=2)
                j, ok = d.argmin(1), d.min(1) < 4 * px
                if ok.sum() < 20:
                    break
                M_neu, _ = cv2.estimateAffine2D(RASTER[ok], alle[j[ok]], ransacReprojThreshold=0.5 * px)
                if M_neu is None:
                    break
                M = M_neu
            else:
                d = np.linalg.norm((RASTER @ M[:, :2].T + M[:, 2])[:, None] - alle[None], axis=2)
                ok = d.min(1) < 0.5 * px
                rest = d.min(1)[ok]
                kandidat = (int(ok.sum()), -rest.mean(), k, M, rest)
                if bestes is None or kandidat[:2] > bestes[:2]:
                    bestes = kandidat
    if bestes is None or bestes[0] < 60:
        raise ValueError("Raster konnte nicht zugeordnet werden.")
    anzahl, _, k, M, rest = bestes
    return {"A": M[:, :2] / px @ drehung(90 * k).T, "k": k, "anzahl": anzahl,
            "rest_mm_mittel": rest.mean() / px}


def kenngroessen(A):
    ax, ay = A[:, 0], A[:, 1]
    winkel = math.degrees(math.acos(ax @ ay / np.linalg.norm(ax) / np.linalg.norm(ay)))
    return {"massstab_x_prozent": (np.linalg.norm(ax) - 1) * 100,
            "massstab_y_prozent": (np.linalg.norm(ay) - 1) * 100,
            "neigung_waagrechte_grad": math.degrees(math.atan2(ax[1], ax[0])),
            "neigung_senkrechte_grad": math.degrees(math.atan2(-ay[0], ay[1])),
            "scherung_grad": 90 - winkel}


# ------------------------------------------------------------------ Befehle

def _seiten_der_dateien(pfade):
    for pfad in pfade:
        try:
            seiten = lade_seiten(pfad)
        except ValueError as e:
            sys.exit(str(e))
        yield pfad, seiten


def cmd_schaetzen(args):
    for pfad, seiten in _seiten_der_dateien(args.dateien):
        for nr, (img, dpi, _) in enumerate(seiten, 1):
            s = schaetze_verzerrung(img, dpi)
            print(f"{pfad} [Seite {nr}]: Drehung {s['drehung']:+.3f}°, Scherung {s['scherung']:+.3f}°"
                  f" – {s['hinweis']}")


def cmd_korrigieren(args):
    for pfad, seiten in _seiten_der_dateien(args.dateien):
        pfad = Path(pfad)
        if args.ausgabe_ordner:
            ziel = Path(args.ausgabe_ordner) / pfad.name
            ziel.parent.mkdir(parents=True, exist_ok=True)
        else:
            ziel = pfad.with_name(pfad.stem + "_korrigiert" + pfad.suffix)
        werte = []
        for nr, (img, dpi, _) in enumerate(seiten, 1):
            s = schaetze_verzerrung(img, dpi)
            scherung = 0.0 if args.nur_drehung else s["scherung"]
            print(f"  Seite {nr}: Drehung {s['drehung']:+.3f}°, Scherung {scherung:+.3f}° – {s['hinweis']}")
            werte.append((s["drehung"], scherung))
        try:
            korrigiere_datei(pfad, werte, ziel)
        except ValueError as e:
            sys.exit(str(e))
        print(f"{pfad} -> {ziel}")


def cmd_messen(args):
    for pfad, seiten in _seiten_der_dateien(args.dateien):
        for nr, (img, dpi, _) in enumerate(seiten, 1):
            try:
                m = messe(img, dpi or 300)
            except ValueError as e:
                print(f"{pfad} [Seite {nr}]: {e}")
                continue
            kg = kenngroessen(m["A"])
            print(f"{pfad} [Seite {nr}]: Waagrechte {kg['neigung_waagrechte_grad']:+.3f}°, "
                  f"Senkrechte {kg['neigung_senkrechte_grad']:+.3f}°, Scherung {kg['scherung_grad']:+.3f}°, "
                  f"Maßstab {kg['massstab_x_prozent']:+.2f} % / {kg['massstab_y_prozent']:+.2f} % "
                  f"({m['anzahl']} Punkte, Rest Ø {m['rest_mm_mittel']:.3f} mm)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="befehl", required=True)

    s = sub.add_parser("korrigieren", help="Scans automatisch entzerren")
    s.add_argument("dateien", nargs="+", help="PDF- oder Bilddateien")
    s.add_argument("-o", "--ausgabe-ordner", help="Zielordner (sonst NAME_korrigiert.EXT daneben)")
    s.add_argument("--nur-drehung", action="store_true", help="Scherung nicht korrigieren")
    s.set_defaults(fn=cmd_korrigieren)

    s = sub.add_parser("schaetzen", help="Erkannte Drehung/Scherung je Seite anzeigen")
    s.add_argument("dateien", nargs="+")
    s.set_defaults(fn=cmd_schaetzen)

    s = sub.add_parser("messen", help="Gescannte Testseite exakt vermessen (Kontrolle)")
    s.add_argument("dateien", nargs="+")
    s.set_defaults(fn=cmd_messen)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
