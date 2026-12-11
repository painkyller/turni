"""Turni - pagina "Modifica i turni": i turni calcolati di un mese in una tabella Qt, da modificare a mano.

Clic su una cella -> menu con i turni; con il mouse sopra una cella si può anche premere un tasto
(M P S L F V 1, Canc). A ogni modifica le regole si ricontrollano subito (verifica.py) e le celle fuori
regola diventano rosse. "Salva" scrive Turni.xlsx e Richieste.xlsx (turni scritti a mano); nessun ricalcolo.
Le colonne Paz M/P/S servono a scrivere i pazienti del turno (pazienti.py).
"""
import os
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QIntValidator, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QPushButton, QRadioButton,
                               QSplitter, QStackedWidget, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
                               QTextEdit, QVBoxLayout, QWidget)

import pazienti
import stile
import turni
from calendario import MESI
from excel import COLONNE_SERVIZIO
from regole import ASSENZE, PS, TURNI, ErroreUtente, carica_config, lunga, notte, squadre_A, voluti
from stile import R_CODICE, R_MANSIONE, R_STATO, R_STILE

SCELTE = (("M", "mattina"), ("P", "pomeriggio"), ("S", "notte"), ("MP", "lunga"), (PS, "lunga col serale"),
          ("F", "ferie"), ("104", "permesso 104"), ("VMI", "visita medica"), ("", "vuota (non lavora)"))
TASTI = {Qt.Key_M: "M", Qt.Key_P: "P", Qt.Key_S: "S", Qt.Key_N: "S", Qt.Key_L: "MP", Qt.Key_F: "F",
         Qt.Key_V: "VMI", Qt.Key_1: "104", Qt.Key_Delete: "", Qt.Key_Backspace: "", Qt.Key_0: ""}
CARATTERE_MIN, CARATTERE_MAX = 7, 15
_NIENTE = object()       # nello storico: la cella non aveva una modifica

def _tasto(t):
    return (f"<span style='background:#eef2ef; border:1px solid #cfd8d3; border-radius:4px; color:#1d2b24; "
            f"font-weight:700'>&nbsp;{t}&nbsp;</span>")


SCORCIATOIE = ("<table cellspacing='0' cellpadding='2'>" + "".join(
    f"<tr><td style='padding-right:10px; white-space:nowrap'>{k}</td><td>{v}</td></tr>" for k, v in (
        ("<i>mouse sopra un turno e</i>", ""),
        (" ".join(_tasto(t) for t in "MPS"), "mattina, pomeriggio, notte (anche N)"),
        (_tasto("L"), "lunga (MP)"),
        (f"{_tasto('F')} {_tasto('V')} {_tasto('1')}", "ferie, visita medica, permesso 104"),
        (f"{_tasto('Canc')} {_tasto('0')}", "cella vuota (non lavora)"),
        (_tasto("Ctrl+Z"), "annulla l'ultima modifica"),
        (_tasto("Ctrl+S"), "salva le modifiche"),
        (_tasto("Ctrl") + " + rotella", "testo più grande o più piccolo"),
        (_tasto("Ctrl+0"), "adatta il mese alla finestra"),
        (_tasto("Invio"), "conferma i pazienti scritti (Paz M P S)"),
        (_tasto("Esc"), "rimette il numero di pazienti di prima"),
    )) + "</table>")


class CampoNumero(QStyledItemDelegate):
    """Le caselle dei pazienti: si scrivono solo numeri."""

    def createEditor(self, padre, opt, idx):
        e = QLineEdit(padre)
        e.setValidator(QIntValidator(0, 99, e))
        e.setAlignment(Qt.AlignCenter)
        return e


class Tabella(QTableWidget):
    """Tabella dei turni: tiene la cella sotto il mouse e passa i tasti alla pagina."""

    def __init__(self, pagina):
        super().__init__()
        self.pagina = pagina
        self.setMouseTracking(True)

    def keyPressEvent(self, e):
        if self.pagina.tasto(e):
            return
        super().keyPressEvent(e)

    def leaveEvent(self, e):
        self.pagina.sopra(None, None)
        super().leaveEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:          # Ctrl+rotella: zoom
            self.pagina.zoom(1 if e.angleDelta().y() > 0 else -1)
            return
        super().wheelEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.pagina.adatta_dopo()


class Modifica(QWidget):
    def __init__(self, finestra):
        super().__init__()
        self.finestra = finestra
        self.dati = None                 # None = turni non ancora calcolati (o file da correggere)
        self.bloccato = False
        self.firma = None
        self.nomi_mesi = []
        self.modifiche = {}
        self.storico = []
        self.pazienti = {}
        self.sotto_mouse = None
        self.giorni = []
        self.zoom_manuale = False
        self.carattere = 10
        self._riempio = False            # True mentre si riempie la tabella (niente segnali di modifica)
        self._timer = QTimer(self, singleShot=True, interval=120, timeout=self.adatta)

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        # ---- riga in alto ----
        testa = QHBoxLayout()
        testa.addWidget(QLabel("Modifica i turni", objectName="titolo"))
        testa.addSpacing(18)
        self.b_prima = QPushButton("‹", clicked=lambda: self.sposta(-1))
        self.scelta = QComboBox()
        self.scelta.setMinimumWidth(170)
        self.scelta.activated.connect(lambda _: self.mostra_mese())
        self.b_dopo = QPushButton("›", clicked=lambda: self.sposta(1))
        for b in (self.b_prima, self.scelta, self.b_dopo):
            testa.addWidget(b)
        testa.addSpacing(10)
        b_meno = QPushButton("−", objectName="piccolo", clicked=lambda: self.zoom(-1), toolTip="Testo più piccolo")
        b_piu = QPushButton("+", objectName="piccolo", clicked=lambda: self.zoom(1), toolTip="Testo più grande")
        b_adatta = QPushButton("Adatta", objectName="piccolo", clicked=lambda: self.zoom(0),
                               toolTip="Adatta il mese alla finestra (Ctrl+0)")
        for b in (b_meno, b_piu, b_adatta):
            testa.addWidget(b)
        testa.addStretch()
        self.b_aggiungi = QPushButton("+ Persona", clicked=self.aggiungi_persona,
                                      toolTip="Aggiungi una persona al gruppo A o B (senza ricalcolare)")
        self.b_togli = QPushButton("Togli persona", clicked=lambda: self.togli_persona(),
                                   toolTip="Togli una persona: i suoi turni spariscono (senza ricalcolare)")
        self.b_annulla = QPushButton("Annulla modifiche", clicked=self.annulla)
        self.b_salva = QPushButton("Salva", objectName="primario", clicked=self.salva,
                                   toolTip="Salva le modifiche in Turni.xlsx e Richieste.xlsx (Ctrl+S)")
        for b in (self.b_aggiungi, self.b_togli, self.b_annulla, self.b_salva):
            testa.addWidget(b)
        v.addLayout(testa)

        # ---- schede ----
        schede = QHBoxLayout()
        schede.setSpacing(12)
        f1, self.s_coperti, self.n_coperti = stile.scheda("Giorni coperti", stile.VERDE)
        f2, self.s_regole, self.n_regole = stile.scheda("Regole non rispettate", stile.ARANCIO)
        f3, self.s_ore, self.n_ore = stile.scheda("Ore medie gruppo A", stile.VERDE)
        f4, self.s_mod, self.n_mod = stile.scheda("Modifiche da salvare", stile.ARANCIO)
        for f in (f1, f2, f3, f4):
            f.setMinimumWidth(170)
            schede.addWidget(f)
        schede.addStretch()
        v.addLayout(schede)

        # ---- tabella e pannello a destra ----
        carta = QFrame(objectName="carta")
        ch = QHBoxLayout(carta)
        ch.setContentsMargins(10, 10, 10, 10)
        divisore = QSplitter(Qt.Horizontal)
        ch.addWidget(divisore)
        self.pila = QStackedWidget()
        self.vuoto = QLabel("", alignment=Qt.AlignCenter, wordWrap=True)
        self.vuoto.setStyleSheet("color:#556; font-size:12pt; padding:30px;")
        self.t = Tabella(self)
        self.t.setHorizontalHeader(stile.Intestazione(self.t))
        self.t.verticalHeader().hide()
        self.t.setSelectionMode(QAbstractItemView.NoSelection)
        self.t.setEditTriggers(QAbstractItemView.CurrentChanged | QAbstractItemView.DoubleClicked
                               | QAbstractItemView.AnyKeyPressed)
        self.t.setFocusPolicy(Qt.StrongFocus)
        self.t.setItemDelegate(stile.Pillole(self.t))
        self._campo_numero = CampoNumero(self.t)
        self.t.setShowGrid(True)
        self.t.setWordWrap(False)
        self.t.cellClicked.connect(self.clic)
        self.t.cellEntered.connect(self.sopra)
        self.t.itemChanged.connect(self.cambiata)
        self.t.horizontalHeader().sectionClicked.connect(self.clic_nome)
        self.t.horizontalHeader().setContextMenuPolicy(Qt.CustomContextMenu)
        self.t.horizontalHeader().customContextMenuRequested.connect(self.menu_nome)
        self.pila.addWidget(self.vuoto)
        self.pila.addWidget(self.t)
        divisore.addWidget(self.pila)

        lato = QWidget()
        lato.setMinimumWidth(270)
        lv = QVBoxLayout(lato)
        lv.setContentsMargins(12, 2, 4, 2)
        lv.addWidget(QLabel("Regole non rispettate", objectName="sezione"))
        self.testo = QTextEdit(readOnly=True)
        lv.addWidget(self.testo, 1)
        lv.addWidget(QLabel("Cella sotto il mouse", objectName="sezione"))
        self.dett = QLabel("Porta il mouse su una cella rossa per sapere perché.", objectName="nota", wordWrap=True)
        self.dett.setMinimumHeight(60)
        self.dett.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lv.addWidget(self.dett)
        lv.addWidget(QLabel("Scorciatoie da tastiera", objectName="sezione"))
        tasti = QLabel(SCORCIATOIE, objectName="nota", wordWrap=True)
        tasti.setTextFormat(Qt.RichText)
        lv.addWidget(tasti)
        divisore.addWidget(lato)
        divisore.setStretchFactor(0, 1)
        divisore.setStretchFactor(1, 0)
        divisore.setSizes([1200, 300])
        v.addWidget(carta, 1)

        for tasti, azione in (("Ctrl+Z", self.indietro), ("Ctrl+S", self.salva), ("Ctrl+0", lambda: self.zoom(0))):
            QShortcut(QKeySequence(tasti), self, activated=azione, context=Qt.WindowShortcut)
        self.ricarica()

    # ---------- caricamento ----------
    def ricarica(self):
        mese = self.scelta.currentText()
        self.firma = self._firma()
        try:
            dati = turni.carica_modifica()
        except ErroreUtente as e:
            self._senza_turni(str(e))
            return
        except Exception as e:          # file Excel rovinato o illeggibile: la finestra si apre lo stesso
            turni._errore_imprevisto()
            self._senza_turni("non riesco a leggere Turni.xlsx o Richieste.xlsx (forse sono rovinati: "
                              f"{type(e).__name__}). Ricalcola i turni o rimetti Turni_precedente.xlsx; "
                              "i dettagli sono in errori.log")
            return
        self._usa(dati, mese)

    def _usa(self, dati, mese=None):
        self.dati = dati
        self.cfg, self.cal = dati["cfg"], dati["cal"]
        self.pazienti = pazienti.leggi(turni.percorso(pazienti.FILE))
        self.persone = self.cfg["persone"]
        self.nP, self.nA = len(self.persone), self.cfg["gruppo_A"]
        self.originale = dict(dati["griglia"])
        self.griglia = dict(dati["griglia"])
        self.modifiche, self.storico, self.sotto_mouse = {}, [], None
        self.nomi_mesi = [f"{MESI[m - 1]} {a}" for a, m in self.cal.mesi]
        self.scelta.blockSignals(True)
        self.scelta.clear()
        self.scelta.addItems(self.nomi_mesi)
        self.scelta.setCurrentText(mese if mese in self.nomi_mesi else self.nomi_mesi[0])
        self.scelta.blockSignals(False)
        self.controlla()
        self.mostra_mese()

    def _senza_turni(self, motivo):
        self.dati = None
        self.modifiche, self.storico, self.sotto_mouse = {}, [], None
        self.vuoto.setText("Qui compaiono i turni da modificare a mano dopo il calcolo.\n\n"
                           + motivo[:1].upper() + motivo[1:] + ".")
        self.pila.setCurrentWidget(self.vuoto)
        self.nomi_mesi = []
        self.scelta.clear()
        self.testo.clear()
        for s in (self.s_coperti, self.s_regole, self.s_ore, self.s_mod):
            s.setText("-")
        self._stato_comandi()

    def _firma(self):
        try:
            cfg = carica_config(turni.CARTELLA)
            nomi = ("config.json", cfg["file_turni"], cfg["file_richieste"])
        except Exception:
            nomi = ("config.json",)
        return tuple(os.path.getmtime(turni.percorso(n)) if os.path.exists(turni.percorso(n)) else None
                     for n in nomi)

    def controlla_file(self):
        """Tornando al programma: se i file sono cambiati (es. Richieste.xlsx salvato in Excel) si rileggono."""
        if not self.bloccato and not self.modifiche and self._firma() != self.firma:
            self.ricarica()

    def blocca(self, si):
        self.bloccato = si
        self._stato_comandi()

    def _attivo(self):
        return self.dati is not None and not self.bloccato

    def _stato_comandi(self):
        a = self._attivo()
        for b in (self.b_prima, self.b_dopo, self.scelta, self.b_aggiungi, self.b_togli):
            b.setEnabled(a)
        n = a and bool(self.modifiche)
        self.b_salva.setEnabled(n)
        self.b_annulla.setEnabled(n)

    def lascia(self):
        """Prima di un calcolo, delle impostazioni o della chiusura. False = annullato."""
        if not self.modifiche:
            return True
        r = stile.si_no_annulla(self, f"Ci sono {len(self.modifiche)} modifiche ai turni non salvate.\n"
                                      "Vuoi salvarle prima?\n(No = le modifiche si perdono)")
        if r is None:
            return False
        return self.salva() if r else True

    # ---------- dati ----------
    def fissi(self):
        return turni.fissi_con_modifiche(self.dati["richieste"], self.modifiche)[0]

    def controlla(self):
        self.problemi, self.rosse, _, self.mansioni, _ = turni.controlla(
            self.cal, self.cfg, self.griglia, self.fissi(), self.dati["contesto"])

    def mese(self):
        return self.cal.mesi[self.nomi_mesi.index(self.scelta.currentText())]

    # colonne: 0 data, 1 giorno, 2.. persone, poi M P S, poi Paz M P S
    def c_conta(self, k):
        return 2 + self.nP + k

    def c_paz(self, k):
        return 5 + self.nP + k

    # ---------- tabella ----------
    def mostra_mese(self):
        if self.dati is None:
            return
        self._riempio = True
        t = self.t
        self.sotto_mouse = None
        self.giorni = self.cal.del_mese(self.mese())
        if hasattr(self.finestra, "mese_mostrato"):
            self.finestra.mese_mostrato(self.mese())
        colonne = ["Data", "Giorno"] + self.persone + ["M", "P", "S", "Paz M", "Paz P", "Paz S"]
        t.clear()
        t.clearSpans()               # la riga del totale del mese prima (es. febbraio) non deve unire un giorno
        for c in range(t.columnCount()):
            t.setItemDelegateForColumn(c, None)
        t.setColumnCount(len(colonne))
        t.setRowCount(len(self.giorni) + 1)
        t.setHorizontalHeaderLabels(colonne)
        colori = [stile.VERDE] * self.nA
        for k, sq in enumerate(squadre_A(self.nA)):
            for p in sq:
                colori[p] = (stile.VERDE, stile.VERDE_2)[k]
        colori += [stile.GRIGIO] * (self.nP - self.nA)
        t.horizontalHeader().colori = [stile.VERDE, stile.VERDE] + colori + [stile.VERDE] * 3 + [stile.ARANCIO] * 3
        gruppi = ["Gruppo A"] * self.nA
        for k, sq in enumerate(squadre_A(self.nA)):
            for p in sq:
                gruppi[p] = ("Gruppo A-1", "Gruppo A-2")[k]
        gruppi += ["Gruppo B"] * (self.nP - self.nA)
        t.horizontalHeader().etichette = ["", ""] + gruppi + ["Infermieri"] * 3 + ["Pazienti"] * 3
        for k in range(3):
            t.setItemDelegateForColumn(self.c_paz(k), self._campo_numero)
        for r, i in enumerate(self.giorni):
            g = self.cal.giorni[i]
            rosso = not g.lavorativo or g.festa
            for c, testo in enumerate((f"{g.data:%d/%m}", g.nome)):
                it = self._fisso(testo)
                it.setForeground(QColor(stile.ROSSO_T if rosso else ("#333" if c == 0 else "#777")))
                if rosso:
                    it.setFont(self._font(True))
                if not g.lavorativo:
                    it.setBackground(QColor(stile.ROSSO_GIORNO))
                t.setItem(r, c, it)
            for p in range(self.nP):
                it = QTableWidgetItem()
                it.setFlags(Qt.ItemIsEnabled)
                t.setItem(r, 2 + p, it)
            for k in range(3):
                it = self._fisso("")
                it.setFont(self._font(True))
                t.setItem(r, self.c_conta(k), it)
            paz = self.pazienti.get(g.data.isoformat(), {})
            for k, tp in enumerate(pazienti.TURNI_PAZIENTI):
                usabile = g.lavorativo and (k < 2 or g.notte)
                it = QTableWidgetItem(str(paz.get(tp, "")))
                it.setTextAlignment(Qt.AlignCenter)
                if usabile:
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
                    it.setBackground(QColor(stile.PESCA))
                else:
                    it.setFlags(Qt.ItemIsEnabled)
                    it.setBackground(QColor(stile.ROSSO_GIORNO if not g.lavorativo else "#f0f0f0"))
                t.setItem(r, self.c_paz(k), it)
        r = len(self.giorni)
        it = self._fisso("Ore del mese")
        it.setFont(self._font(True))
        it.setForeground(QColor(stile.VERDE))
        it.setBackground(QColor(stile.VERDE_CH))
        t.setItem(r, 0, it)
        t.setSpan(r, 0, 1, 2)
        for c in range(2, t.columnCount()):
            it = self._fisso("")
            it.setBackground(QColor(stile.VERDE_CH))
            it.setFont(self._font(True))
            it.setForeground(QColor(stile.VERDE))
            t.setItem(r, c, it)
        self._riempio = False
        self.pila.setCurrentWidget(self.t)
        self.aggiorna()
        t.scrollToTop()
        self.adatta()

    def _fisso(self, testo):
        it = QTableWidgetItem(testo)
        it.setFlags(Qt.ItemIsEnabled)
        it.setTextAlignment(Qt.AlignCenter)
        return it

    def _font(self, grassetto=False):
        f = QFont("Segoe UI", self.carattere)
        f.setBold(grassetto)
        return f

    def aggiorna(self):
        """Ridisegna turni, conteggi, ore, schede e problemi dopo ogni modifica."""
        if self.dati is None:
            return
        self._riempio = True
        fissi = self.fissi()
        t = self.t
        coperti = lavorativi = 0
        for r, i in enumerate(self.giorni):
            g = self.cal.giorni[i]
            for p in range(self.nP):
                it = t.item(r, 2 + p)
                it.setData(R_CODICE, self.griglia.get((p, i), ""))
                it.setData(R_MANSIONE, self.mansioni.get((p, i)))
                it.setData(R_STATO, "rossa" if (p, i) in self.rosse else ("chiuso" if not g.lavorativo else ""))
                it.setData(R_STILE, "mod" if (p, i) in self.modifiche else ("fisso" if (p, i) in fissi else ""))
            cod = [self.griglia.get((p, i), "") for p in range(self.nP)]
            n = (sum(s == "M" or lunga(s) for s in cod), sum(s == "P" or lunga(s) for s in cod),
                 sum(notte(s) for s in cod))
            tutto_ok = True
            for k in range(3):
                it = t.item(r, self.c_conta(k))
                if not g.lavorativo:
                    it.setText("")
                    it.setBackground(QColor(stile.ROSSO_GIORNO))
                    continue
                voluto = voluti(self.cfg, g)[k]
                ok = n[k] == voluto
                tutto_ok &= ok
                it.setText(str(n[k]) if ok else f"{n[k]}/{voluto}")
                it.setBackground(QColor("white" if ok else stile.ROSA))
                it.setForeground(QColor(stile.OK_T if ok else stile.ROSA_T))
            if g.lavorativo:
                lavorativi += 1
                coperti += tutto_ok
        ore = self.cfg["ore"]
        r = len(self.giorni)
        tot = []
        for p in range(self.nP):
            h = sum(ore.get(self.griglia.get((p, i), ""), 0) for i in self.giorni)
            tot.append(h)
            t.item(r, 2 + p).setText(stile.numero(h))
        self._riempio = False
        t.viewport().update()
        # problemi del mese (il testo inizia con la data gg/mm/aaaa)
        a, m = self.mese()
        del_mese = [x for x in self.problemi if x[3:10] == f"{m:02d}/{a}"]
        altri = len(self.problemi) - len(del_mese)
        if del_mese:
            html = "".join(f"<p style='margin:0 0 6px 0'>{x}</p>" for x in del_mese)
        else:
            html = (f"<p style='background:#e8f5e9; color:{stile.OK_T}; font-weight:700; padding:8px'>"
                    "✔ Nessun problema in questo mese</p>")
        if altri:
            html += f"<p style='color:#888'>Negli altri mesi: {altri} regole non rispettate.</p>"
        self.testo.setHtml(html)
        # schede
        self.s_coperti.setText(f"{coperti}/{lavorativi}")
        self.n_coperti.setText("coperture giuste")
        self.s_regole.setText(str(len(del_mese)))
        self.s_regole.setStyleSheet(f"color:{stile.ROSSO_T if del_mese else '#1d2b24'}")
        self.n_regole.setText("in questo mese" + (f" (+{altri} negli altri)" if altri else ""))
        self.s_ore.setText(f"{sum(tot[:self.nA]) / max(1, self.nA):.0f}")
        self.n_ore.setText("ore nel mese")
        nm = len(self.modifiche)
        self.s_mod.setText(str(nm))
        self.s_mod.setStyleSheet(f"color:{stile.ARANCIO if nm else '#1d2b24'}")
        self.n_mod.setText("Ctrl+S per salvare" if nm else "tutto salvato")
        self._stato_comandi()

    # ---------- grandezza ----------
    def adatta_dopo(self):
        self._timer.start()

    def _applica_carattere(self):
        t = self.t
        f = self._font()
        t.setFont(f)
        t.horizontalHeader().setFont(self._font(True))
        alto = int(self.carattere * 2.3)
        t.verticalHeader().setDefaultSectionSize(alto)
        t.verticalHeader().setMinimumSectionSize(10)
        t.horizontalHeader().setFixedHeight(int(self.carattere * 4.3))
        for r in range(t.rowCount()):
            for c in (0, 1):
                it = t.item(r, c)
                if it:
                    it.setFont(self._font(it.font().bold()))
            for c in range(2 + self.nP, t.columnCount()):
                it = t.item(r, c)
                if it:
                    it.setFont(self._font(c < 5 + self.nP or r == len(self.giorni)))
        h = t.horizontalHeader()
        h.setMinimumSectionSize(10)
        if self.zoom_manuale:
            h.setSectionResizeMode(QHeaderView.ResizeToContents)
        else:
            h.setSectionResizeMode(QHeaderView.Stretch)

    def adatta(self):
        """Testo il più grande possibile con tutto il mese visibile (se non c'è lo zoom a mano)."""
        if self.dati is None or self.zoom_manuale:
            return
        t = self.t
        righe = len(self.giorni) + 1
        alta = t.viewport().height() + t.horizontalHeader().height()
        larga = t.viewport().width()
        if alta < 100 or larga < 100:
            return
        # altezza: righe * 2.3 * carattere + intestazione 4.3 * carattere
        n = int(alta / (righe * 2.3 + 4.3))
        # larghezza: ogni colonna almeno circa 3.6 caratteri (per i nomi un po' di piu)
        fm_larghi = 2 * 5.5 + sum(max(3.6, len(x) * 0.75 + 1.2) for x in self.persone) + 6 * 3.8
        n = max(CARATTERE_MIN, min(CARATTERE_MAX, n, int(larga / fm_larghi)))
        self.carattere = n
        self._applica_carattere()

    def zoom(self, passo):
        if self.dati is None:
            return
        if passo == 0:
            self.zoom_manuale = False
            self.adatta()
            return
        self.zoom_manuale = True
        self.carattere = max(6, min(26, self.carattere + passo))
        self._applica_carattere()

    # ---------- mouse e tastiera ----------
    def _persona(self, c):
        return c - 2 if 2 <= c < 2 + self.nP else None

    def sopra(self, r, c):
        if r is None or self.dati is None or r >= len(self.giorni) or self._persona(c) is None:
            self.sotto_mouse = None
            return
        p, i = self._persona(c), self.giorni[r]
        self.sotto_mouse = (p, i)
        self.dettaglio(p, i)

    def dettaglio(self, p, i):
        testo = "Porta il mouse su una cella rossa per sapere perché."
        if (p, i) in self.rosse:
            g = self.cal.giorni[i]
            # le regole della settimana sono scritte col primo giorno della settimana, quelle del mese col primo
            # giorno del mese (dentro il periodo)
            primo = self.cal.giorni[0].data
            date = {g.data, max(g.settimana, primo), max(g.data.replace(day=1), primo)}
            chi = [x for x in self.problemi if x.startswith(tuple(f"{d:%d/%m/%Y} {self.persone[p]}:" for d in date))]
            giorno = [x for x in self.problemi if x.startswith(f"{g.data:%d/%m/%Y}:")]
            testo = "\n".join(chi or giorno) or "Regola non rispettata (vedi l'elenco sopra)."
            self.dett.setStyleSheet(f"color:{stile.ROSSO_T}; font-weight:600;")
        else:
            self.dett.setStyleSheet("")
            if p is not None:
                g = self.cal.giorni[i]
                cod = self.griglia.get((p, i), "")
                testo = f"{self.persone[p]}, {g.nome} {g.data:%d/%m}: {cod or 'non lavora'}."
        self.dett.setText(testo)

    def tasto(self, e):
        """Tasto con il mouse sopra una cella: cambia il turno. True = tasto usato."""
        if not self._attivo() or self.sotto_mouse is None or e.modifiers() & Qt.ControlModifier:
            return False
        if self.t.state() == QAbstractItemView.EditingState:
            return False
        codice = TASTI.get(e.key())
        if codice is None:
            return False
        p, i = self.sotto_mouse
        if not self.cal.giorni[i].lavorativo and codice in TURNI:
            return True
        if codice != self.griglia.get((p, i), ""):
            self.imposta(p, i, codice)
            self.dettaglio(p, i)
        return True

    def clic(self, r, c):
        p = self._persona(c)
        if p is None or r >= len(self.giorni) or not self._attivo():
            return
        self.menu_turno(p, self.giorni[r])

    def menu_turno(self, p, i):
        g = self.cal.giorni[i]
        attuale = self.griglia.get((p, i), "")
        m = QMenu(self)
        m.addAction(f"{self.persone[p]} - {g.nome} {g.data:%d/%m/%Y}").setEnabled(False)
        m.addSeparator()
        for codice, nome in SCELTE:
            if not g.lavorativo and codice in TURNI + (PS,):
                continue
            segno = "●  " if codice == attuale else "     "
            a = m.addAction(f"{segno}{codice}   {nome}" if codice else f"{segno}{nome}")
            a.triggered.connect(lambda _=False, c=codice: self.imposta(p, i, c))
        if g.lavorativo and attuale:
            m.addSeparator()
            if attuale not in ASSENZE:
                m.addAction(f"Chi può sostituire {self.persone[p]}?...").triggered.connect(
                    lambda: self.sostituto(p, i))
            self._menu_scambia(m, p, i)
        richiesta = self.dati["richieste"].get((p, i))
        if richiesta and (p, i) not in self.modifiche:
            m.addSeparator()
            m.addAction(f"Togli la richiesta scritta a mano ('{richiesta}')").triggered.connect(
                lambda: self.togli_richiesta(p, i))
        if (p, i) in self.modifiche:
            m.addSeparator()
            prima = self.originale.get((p, i), "")
            m.addAction(f"Annulla questa modifica ({prima or 'vuota'})").triggered.connect(
                lambda: self.imposta(p, i, prima))
        m.exec(QCursor.pos())

    # ---------- modifiche ----------
    def imposta(self, p, i, codice):
        self.imposta_tanti({(p, i): codice})

    def imposta_tanti(self, cambi):
        """Più celle insieme (sostituzione, scambio): Ctrl+Z le rimette tutte insieme."""
        self.storico.append([(p, i, self.griglia.get((p, i), ""), self.modifiche.get((p, i), _NIENTE))
                             for (p, i) in cambi])
        for (p, i), codice in cambi.items():
            if codice:
                self.griglia[p, i] = codice
            else:
                self.griglia.pop((p, i), None)
            if codice == self.originale.get((p, i), ""):
                self.modifiche.pop((p, i), None)
            else:
                self.modifiche[p, i] = codice
        self.controlla()
        self.aggiorna()

    def togli_richiesta(self, p, i):
        self.storico.append([(p, i, self.griglia.get((p, i), ""), self.modifiche.get((p, i), _NIENTE))])
        self.modifiche[p, i] = None
        self.controlla()
        self.aggiorna()

    def indietro(self):
        if not self._attivo() or not self.storico or not self.isVisible():
            return
        for p, i, turno, modifica in reversed(self.storico.pop()):
            if turno:
                self.griglia[p, i] = turno
            else:
                self.griglia.pop((p, i), None)
            if modifica is _NIENTE:
                self.modifiche.pop((p, i), None)
            else:
                self.modifiche[p, i] = modifica
        self.controlla()
        self.aggiorna()

    # ---------- sostituzioni e scambi ----------
    def problemi_nuovi(self, cambi, base=None):
        """Regole che si romperebbero facendo i cambi {(p, i): codice} (come modifiche a mano), rispetto a
        base (i problemi di adesso se None). -> [testi]"""
        griglia = dict(self.griglia)
        modifiche = dict(self.modifiche)
        for k, c in cambi.items():
            if c:
                griglia[k] = c
            else:
                griglia.pop(k, None)
            modifiche[k] = c
        fissi = turni.fissi_con_modifiche(self.dati["richieste"], modifiche)[0]
        problemi = turni.controlla(self.cal, self.cfg, griglia, fissi, self.dati["contesto"])[0]
        prima = set(self.problemi if base is None else base)
        return [x for x in problemi if x not in prima]

    def _ore_mese(self, q):
        ore = self.cfg["ore"]
        return sum(ore.get(self.griglia.get((q, j), ""), 0) for j in self.giorni)

    def _menu_scambia(self, menu, p, i):
        """Sottomenu "Scambia con...": chi quel giorno fa un altro turno; accanto se lo scambio rompe regole."""
        attuale = self.griglia.get((p, i), "")
        altri = [q for q in range(self.nP) if q != p and self.griglia.get((q, i), "") != attuale
                 and self.griglia.get((q, i), "") not in ASSENZE]
        if not altri:
            return
        sotto = menu.addMenu(f"Scambia il turno di {self.persone[p]} con...")
        prova = []
        for q in altri:
            suo = self.griglia.get((q, i), "")
            nuovi = self.problemi_nuovi({(p, i): suo, (q, i): attuale})
            prova.append((len(nuovi), self.persone[q], q, suo, nuovi))
        for n, nome, q, suo, nuovi in sorted(prova):
            esito = "✔ nessuna regola rotta" if not n else f"⚠ {n} regole non rispettate"
            a = sotto.addAction(f"{nome}  ({suo or 'riposo'} ↔ {attuale})   {esito}")
            if nuovi:
                a.setToolTip("\n".join(nuovi[:6]))
            a.triggered.connect(lambda _=False, q=q, suo=suo: self.imposta_tanti({(p, i): suo, (q, i): attuale}))
        sotto.setToolTipsVisible(True)

    def sostituto(self, p, i):
        """Assenza improvvisa: chi è a riposo quel giorno e può fare il turno senza rompere regole."""
        g = self.cal.giorni[i]
        turno = self.griglia.get((p, i), "")
        d = QDialog(self)
        d.setWindowTitle("Chi può sostituire?")
        d.setMinimumWidth(620)
        v = QVBoxLayout(d)
        v.setContentsMargins(20, 18, 20, 16)
        v.addWidget(QLabel(f"{self.persone[p]} non può fare '{turno}' {g.nome.lower()} {g.data:%d/%m/%Y}",
                           objectName="sezione"))
        riga = QHBoxLayout()
        riga.addWidget(QLabel(f"Al posto del turno, a {self.persone[p]} metto:"))
        assenza = QComboBox()
        for c, nome in (("F", "F  ferie"), ("104", "104  permesso"), ("VMI", "VMI  visita medica"),
                        ("", "vuota (non lavora)")):
            assenza.addItem(nome, c)
        riga.addWidget(assenza)
        riga.addStretch()
        v.addLayout(riga)
        v.addWidget(QLabel(f"Chi è a riposo quel giorno e potrebbe fare '{turno}' (prima chi non rompe regole, "
                           "poi chi ha meno ore nel mese):", objectName="nota", wordWrap=True))
        elenco = QListWidget()
        elenco.setMinimumHeight(260)
        v.addWidget(elenco)
        spiega = QLabel("", objectName="nota", wordWrap=True)
        v.addWidget(spiega)
        v.addWidget(QLabel("Se nessuno va bene: metti solo l'assenza e usa \"Calcola un solo mese\" con "
                           "\"cambia il meno possibile\".", objectName="nota", wordWrap=True))
        bt = QHBoxLayout()
        b_solo = QPushButton("Metti solo l'assenza")
        b_ok = QPushButton("Sostituisci", objectName="primario", default=True)
        bt.addWidget(b_solo)
        bt.addStretch()
        bt.addWidget(QPushButton("Annulla", clicked=d.reject))
        bt.addWidget(b_ok)
        v.addLayout(bt)

        def riempi():
            elenco.clear()
            ass = assenza.currentData()
            base = self.problemi_nuovi({(p, i): ass}, base=[])         # tutti i problemi con l'assenza
            righe = []
            for q in range(self.nP):
                if q == p or self.griglia.get((q, i), ""):
                    continue
                nuovi = self.problemi_nuovi({(p, i): ass, (q, i): turno}, base=base)
                righe.append((len(nuovi), self._ore_mese(q), self.persone[q], q, nuovi))
            for n, ore, nome, q, nuovi in sorted(righe):
                gruppo = "A" if q < self.nA else "B"
                esito = "✔ nessuna regola rotta" if not n else f"⚠ {n} regole non rispettate"
                it = QListWidgetItem(f"{nome}   (gruppo {gruppo}, {stile.numero(ore)} ore nel mese)   {esito}")
                it.setData(Qt.UserRole, q)
                it.setToolTip("\n".join(nuovi[:8]) if nuovi else "Può fare il turno senza problemi.")
                elenco.addItem(it)
            if not righe:
                elenco.addItem("Nessuno è a riposo quel giorno.")
            elenco.setCurrentRow(0)

        def mostra():
            it = elenco.currentItem()
            spiega.setText(it.toolTip() if it is not None and it.data(Qt.UserRole) is not None else "")

        def applica(con_sostituto):
            cambi = {(p, i): assenza.currentData()}
            if con_sostituto:
                it = elenco.currentItem()
                if it is None or it.data(Qt.UserRole) is None:
                    return
                cambi[it.data(Qt.UserRole), i] = turno
            d.accept()
            self.imposta_tanti(cambi)
            self.finestra.stato(f"{g.data:%d/%m}: {self.persone[p]} {assenza.currentData() or 'non lavora'}"
                                + (f", '{turno}' a {self.persone[list(cambi)[1][0]]}" if con_sostituto else "")
                                + " (da salvare). Ctrl+Z annulla tutto insieme.")

        assenza.currentIndexChanged.connect(lambda _: riempi())
        elenco.currentItemChanged.connect(lambda *_: mostra())
        elenco.itemDoubleClicked.connect(lambda _: applica(True))
        b_ok.clicked.connect(lambda: applica(True))
        b_solo.clicked.connect(lambda: applica(False))
        self.setCursor(Qt.WaitCursor)
        try:
            riempi()
        finally:
            self.unsetCursor()
        d.exec()

    def annulla(self):
        if self._attivo() and self.modifiche and stile.domanda(
                self, f"Annullare le {len(self.modifiche)} modifiche non salvate?", predefinito=False):
            self.griglia = dict(self.originale)
            self.modifiche, self.storico = {}, []
            self.controlla()
            self.aggiorna()

    def salva(self):
        if not self.modifiche:
            return True
        if self.bloccato:
            return False
        vuote = sum(1 for c in self.modifiche.values() if c == "")
        self.setCursor(Qt.WaitCursor)
        try:
            self.dati["richieste"] = turni.salva_modifiche(self.dati, self.griglia, self.modifiche)
        except ErroreUtente as e:
            stile.errore(self, str(e))
            return False
        except PermissionError as e:
            stile.errore(self, f"Un file è aperto in Excel ({os.path.basename(str(e.filename))}): chiudilo e riprova.")
            return False
        except Exception:
            turni._errore_imprevisto()
            stile.errore(self, "Salvataggio non riuscito per un errore imprevisto: i dettagli sono in errori.log.\n"
                               "Le modifiche sono ancora qui, non sono perse.")
            return False
        finally:
            self.unsetCursor()
        n = len(self.modifiche)
        self.firma = self._firma()
        self.originale = dict(self.griglia)
        self.modifiche, self.storico = {}, []
        self.controlla()
        self.aggiorna()
        nota = f"\n{vuote} celle svuotate sono state scritte come R? (riposo se possibile)." if vuote else ""
        stile.info(self, f"Salvate {n} modifiche in Turni.xlsx.\nSono anche in Richieste.xlsx: il prossimo calcolo "
                         f"le rispetta.\nI mesi modificati sono salvati anche nella cartella Mesi.{nota}")
        return True

    # ---------- pazienti ----------
    def cambiata(self, it):
        if self._riempio or self.dati is None:
            return
        c, r = it.column(), it.row()
        if not self.c_paz(0) <= c <= self.c_paz(2) or r >= len(self.giorni):
            return
        tp = pazienti.TURNI_PAZIENTI[c - self.c_paz(0)]
        i = self.giorni[r]
        g = self.cal.giorni[i]
        chiave = g.data.isoformat()
        vecchio = self.pazienti.get(chiave, {}).get(tp)

        def rimetti():
            self._riempio = True
            it.setText("" if vecchio is None else str(vecchio))
            self._riempio = False

        if not self._attivo():
            rimetti()
            return
        testo = it.text().strip()
        massimo = self.cfg["max_pazienti_notte"] if tp == "S" else self.cfg["max_pazienti_turno"]
        if testo and (not testo.isdigit() or int(testo) > massimo):
            rimetti()
            stile.avviso(self, f"Pazienti {'della notte' if tp == 'S' else 'del turno'}: scrivi un numero da 0 a {massimo}.")
            return
        nuovo = int(testo) if testo else None
        if nuovo == vecchio:
            return
        giorno = dict(self.pazienti.get(chiave, {}))
        if nuovo is None:
            giorno.pop(tp, None)
        else:
            giorno[tp] = nuovo
        if giorno:
            self.pazienti[chiave] = giorno
        else:
            self.pazienti.pop(chiave, None)
        try:
            pazienti.salva(turni.percorso(pazienti.FILE), self.pazienti)
        except OSError as e:
            stile.errore(self, f"Non riesco a salvare {pazienti.FILE}: {e}")
            return
        pazienti.applica(self.cfg, self.cal, self.pazienti)
        self.controlla()
        self.aggiorna()
        v = voluti(self.cfg, g)[pazienti.TURNI_PAZIENTI.index(tp)]
        nome = {"M": "mattina", "P": "pomeriggio", "S": "notte"}[tp]
        self.finestra.stato(f"{g.data:%d/%m} {nome}: {nuovo if nuovo is not None else 'nessun numero'} pazienti, "
                            f"servono {v} infermieri. Per adattare i turni ricalcola il mese.")

    def usa_pazienti(self, dati):
        """La pagina Gestione pazienti ha cambiato i numeri."""
        if self.dati is None:
            return
        self.pazienti = {d: dict(v) for d, v in dati.items()}
        pazienti.applica(self.cfg, self.cal, self.pazienti)
        self.controlla()

    def sposta(self, passo):
        if self.dati is None:
            return
        k = self.scelta.currentIndex() + passo
        if 0 <= k < len(self.nomi_mesi):
            self.scelta.setCurrentIndex(k)
            self.mostra_mese()

    # ---------- persone ----------
    def clic_nome(self, c):
        p = self._persona(c)
        if p is not None and self._attivo():
            self.modifica_nome(p)

    def menu_nome(self, pos):
        p = self._persona(self.t.horizontalHeader().logicalIndexAt(pos))
        if p is None or not self._attivo():
            return
        m = QMenu(self)
        m.addAction(self.persone[p]).setEnabled(False)
        m.addSeparator()
        m.addAction(f"Cambia il nome di {self.persone[p]}").triggered.connect(lambda: self.modifica_nome(p))
        m.addAction(f"Togli {self.persone[p]}...").triggered.connect(lambda: self.togli_persona(p))
        m.addAction("Aggiungi persona...").triggered.connect(self.aggiungi_persona)
        m.exec(QCursor.pos())

    def _prima_salva(self):
        if not self.modifiche:
            return True
        if not stile.domanda(self, f"Ci sono {len(self.modifiche)} modifiche non salvate: le salvo prima di "
                                   "cambiare le persone?", si="Salva", no="Annulla"):
            return False
        return self.salva()

    @staticmethod
    def _sottogruppi(persone, nA):
        a1, a2 = squadre_A(nA)
        righe = [f"Sottogruppo {n}: " + ", ".join(persone[p] for p in sq) for n, sq in (("A-1", a1), ("A-2", a2)) if sq]
        if len(persone) > nA:
            righe.append("Gruppo B: " + ", ".join(persone[nA:]))
        return "\n".join(righe)

    def _applica(self, persone, nA, titolo, domanda, rinomine=None):
        if domanda is not None and not stile.domanda(
                self, domanda + "\n\nDopo il cambio:\n" + self._sottogruppi(persone, nA)
                + "\n\nSi salva subito in config.json, Turni.xlsx e Richieste.xlsx (senza ricalcolare). Continuo?"):
            return False
        self.setCursor(Qt.WaitCursor)
        try:
            dati = turni.cambia_persone(self.dati, self.griglia, persone, nA, titolo, rinomine)
        except ErroreUtente as e:
            stile.errore(self, str(e))
            return False
        finally:
            self.unsetCursor()
        self.firma = self._firma()
        self._usa(dati, self.scelta.currentText())
        self.finestra.aggiorna_info()
        return True

    def _nome_valido(self, testo, tranne=None):
        n = " ".join(testo.split())
        if not n:
            stile.errore(self, "Scrivi il nome.")
            return None
        if n.upper() in {p.upper() for p in self.persone if p != tranne}:
            stile.errore(self, f"{n} c'è già.")
            return None
        if n.upper() in COLONNE_SERVIZIO | {"DATA", "GIORNO"}:
            stile.errore(self, f"\"{n}\" non si può usare come nome.")
            return None
        return n

    def modifica_nome(self, p):
        if not self._attivo():
            return
        vecchio = self.persone[p]
        testo, ok = QInputDialog.getText(self, "Cambia il nome", f"Nuovo nome per {vecchio}:", text=vecchio)
        if not ok or " ".join(testo.split()) == vecchio:
            return
        n = self._nome_valido(testo, tranne=vecchio)
        if not n or not self._prima_salva():
            return
        persone = self.persone[:p] + [n] + self.persone[p + 1:]
        if self._applica(persone, self.nA, f"Nome cambiato a mano il {datetime.now():%d/%m/%Y %H:%M}: "
                                           f"{vecchio} -> {n}.", None, {vecchio: n}):
            self.finestra.stato(f"{vecchio} ora si chiama {n} (già salvato).")

    def aggiungi_persona(self):
        if not self._attivo() or not self._prima_salva():
            return
        d = QDialog(self)
        d.setWindowTitle("Aggiungi persona")
        v = QVBoxLayout(d)
        v.setContentsMargins(20, 18, 20, 16)
        v.addWidget(QLabel("Nome", objectName="sezione"))
        nome = QLineEdit()
        v.addWidget(nome)
        v.addSpacing(8)
        v.addWidget(QLabel("Gruppo", objectName="sezione"))
        ra = QRadioButton(f"A  (in fondo al gruppo A, diventa la persona {self.nA + 1})")
        rb = QRadioButton("B  (in fondo all'elenco)", checked=True)
        grp = QButtonGroup(d)
        for b in (ra, rb):
            grp.addButton(b)
            v.addWidget(b)
        v.addWidget(QLabel("La colonna parte vuota: riempila a mano o ricalcola i turni.\nIl gruppo A si divide a "
                           "metà (A-1 e A-2): aggiungendo al gruppo A qualcuno\npuò passare all'altro sottogruppo.",
                           objectName="nota"))
        bt = QHBoxLayout()
        bt.addStretch()
        bt.addWidget(QPushButton("Annulla", clicked=d.reject))
        bt.addWidget(QPushButton("Aggiungi", objectName="primario", clicked=d.accept, default=True))
        v.addLayout(bt)
        nome.setFocus()
        if d.exec() != QDialog.Accepted:
            return
        n = self._nome_valido(nome.text())
        if not n:
            return
        gruppo = "A" if ra.isChecked() else "B"
        if gruppo == "A":
            persone, nA = self.persone[:self.nA] + [n] + self.persone[self.nA:], self.nA + 1
        else:
            persone, nA = self.persone + [n], self.nA
        self._applica(persone, nA, f"Aggiunta a mano il {datetime.now():%d/%m/%Y %H:%M}: {n} (gruppo {gruppo}), "
                                   "senza ricalcolare.", f"Aggiungo {n} al gruppo {gruppo}?")

    def togli_persona(self, p=None):
        if not self._attivo() or not self._prima_salva():
            return
        if p is None:
            nome, ok = QInputDialog.getItem(self, "Togli persona", "Chi togliere:", self.persone, 0, False)
            if not ok:
                return
            p = self.persone.index(nome)
        nome = self.persone[p]
        if p < self.nA and self.nA == 1:
            stile.errore(self, "Nel gruppo A deve restare almeno una persona.")
            return
        if len(self.persone) == 1:
            stile.errore(self, "Deve restare almeno una persona.")
            return
        persone = self.persone[:p] + self.persone[p + 1:]
        nA = self.nA - (p < self.nA)
        self._applica(persone, nA, f"Tolta a mano il {datetime.now():%d/%m/%Y %H:%M}: {nome}, senza ricalcolare "
                                   "(i suoi turni non ci sono più: controlla le coperture).",
                      f"Tolgo {nome}?\nI suoi turni spariscono da Turni.xlsx (mancheranno nelle coperture: le vedi "
                      "in rosa) e le sue richieste vanno in Richieste_backup_....xlsx.")
