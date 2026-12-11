"""Turni - colori, foglio di stile Qt e pezzi grafici comuni (intestazioni colorate, pillole, schede, domande)."""
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QStyle, QStyledItemDelegate,
                               QVBoxLayout)

TITOLO = "Turni"

# colori presi dalla pagina di Diaverum
VERDE = "#1c5335"
VERDE_2 = "#2f7a50"
VERDE_CH = "#e3ece6"
GRIGIO = "#6b6b6b"
ARANCIO = "#e86825"
ARANCIO_SC = "#c84603"
PESCA = "#ffebe1"
SFONDO = "#f3f5f4"
LINEA = "#e3e8e5"
ROSSO_GIORNO = "#fdeaea"       # domeniche e giorni chiusi
ROSSO_T = "#c62828"
ERRORE = "#c00000"             # cella fuori regola
ROSA, ROSA_T = "#ffc7ce", "#9c0006"
OK_T = "#2e7d32"
# mansioni (regola 16): sfondo tenue e scritta della pillola
PILLOLA = {"BLU": ("#d6e6f7", "#1f5e9e"), "VERDE": ("#dbefd1", "#3d7a22"), "ARANCIONE": ("#fde3c9", "#a8550d"),
           None: ("#eef1ef", "#2b2b2b")}

def numero(x, cifre=None):
    """Numero all'italiana: 148,5 (virgola, niente zeri inutili)."""
    t = f"{x:.{cifre}f}" if cifre is not None else f"{x:g}"
    return t.replace(".", ",")


QSS = f"""
* {{ font-family: 'Segoe UI'; font-size: 10pt; }}
QMainWindow, #destra, QDialog {{ background: {SFONDO}; }}
#lato {{ background: {VERDE}; }}
#logo {{ color: white; font-size: 22pt; font-weight: 700; }}
#ruolo {{ color: #ffd9c6; font-size: 9pt; }}
#periodo {{ color: #b9d3c4; font-size: 9pt; }}
#gruppo {{ color: #8fb5a0; font-size: 8pt; font-weight: 700; padding-top: 8px; }}
#lato QPushButton {{ color: #eef5f1; background: transparent; border: none; border-radius: 9px;
                     padding: 7px 12px; text-align: left; font-size: 10pt; }}
#lato QPushButton:hover {{ background: rgba(255,255,255,0.11); }}
#lato QPushButton:checked {{ background: rgba(255,255,255,0.18); font-weight: 700; }}
#lato QPushButton:disabled {{ color: #7fa391; }}
#lato QPushButton#aiuto {{ background: transparent; color: white; font-weight: 700; font-size: 12pt;
                           padding: 0; text-align: center; border-radius: 8px; }}
#lato QPushButton#libro {{ background: transparent; font-family: "Segoe UI Emoji"; font-size: 12pt;
                           padding: 0; text-align: center; border-radius: 8px; }}
#lato QPushButton#libro:hover {{ background: rgba(255,255,255,0.11); }}
#lato QPushButton#aiuto:hover {{ background: rgba(255,255,255,0.11); }}
#lato QPushButton#calcola {{ background: {ARANCIO}; color: white; font-weight: 700; padding: 9px 12px; }}
#lato QPushButton#calcola:hover {{ background: {ARANCIO_SC}; }}
#lato QPushButton#calcola:disabled {{ background: #b86a45; color: #f3d6c8; }}
#lato QComboBox {{ background: rgba(255,255,255,0.12); color: white; border: none; border-radius: 8px;
                   padding: 5px 10px; font-weight: 400; min-width: 0; }}
#lato QComboBox QAbstractItemView {{ color: #222; background: white; }}
#titolo {{ font-size: 18pt; font-weight: 700; color: #1d2b24; }}
#nota {{ color: #7a8a82; font-size: 9pt; }}
#avviso {{ color: {ROSSO_T}; font-size: 9pt; font-weight: 700; }}
QComboBox {{ background: white; border: 1px solid #dfe5e2; border-radius: 9px; padding: 5px 12px;
             font-weight: 700; color: {VERDE}; min-width: 130px; }}
QComboBox:disabled {{ color: #9aa8a0; }}
QPushButton {{ background: white; border: 1px solid #dfe5e2; border-radius: 9px; padding: 6px 14px;
               color: {VERDE}; font-weight: 600; }}
QPushButton:hover {{ background: #fff3ec; border-color: {ARANCIO}; }}
QPushButton:disabled {{ color: #a9b5af; background: #f6f7f6; border-color: #e6eae8; }}
QPushButton#primario {{ background: {ARANCIO}; color: white; border: none; }}
QPushButton#primario:hover {{ background: {ARANCIO_SC}; }}
QPushButton#primario:disabled {{ background: #f2c3ab; color: white; }}
QPushButton#piccolo {{ padding: 4px 9px; font-size: 9pt; }}
#scheda {{ background: white; border: 1px solid {LINEA}; border-radius: 13px; }}
#schedaT {{ color: #6b7a72; font-size: 9pt; }}
#schedaV {{ color: #1d2b24; font-size: 18pt; font-weight: 700; }}
#schedaN {{ color: #9aa8a0; font-size: 8pt; }}
#carta {{ background: white; border: 1px solid {LINEA}; border-radius: 13px; }}
#sezione {{ font-size: 11pt; font-weight: 700; color: #1d2b24; }}
QTableWidget {{ border: none; gridline-color: #eef1ef; background: white; selection-background-color: transparent;
                selection-color: black; outline: 0; }}
QTableWidget::item:focus {{ border: none; }}
QTextEdit, QPlainTextEdit {{ background: white; border: none; border-radius: 9px; color: #333; }}
QSplitter::handle {{ background: transparent; }}
QProgressBar {{ background: {VERDE_CH}; border: none; border-radius: 6px; height: 12px; text-align: center;
                color: transparent; }}
QProgressBar::chunk {{ background: {ARANCIO}; border-radius: 6px; }}
QLineEdit, QSpinBox {{ background: white; border: 1px solid #dfe5e2; border-radius: 8px; padding: 5px 8px; }}
QLineEdit:focus, QSpinBox:focus {{ border-color: {ARANCIO}; }}
QMenu {{ background: white; border: 1px solid {LINEA}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {PESCA}; color: #222; }}
QMenu::item:disabled {{ color: {VERDE}; font-weight: 700; }}
QMenu::separator {{ height: 1px; background: {LINEA}; margin: 4px 8px; }}
QToolTip {{ background: {PESCA}; color: {VERDE}; border: 1px solid {ARANCIO}; padding: 6px; border-radius: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cfdcd4; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #cfdcd4; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QRadioButton {{ spacing: 8px; }}
"""

# ruoli dei dati nelle celle delle tabelle
R_CODICE = Qt.UserRole + 1         # codice del turno (o testo)
R_MANSIONE = Qt.UserRole + 2       # BLU / VERDE / ARANCIONE / None
R_STATO = Qt.UserRole + 3          # "rossa", "chiuso", "" ...
R_STILE = Qt.UserRole + 4          # "mod" (modifica non salvata), "fisso" (scritto a mano), ""


class Intestazione(QHeaderView):
    """Intestazione orizzontale con un colore per colonna (gruppo A-1, A-2, B, conteggi, pazienti)."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.colori = []
        self.etichette = []          # testo piccolo sopra i nomi (es. "Gruppo A-1"), uno per gruppo di colonne
        self.setSectionsClickable(True)
        self.setHighlightSections(False)

    def paintSection(self, p, rect, indice):
        if not rect.isValid():
            return
        p.save()
        colore = self.colori[indice] if indice < len(self.colori) else VERDE
        p.fillRect(rect, QColor(colore))
        p.setPen(QPen(QColor(255, 255, 255, 45)))
        stesso = (self.etichette and indice + 1 < len(self.etichette) and indice < len(self.etichette)
                  and self.etichette[indice] and self.etichette[indice] == self.etichette[indice + 1])
        alto = rect.top() + int(rect.height() * 0.4) if stesso else rect.top()   # nel gruppo: niente riga in alto
        p.drawLine(rect.right(), alto, rect.right(), rect.bottom())
        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("white"))
        testo = str(self.model().headerData(indice, Qt.Horizontal, Qt.DisplayRole) or "")
        nomi = rect
        if self.etichette:
            alta = int(rect.height() * 0.4)
            fascia = rect.adjusted(0, 0, 0, -(rect.height() - alta))
            nomi = rect.adjusted(0, alta, 0, 0)
            et = self.etichette[indice] if indice < len(self.etichette) else ""
            if et:
                # la scritta va al centro di tutte le colonne vicine con la stessa etichetta
                a = b = indice
                while a > 0 and a - 1 < len(self.etichette) and self.etichette[a - 1] == et:
                    a -= 1
                while b + 1 < len(self.etichette) and self.etichette[b + 1] == et:
                    b += 1
                x0 = self.sectionViewportPosition(a)
                x1 = self.sectionViewportPosition(b) + self.sectionSize(b)
                piccolo = QFont(self.font())
                piccolo.setBold(False)
                piccolo.setPointSizeF(max(6.0, self.font().pointSizeF() * 0.72))
                p.setFont(piccolo)
                p.setPen(QColor(255, 255, 255, 215))
                p.setClipRect(fascia)
                p.drawText(QRect(x0, fascia.top(), x1 - x0, fascia.height()), Qt.AlignCenter, et)
                p.setClipping(False)
                p.setPen(QPen(QColor(255, 255, 255, 90)))
                if indice == a:
                    p.drawLine(fascia.left() + 3, fascia.bottom(), fascia.right(), fascia.bottom())
                elif indice == b:
                    p.drawLine(fascia.left(), fascia.bottom(), fascia.right() - 3, fascia.bottom())
                else:
                    p.drawLine(fascia.left(), fascia.bottom(), fascia.right(), fascia.bottom())
            p.setFont(f)
            p.setPen(QColor("white"))
        p.drawText(nomi.adjusted(2, 0, -2, 0), Qt.AlignCenter, testo)
        p.restore()


class Pillole(QStyledItemDelegate):
    """Disegna i turni come pillole arrotondate col colore della mansione; rosse le celle fuori regola,
    grassetto quelle scritte a mano, sottolineate (con un punto arancione) le modifiche non salvate."""

    def paint(self, p, opt, idx):
        cod = idx.data(R_CODICE)
        if cod is None:
            return super().paint(p, opt, idx)
        stato = idx.data(R_STATO) or ""
        stile = idx.data(R_STILE) or ""
        r = opt.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if stato == "chiuso":
            p.fillRect(r, QColor(ROSSO_GIORNO))
        elif idx.row() % 2:
            p.fillRect(r, QColor("#fafbfa"))
        else:
            p.fillRect(r, QColor("white"))
        if cod or stato == "rossa":
            if stato == "rossa":
                sf, fg = ERRORE, "white"
            else:
                sf, fg = PILLOLA.get(idx.data(R_MANSIONE), PILLOLA[None])
            h = r.height() - 6
            w = min(r.width() - 6, max(h * 1.5, p.fontMetrics().horizontalAdvance(cod or " ") + 16))
            pill = QRectF(r.center().x() - w / 2 + 0.5, r.top() + 3, w, h)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(sf)))
            p.drawRoundedRect(pill, h / 2.4, h / 2.4)
            f = QFont(opt.font)
            f.setBold(stile in ("fisso", "mod"))
            f.setUnderline(stile == "mod")
            p.setFont(f)
            p.setPen(QColor(fg))
            p.drawText(pill, Qt.AlignCenter, cod)
        if stile == "mod":                       # puntino arancione: modifica non ancora salvata
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ARANCIO))
            p.drawEllipse(QRectF(r.right() - 7, r.top() + 2, 5, 5))
        if opt.state & QStyle.State_MouseOver:
            p.setPen(QPen(QColor(ARANCIO), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r).adjusted(1.5, 1.5, -1.5, -1.5), 5, 5)
        p.restore()


def scheda(titolo, colore=VERDE):
    """Scheda riassuntiva bianca con barra colorata a sinistra. -> (widget, etichetta valore, etichetta nota)"""
    f = QFrame(objectName="scheda")
    h = QHBoxLayout(f)
    h.setContentsMargins(0, 0, 16, 0)
    barra = QFrame()
    barra.setFixedWidth(5)
    barra.setStyleSheet(f"background:{colore}; border-top-left-radius:13px; border-bottom-left-radius:13px;")
    h.addWidget(barra)
    v = QVBoxLayout()
    v.setContentsMargins(14, 8, 0, 8)
    v.setSpacing(0)
    v.addWidget(QLabel(titolo, objectName="schedaT"))
    valore = QLabel("-", objectName="schedaV")
    nota = QLabel("", objectName="schedaN")
    v.addWidget(valore)
    v.addWidget(nota)
    h.addLayout(v)
    return f, valore, nota


# ---------- domande e messaggi (pulsanti in italiano) ----------
def _scatola(padre, icona, testo, pulsanti, predefinito=None):
    m = QMessageBox(padre)
    m.setWindowTitle(TITOLO)
    m.setIcon(icona)
    m.setText(testo)
    bott = {}
    for chiave, etichetta, ruolo in pulsanti:
        bott[m.addButton(etichetta, ruolo)] = chiave
    if predefinito is not None:
        for b, k in bott.items():
            if k == predefinito:
                m.setDefaultButton(b)
    m.exec()
    return bott.get(m.clickedButton())


def info(padre, testo):
    _scatola(padre, QMessageBox.Information, testo, [(True, "OK", QMessageBox.AcceptRole)])


def avviso(padre, testo):
    _scatola(padre, QMessageBox.Warning, testo, [(True, "OK", QMessageBox.AcceptRole)])


def errore(padre, testo):
    _scatola(padre, QMessageBox.Critical, testo[:1].upper() + testo[1:], [(True, "OK", QMessageBox.AcceptRole)])


def domanda(padre, testo, si="Si", no="No", predefinito=True, icona=QMessageBox.Question):
    return bool(_scatola(padre, icona, testo, [(True, si, QMessageBox.YesRole), (False, no, QMessageBox.NoRole)],
                         predefinito))


def si_no_annulla(padre, testo):
    """-> True (si), False (no), None (annulla)"""
    return _scatola(padre, QMessageBox.Question, testo,
                    [(True, "Si, salva", QMessageBox.YesRole), (False, "No", QMessageBox.NoRole),
                     (None, "Annulla", QMessageBox.RejectRole)], True)
