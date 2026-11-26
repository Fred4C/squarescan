"""SquareScan – App (macOS/Linux), die Scans automatisch gerade rückt und entzerrt.

Jede Seite wird einzeln bewertet: Drehung und Scherung (Quadrat -> Raute) werden aus dem
Inhalt geschätzt und herausgerechnet. Neue Scans im Eingangsordner werden automatisch
verarbeitet; in der Vorschau lässt sich jede Seite per Regler nachkorrigieren.

Start: .venv/bin/python squarescan_app.py [dateien ...]
"""

import json
import shutil
import sys
import traceback
from pathlib import Path

import cv2
from PySide6.QtCore import (QEvent, QObject, QRectF, QRunnable, QStandardPaths, Qt, QThreadPool, QTimer,
                            QUrl, Signal)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QImage, QKeySequence, QPainter, QPainterPath,
                           QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGraphicsScene, QGraphicsView, QGroupBox, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton,
                               QScrollArea, QSlider, QSpinBox, QSplitter, QToolBar, QVBoxLayout, QWidget)

import squarescan as sk

APP_NAME = "SquareScan"
ENDUNGEN = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
ORIGINALE = "Originale"


# ------------------------------------------------------------------ Hilfen

def app_daten() -> Path:
    p = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    p.mkdir(parents=True, exist_ok=True)
    return p


def zu_pixmap(img):
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    h, w, _ = rgb.shape
    return QPixmap.fromImage(QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy())


def freier_name(ziel: Path) -> Path:
    n = 2
    kandidat = ziel
    while kandidat.exists():
        kandidat = ziel.with_name(f"{ziel.stem} ({n}){ziel.suffix}")
        n += 1
    return kandidat


class Einstellungen:
    def __init__(self):
        self.datei = app_daten() / "einstellungen.json"
        basis = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)) / APP_NAME
        self.werte = {"eingang": str(basis / "Eingang"), "ausgang": str(basis / "Korrigiert"),
                      "ueberwachen": True}
        try:
            self.werte.update(json.loads(self.datei.read_text()))
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.werte[k]

    def __setitem__(self, k, v):
        self.werte[k] = v
        self.datei.write_text(json.dumps(self.werte, indent=2, ensure_ascii=False))


# ------------------------------------------------------------- Hintergrund

class _Signale(QObject):
    fertig = Signal(int, object)
    fehler = Signal(int, str)


class Auftrag(QRunnable):
    def __init__(self, nr, signale, fn, *args):
        super().__init__()
        self.nr, self.signale, self.fn, self.args = nr, signale, fn, args

    def run(self):
        try:
            erg = self.fn(*self.args)
        except Exception as e:  # noqa: BLE001 – Fehler gehen an die Oberfläche
            traceback.print_exc()
            self.signale.fehler.emit(self.nr, f"{type(e).__name__}: {e}")
        else:
            self.signale.fertig.emit(self.nr, erg)


def analysiere(pfad):
    seiten = sk.lade_seiten(pfad)
    return {"seiten": seiten, "schaetzungen": [sk.schaetze_verzerrung(img, dpi) for img, dpi, _ in seiten]}


def korrigiere_und_speichere(pfad, werte, ziel):
    ziel.parent.mkdir(parents=True, exist_ok=True)
    return sk.korrigiere_datei(pfad, werte, ziel)


# ---------------------------------------------------------------- Vorschau

class SeitenAnsicht(QGraphicsView):
    """Alle Seiten untereinander; Mausrad blättert, ⌘/Strg + Mausrad zoomt.

    Für scharfe Darstellung wird jede sichtbare Seite passend zur aktuellen Zoomstufe
    (inkl. Retina-Faktor) mit INTER_AREA verkleinert, statt das große Bild von Qt skalieren zu lassen.
    """
    seite_gewechselt = Signal(int)
    ABSTAND = 80  # Abstand zwischen Seiten in Bildpixeln

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#6f6f6f"))
        self.seiten, self.werte, self.rechtecke, self.bilder, self.raster = [], [], [], [], []
        self.cache, self.anzeige = {}, {}
        self.vorher = False
        self._eingepasst = True
        self._aktuelle = 0
        self.timer = QTimer(self, singleShot=True, interval=40)
        self.timer.timeout.connect(self._aktualisiere)
        self.verticalScrollBar().valueChanged.connect(self._gescrollt)
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.timer.start())

    # ----- Inhalt
    def leeren(self):
        self.scene().clear()
        self.seiten, self.werte, self.rechtecke, self.bilder, self.raster = [], [], [], [], []
        self.cache, self.anzeige = {}, {}

    def setze_seiten(self, seiten, werte, raster_an):
        self.leeren()
        self.seiten = seiten
        self.werte = list(werte) if werte else [None] * len(seiten)
        breite = max(img.shape[1] for img, _, _ in seiten)
        y = 0.0
        for img, dpi, _ in seiten:
            h, w = img.shape[:2]
            x = (breite - w) / 2
            klein = cv2.resize(img, None, fx=0.1, fy=0.1, interpolation=cv2.INTER_AREA)  # Platzhalter
            item = self.scene().addPixmap(zu_pixmap(klein))
            item.setTransformationMode(Qt.SmoothTransformation)
            item.setScale(w / klein.shape[1])
            item.setPos(x, y)
            self.bilder.append(item)
            self.raster.append(self._raster(x, y, w, h, (dpi or 300) / 25.4, raster_an))
            self.rechtecke.append(QRectF(x, y, w, h))
            y += h + self.ABSTAND
        a = self.ABSTAND
        self.scene().setSceneRect(-a, -a, breite + 2 * a, y + a)
        self._aktuelle = 0
        self.einpassen()

    def _raster(self, x0, y0, w, h, px_mm, sichtbar):
        items = []
        for schritt, alpha in ((10, 70), (50, 170)):
            pfad = QPainterPath()
            d = schritt * px_mm
            x = 0.0
            while x <= w:
                pfad.moveTo(x0 + x, y0)
                pfad.lineTo(x0 + x, y0 + h)
                x += d
            y = 0.0
            while y <= h:
                pfad.moveTo(x0, y0 + y)
                pfad.lineTo(x0 + w, y0 + y)
                y += d
            pen = QPen(QColor(220, 0, 0, alpha))
            pen.setCosmetic(True)
            item = self.scene().addPath(pfad, pen)
            item.setVisible(sichtbar)
            items.append(item)
        return items

    def setze_raster(self, an):
        for items in self.raster:
            for item in items:
                item.setVisible(an)

    def setze_werte(self, i, w):
        self.werte[i] = w
        self.anzeige.pop(i, None)
        self.timer.start()

    def setze_alle_werte(self, werte):
        self.werte = list(werte)
        self.anzeige.clear()
        self.timer.start()

    def setze_vorher(self, an):
        self.vorher = an
        self.anzeige.clear()
        self.timer.start()

    # ----- Darstellung
    def _bild(self, i):
        img = self.seiten[i][0]
        if self.vorher or self.werte[i] is None:
            return img
        c = self.cache.get(i)
        if c is None or c[0] != self.werte[i]:
            c = (self.werte[i], sk.korrigiere_bild(img, sk.A_aus_parametern(*self.werte[i]), cv2.INTER_CUBIC))
            self.cache[i] = c
        return c[1]

    def _aktualisiere(self):
        if not self.seiten:
            return
        faktor = min(1.0, self.transform().m11() * self.devicePixelRatioF())
        faktor = max(0.02, round(faktor, 3))
        sicht = self.mapToScene(self.viewport().rect()).boundingRect()
        nah = sicht.adjusted(0, -sicht.height(), 0, sicht.height())
        for i, r in enumerate(self.rechtecke):
            if not r.intersects(nah):
                self.cache.pop(i, None)  # Speicher sparen
                continue
            schluessel = (None if self.vorher else self.werte[i], faktor)
            if self.anzeige.get(i) == schluessel:
                continue
            img = self._bild(i)
            if faktor < 1:
                img = cv2.resize(img, None, fx=faktor, fy=faktor, interpolation=cv2.INTER_AREA)
            self.bilder[i].setPixmap(zu_pixmap(img))
            self.bilder[i].setScale(r.width() / img.shape[1])
            self.anzeige[i] = schluessel

    def _gescrollt(self):
        self.timer.start()
        if not self.rechtecke:
            return
        mitte = self.mapToScene(self.viewport().rect().center()).y()
        i = min(range(len(self.rechtecke)), key=lambda k: abs(self.rechtecke[k].center().y() - mitte))
        if i != self._aktuelle:
            self._aktuelle = i
            self.seite_gewechselt.emit(i)

    def zeige_seite(self, i):
        if 0 <= i < len(self.rechtecke):
            self._aktuelle = i
            self.centerOn(self.rechtecke[i].center())

    def einpassen(self):
        if not self.rechtecke:
            return
        r = self.rechtecke[self._aktuelle]
        vp = self.viewport().rect()
        s = min(vp.width() / (r.width() + self.ABSTAND), vp.height() / (r.height() + self.ABSTAND))
        self.resetTransform()
        self.scale(s, s)
        self.centerOn(r.center())
        self._eingepasst = True
        self.timer.start()

    def zoom(self, faktor):
        self._eingepasst = False
        self.scale(faktor, faktor)
        self.timer.start()

    def wheelEvent(self, e):
        if e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            self.zoom(1.0015 ** e.angleDelta().y())
        else:
            super().wheelEvent(e)  # Mausrad: durch die Seiten scrollen

    def viewportEvent(self, e):
        if e.type() == QEvent.NativeGesture and e.gestureType() == Qt.ZoomNativeGesture:
            self.zoom(1 + e.value())
            return True
        return super().viewportEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._eingepasst:
            self.einpassen()
        self.timer.start()


class Regler(QWidget):
    """Schieberegler + Zahlenfeld (Grad), gekoppelt."""
    geaendert = Signal()

    def __init__(self, bereich=3.0, schritt=0.005):
        super().__init__()
        self.faktor = 1 / schritt
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(-bereich * self.faktor), int(bereich * self.faktor))
        self.feld = QDoubleSpinBox()
        self.feld.setRange(-bereich, bereich)
        self.feld.setDecimals(3)
        self.feld.setSingleStep(schritt)
        self.feld.setSuffix(" °")
        self.feld.setMinimumWidth(95)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.feld)
        self.slider.valueChanged.connect(lambda v: self._setze(v / self.faktor, melden=True))
        self.feld.valueChanged.connect(lambda v: self._setze(v, melden=True))
        self._sperre = False

    def _setze(self, v, melden):
        if self._sperre:
            return
        self._sperre = True
        self.feld.setValue(v)
        self.slider.setValue(round(v * self.faktor))
        self._sperre = False
        if melden:
            self.geaendert.emit()

    def setze(self, v):
        self._setze(v, melden=False)

    def wert(self):
        return self.feld.value()


# -------------------------------------------------------------- Hauptfenster

class Hauptfenster(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1400, 900)
        self.setAcceptDrops(True)

        self.einst = Einstellungen()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)   # PyMuPDF ist nicht threadsicher -> seriell
        self.auftraege, self.auftrag_nr = {}, 0
        self.signale = _Signale(self)    # lebt im GUI-Thread -> Slots laufen im GUI-Thread
        self.signale.fertig.connect(lambda nr, erg: self.auftraege.pop(nr)[0](erg))
        self.signale.fehler.connect(lambda nr, msg: self.auftraege.pop(nr)[1](msg))
        self.eintraege = []              # Index = Zeile in der Liste
        self.aktuell = None              # {"eintrag", "seiten"}
        self.beobachtet = {}             # pfad -> (größe, mtime, stabil)
        self.in_arbeit = set()

        self._baue_oberflaeche()
        self.ordner_timer = QTimer(self, interval=1500)
        self.ordner_timer.timeout.connect(self._pruefe_eingang)
        self._ueberwachung_setzen(self.einst["ueberwachen"])

    # ---------- Aufbau
    def _baue_oberflaeche(self):
        tb = QToolBar("Werkzeuge")
        tb.setMovable(False)
        self.addToolBar(tb)
        tb.addAction(QAction("Dateien öffnen …", self, shortcut=QKeySequence.Open, triggered=self._oeffnen))
        tb.addAction(QAction("Aus Liste entfernen", self, triggered=self._entferne_auswahl))
        tb.addSeparator()
        tb.addAction(QAction("Eingang zeigen", self, triggered=lambda: self._zeige_ordner("eingang")))
        tb.addAction(QAction("Ausgang zeigen", self, triggered=lambda: self._zeige_ordner("ausgang")))

        # links: Liste
        self.liste = QListWidget()
        self.liste.setWordWrap(True)
        self.liste.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.liste.currentRowChanged.connect(self._auswahl)
        self.liste.setContextMenuPolicy(Qt.CustomContextMenu)
        self.liste.customContextMenuRequested.connect(self._kontextmenue)
        for taste in (Qt.Key_Delete, Qt.Key_Backspace):
            QShortcut(taste, self.liste, activated=self._entferne_auswahl, context=Qt.WidgetShortcut)
        b_entf = QPushButton("Ausgewählte entfernen")
        b_entf.setToolTip("Einträge aus der Liste entfernen (Entf). Dateien bleiben erhalten.")
        b_entf.clicked.connect(self._entferne_auswahl)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(6, 6, 6, 6)
        ll.addWidget(QLabel("<b>Scans</b>  <span style='color:gray'>(Dateien hierher ziehen)</span>"))
        ll.addWidget(self.liste)
        ll.addWidget(b_entf)

        # Mitte: Vorschau
        self.ansicht = SeitenAnsicht()
        self.ansicht.seite_gewechselt.connect(self._seite_gescrollt)
        self.knopf_vorher = QPushButton("Vorher zeigen (Leertaste)")
        self.knopf_vorher.setCheckable(True)
        self.knopf_vorher.setShortcut(Qt.Key_Space)
        self.knopf_vorher.toggled.connect(self._vorher_umschalten)
        self.raster = QCheckBox("mm-Raster")
        self.raster.setChecked(True)
        self.raster.toggled.connect(self.ansicht.setze_raster)
        self.seite = QSpinBox()
        self.seite.setMinimum(1)
        self.seite.setPrefix("Seite ")
        self.seite.valueChanged.connect(self._seite_gewaehlt)
        leiste = QHBoxLayout()
        for w in (self.knopf_vorher, self.raster, self.seite):
            leiste.addWidget(w)
        leiste.addStretch(1)
        for text, fn in (("−", lambda: self.ansicht.zoom(1 / 1.25)), ("+", lambda: self.ansicht.zoom(1.25)),
                         ("Einpassen", self.ansicht.einpassen)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            leiste.addWidget(b)
        self.vorschau_info = QLabel()
        self.vorschau_info.setWordWrap(True)
        mitte = QWidget()
        ml = QVBoxLayout(mitte)
        ml.setContentsMargins(6, 6, 6, 6)
        ml.addLayout(leiste)
        ml.addWidget(self.ansicht, 1)
        ml.addWidget(self.vorschau_info)

        # rechts: Regler + Automatik
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        self.gk = QGroupBox("Korrektur dieser Seite")
        fk = QFormLayout(self.gk)
        self.erkannt = QLabel("–")
        self.erkannt.setWordWrap(True)
        fk.addRow(self.erkannt)
        self.r_drehung = Regler()
        self.r_scherung = Regler()
        fk.addRow("Drehung", self.r_drehung)
        fk.addRow("Scherung (Raute)", self.r_scherung)
        self.r_drehung.geaendert.connect(self._regler_geaendert)
        self.r_scherung.geaendert.connect(self._regler_geaendert)
        knoepfe = QHBoxLayout()
        self.b_auto = QPushButton("Automatisch")
        self.b_auto.setToolTip("Regler auf die erkannten Werte zurücksetzen")
        self.b_auto.clicked.connect(lambda: self._setze_seitenwerte(None))
        self.b_null = QPushButton("Keine Korrektur")
        self.b_null.setToolTip("Seite unverändert lassen (wird bitgenau übernommen)")
        self.b_null.clicked.connect(lambda: self._setze_seitenwerte((0.0, 0.0)))
        knoepfe.addWidget(self.b_auto)
        knoepfe.addWidget(self.b_null)
        fk.addRow(knoepfe)
        self.b_speichern = QPushButton("Datei neu speichern")
        self.b_speichern.setToolTip("Datei mit den eingestellten Werten aller Seiten in den Ausgang speichern")
        self.b_speichern.clicked.connect(lambda: self._speichere(self.aktuell["eintrag"]))
        fk.addRow(self.b_speichern)

        ga = QGroupBox("Automatik")
        al = QFormLayout(ga)
        self.cb_ueberwachen = QCheckBox("Eingangsordner überwachen")
        self.cb_ueberwachen.toggled.connect(self._ueberwachung_setzen)
        al.addRow(self.cb_ueberwachen)
        for key, titel in (("eingang", "Eingang"), ("ausgang", "Ausgang")):
            lbl = QLabel(self.einst[key])
            lbl.setWordWrap(True)
            zeile = QWidget()
            zl = QHBoxLayout(zeile)
            zl.setContentsMargins(0, 0, 0, 0)
            zl.addWidget(lbl, 1)
            b = QPushButton("Ändern …")
            b.clicked.connect(lambda _=False, k=key, l=lbl: self._waehle_ordner(k, l))
            zl.addWidget(b)
            al.addRow(titel, zeile)
        self.l_status = QLabel()
        self.l_status.setWordWrap(True)
        al.addRow(self.l_status)
        hinweis = QLabel("Neue Scans im Eingang werden automatisch korrigiert und im Ausgang im Format "
                         f"und in der Kompression des Originals gespeichert. Originale kommen danach in den Unterordner „{ORIGINALE}“.")
        hinweis.setWordWrap(True)
        hinweis.setStyleSheet("color: gray")
        al.addRow(hinweis)

        rl.addWidget(self.gk)
        rl.addWidget(ga)
        rl.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(rechts)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setMinimumWidth(360)

        split = QSplitter()
        for w in (links, mitte, scroll):
            split.addWidget(w)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 780, 380])
        self.setCentralWidget(split)
        self._bedienung_aktiv(False)

    def _bedienung_aktiv(self, an):
        for w in (self.r_drehung, self.r_scherung, self.b_auto, self.b_null, self.b_speichern):
            w.setEnabled(an)

    # ---------- Hintergrundaufträge
    def _starte(self, fn, args, fertig, fehler):
        self.auftrag_nr += 1
        self.auftraege[self.auftrag_nr] = (fertig, fehler)
        self.pool.start(Auftrag(self.auftrag_nr, self.signale, fn, *args))

    # ---------- Einträge
    def _zeile(self, e):
        return next((i for i, x in enumerate(self.eintraege) if x is e), None)

    def _ist_aktuell(self, e):
        return self.aktuell is not None and self.aktuell["eintrag"] is e

    def _neuer_eintrag(self, pfad, aus_eingang):
        e = {"pfad": Path(pfad), "aus_eingang": aus_eingang, "status": "⏳ wird analysiert …",
             "schaetzungen": None, "werte": None, "ausgabe": None}
        self.eintraege.append(e)
        self.liste.addItem(QListWidgetItem())
        self._zeige_status(e)
        if self.liste.currentRow() < 0:
            self.liste.setCurrentRow(len(self.eintraege) - 1)
        self._starte(analysiere, (e["pfad"],), lambda erg: self._analysiert(e, erg),
                     lambda msg: self._fehler(e, msg))

    def _zeige_status(self, e):
        z = self._zeile(e)
        if z is None:
            return  # aus der Liste entfernt – Verarbeitung läuft still weiter
        self.liste.item(z).setText(f"{e['pfad'].name}\n{e['status']}")
        if self._ist_aktuell(e):
            self._info_aktualisieren()

    def _fehler(self, e, msg):
        e["status"] = f"⚠️ Fehler: {msg}"
        self.in_arbeit.discard(e["pfad"])
        self._zeige_status(e)

    def _analysiert(self, e, erg):
        e["schaetzungen"] = erg["schaetzungen"]
        e["werte"] = [(s["drehung"], s["scherung"]) for s in erg["schaetzungen"]]
        if self._ist_aktuell(e):
            self.ansicht.setze_alle_werte(e["werte"])
            self._seite_anzeigen(self.seite.value() - 1)
        elif self._zeile(e) == self.liste.currentRow():
            self._zeige_seiten(e, erg["seiten"])
        self._speichere(e)

    def _speichere(self, e):
        ziel = e["ausgabe"] or freier_name(Path(self.einst["ausgang"]) / e["pfad"].name)
        e["status"] = "⏳ wird gespeichert …"
        self._zeige_status(e)

        def fertig(ziel_ist):
            e["ausgabe"] = ziel_ist
            stufen = {s["stufe"] for s in e["schaetzungen"]}
            zusatz = (" – teils nur gedreht" if "nur_drehung" in stufen else "") + \
                     (" – teils unverändert" if "keine" in stufen else "")
            e["status"] = f"✅ {ziel_ist.name}{zusatz}"
            self._zeige_status(e)
            self._original_wegraeumen(e)
            self.statusBar().showMessage(f"Gespeichert: {ziel_ist}", 6000)

        self._starte(korrigiere_und_speichere, (e["pfad"], list(e["werte"]), ziel),
                     fertig, lambda msg: self._fehler(e, msg))

    def _original_wegraeumen(self, e):
        self.in_arbeit.discard(e["pfad"])
        if not e["aus_eingang"] or not e["pfad"].exists():
            return
        ziel = freier_name(e["pfad"].parent / ORIGINALE / e["pfad"].name)
        ziel.parent.mkdir(exist_ok=True)
        shutil.move(str(e["pfad"]), ziel)
        e["pfad"], e["aus_eingang"] = ziel, False
        self._zeige_status(e)

    def _entferne_auswahl(self):
        zeilen = {self.liste.row(it) for it in self.liste.selectedItems()}
        if not zeilen and self.liste.currentRow() >= 0:
            zeilen = {self.liste.currentRow()}
        for z in sorted(zeilen, reverse=True):
            e = self.eintraege.pop(z)
            if self._ist_aktuell(e):
                self.aktuell = None
            self.liste.takeItem(z)
        if self.aktuell is None:
            self.ansicht.leeren()
            self.vorschau_info.clear()
            self.erkannt.setText("–")
            self._bedienung_aktiv(False)
            if self.liste.currentRow() >= 0:
                self._auswahl(self.liste.currentRow())

    def _kontextmenue(self, pos):
        if self.liste.itemAt(pos) is None:
            return
        menue = QMenu(self)
        menue.addAction("Aus Liste entfernen", self._entferne_auswahl)
        e = self.eintraege[self.liste.row(self.liste.itemAt(pos))]
        if e["ausgabe"]:
            menue.addAction("Korrigierte Datei zeigen",
                            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(e["ausgabe"].parent))))
        menue.exec(self.liste.mapToGlobal(pos))

    # ---------- Auswahl & Vorschau
    def _auswahl(self, zeile):
        if zeile < 0 or zeile >= len(self.eintraege):
            return
        e = self.eintraege[zeile]
        if self._ist_aktuell(e):
            return
        self.vorschau_info.setText("Lade Vorschau …")
        self._starte(sk.lade_seiten, (e["pfad"],), lambda seiten: self._zeige_seiten(e, seiten),
                     lambda msg: self.vorschau_info.setText(f"Vorschau nicht möglich: {msg}"))

    def _zeige_seiten(self, e, seiten):
        if self.liste.currentRow() < 0 or self._zeile(e) != self.liste.currentRow():
            return
        self.aktuell = {"eintrag": e, "seiten": seiten}
        self.seite.blockSignals(True)
        self.seite.setMaximum(len(seiten))
        self.seite.setSuffix(f" / {len(seiten)}")
        self.seite.setValue(1)
        self.seite.blockSignals(False)
        self.seite.setVisible(len(seiten) > 1)
        self.ansicht.setze_seiten(seiten, e["werte"], self.raster.isChecked())
        self._seite_anzeigen(0)

    def _seite_gewaehlt(self, nr):
        self.ansicht.zeige_seite(nr - 1)
        self._seite_anzeigen(nr - 1)

    def _seite_gescrollt(self, i):
        self.seite.blockSignals(True)
        self.seite.setValue(i + 1)
        self.seite.blockSignals(False)
        self._seite_anzeigen(i)

    def _seite_anzeigen(self, i):
        """Regler und Erkennungs-Text für Seite i."""
        if not self.aktuell:
            return
        e = self.aktuell["eintrag"]
        bereit = e["werte"] is not None
        self._bedienung_aktiv(bereit)
        mehrseitig = len(self.aktuell["seiten"]) > 1
        self.gk.setTitle(f"Korrektur von Seite {i + 1}" if mehrseitig else "Korrektur dieser Seite")
        if bereit:
            s = e["schaetzungen"][i]
            self.erkannt.setText(f"<b>Erkannt:</b> Drehung {s['drehung']:+.3f}°, Scherung {s['scherung']:+.3f}°"
                                 f"<br><span style='color:gray'>{s['hinweis']}</span>")
            self.r_drehung.setze(e["werte"][i][0])
            self.r_scherung.setze(e["werte"][i][1])
        else:
            self.erkannt.setText("Wird analysiert …")
        self._info_aktualisieren()

    def _setze_seitenwerte(self, werte):
        """werte=None -> erkannte Werte der aktuellen Seite."""
        e, i = self.aktuell["eintrag"], self.seite.value() - 1
        s = e["schaetzungen"][i]
        self._werte_uebernehmen(e, i, werte if werte is not None else (s["drehung"], s["scherung"]))
        self.r_drehung.setze(e["werte"][i][0])
        self.r_scherung.setze(e["werte"][i][1])

    def _regler_geaendert(self):
        e, i = self.aktuell["eintrag"], self.seite.value() - 1
        self._werte_uebernehmen(e, i, (self.r_drehung.wert(), self.r_scherung.wert()))

    def _werte_uebernehmen(self, e, i, w):
        e["werte"][i] = w
        self.ansicht.setze_werte(i, w)
        e["status"] = "✏️ geändert – „Datei neu speichern“ übernimmt die Werte"
        self._zeige_status(e)

    def _vorher_umschalten(self, an):
        self.knopf_vorher.setText("Nachher zeigen (Leertaste)" if an else "Vorher zeigen (Leertaste)")
        self.ansicht.setze_vorher(an)

    def _info_aktualisieren(self):
        if not self.aktuell:
            return
        e = self.aktuell["eintrag"]
        txt = f"<b>{e['pfad'].name}</b> – {e['status']}"
        if e["ausgabe"]:
            txt += f"<br>Ausgabe: {e['ausgabe']}"
        self.vorschau_info.setText(txt)

    # ---------- Dateien & Ordner
    def _oeffnen(self):
        pfade, _ = QFileDialog.getOpenFileNames(self, "Scans öffnen", "",
                                                "Scans (*.pdf *.png *.jpg *.jpeg *.tif *.tiff)")
        for p in pfade:
            self._neuer_eintrag(p, aus_eingang=False)

    def _zeige_ordner(self, key):
        p = Path(self.einst[key])
        p.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def _waehle_ordner(self, key, label):
        p = QFileDialog.getExistingDirectory(self, "Ordner wählen", self.einst[key])
        if p:
            self.einst[key] = p
            label.setText(p)
            self.beobachtet.clear()
            self._ueberwachung_setzen(self.einst["ueberwachen"])

    def _ueberwachung_setzen(self, an):
        self.einst["ueberwachen"] = an
        if self.cb_ueberwachen.isChecked() != an:
            self.cb_ueberwachen.setChecked(an)  # löst diese Methode erneut aus
            return
        if an:
            for key in ("eingang", "ausgang"):
                Path(self.einst[key]).mkdir(parents=True, exist_ok=True)
            self.ordner_timer.start()
            self.l_status.setText("🟢 Überwachung aktiv – wartet auf neue Scans.")
            self._pruefe_eingang()
        else:
            self.ordner_timer.stop()
            self.l_status.setText("⚪ Überwachung aus.")

    def _pruefe_eingang(self):
        eingang = Path(self.einst["eingang"])
        try:
            dateien = [p for p in eingang.iterdir()
                       if p.is_file() and p.suffix.lower() in ENDUNGEN and not p.name.startswith(".")]
        except OSError:
            self.l_status.setText(f"⚠️ Eingang nicht lesbar: {eingang}")
            return
        for p in set(self.beobachtet) - set(dateien):
            del self.beobachtet[p]
        for p in dateien:
            if p in self.in_arbeit:
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            sig = (st.st_size, st.st_mtime)
            alt = self.beobachtet.get(p)
            stabil = alt[2] + 1 if alt and alt[:2] == sig and st.st_size > 0 else 0
            self.beobachtet[p] = (*sig, stabil)
            if stabil >= 1:  # zweimal unverändert -> Scanprogramm ist fertig mit Schreiben
                del self.beobachtet[p]
                self.in_arbeit.add(p)
                self._neuer_eintrag(p, aus_eingang=True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.suffix.lower() in ENDUNGEN:
                self._neuer_eintrag(p, aus_eingang=False)

    def closeEvent(self, e):
        self.ordner_timer.stop()
        self.pool.waitForDone(10000)
        super().closeEvent(e)


class App(QApplication):
    """Fängt unter macOS Dateien ab, die aufs Dock-Symbol gezogen oder per „Öffnen mit“ kommen."""

    def __init__(self, argv):
        super().__init__(argv)
        self.fenster = None
        self.wartend = []

    def event(self, e):
        if e.type() == QEvent.FileOpen:
            if Path(e.file()).suffix.lower() in ENDUNGEN:
                if self.fenster:
                    self.fenster._neuer_eintrag(e.file(), aus_eingang=False)
                else:
                    self.wartend.append(e.file())
            return True
        return super().event(e)


def main():
    app = App(sys.argv)
    app.setApplicationName(APP_NAME)
    fenster = Hauptfenster()
    app.fenster = fenster
    fenster.show()
    for pfad in app.wartend + [a for a in sys.argv[1:] if Path(a).suffix.lower() in ENDUNGEN]:
        fenster._neuer_eintrag(pfad, aus_eingang=False)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
