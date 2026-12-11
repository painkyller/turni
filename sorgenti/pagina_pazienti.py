"""Turni - pagina "Gestione pazienti": pazienti di ogni turno, infermieri che servono e infermieri nei turni.

Si scrivono i pazienti di mattina, pomeriggio e notte; accanto: infermieri che servono (pazienti / 4 per
eccesso) e quelli messi nei turni (rosa se non sono quelli che servono). A destra il riepilogo del mese.
I numeri si salvano subito in Pazienti.json. Funziona anche prima del primo calcolo dei turni.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QSplitter, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

import pazienti
import stile
import turni
from calendario import MESI
from editor import CampoNumero
from regole import ErroreUtente, lunga, notte, voluti

NOMI_TURNO = {"M": "mattina", "P": "pomeriggio", "S": "notte"}


class GestionePazienti(QWidget):
    def __init__(self, finestra, editor):
        super().__init__()
        self.finestra, self.editor = finestra, editor
        self.cfg = self.cal = None
        self.dati = {}
        self.giorni = []
        self.nomi_mesi = []
        self._riempio = False

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        testa = QHBoxLayout()
        testa.addWidget(QLabel("Gestione pazienti", objectName="titolo"))
        testa.addSpacing(18)
        testa.addWidget(QPushButton("‹", clicked=lambda: self.sposta(-1)))
        self.scelta = QComboBox()
        self.scelta.setMinimumWidth(170)
        self.scelta.activated.connect(lambda _: self.mostra_mese())
        testa.addWidget(self.scelta)
        testa.addWidget(QPushButton("›", clicked=lambda: self.sposta(1)))
        testa.addStretch()
        self.b_svuota = QPushButton("Svuota il mese", clicked=self.svuota_mese,
                                    toolTip="Cancella i pazienti scritti in questo mese")
        testa.addWidget(self.b_svuota)
        v.addLayout(testa)

        schede = QHBoxLayout()
        schede.setSpacing(12)
        f1, self.s_paz, self.n_paz = stile.scheda("Pazienti nel mese", stile.ARANCIO)
        f2, self.s_giorni, self.n_giorni = stile.scheda("Giorni con i pazienti", stile.VERDE)
        f3, self.s_manca, self.n_manca = stile.scheda("Turni senza abbastanza infermieri", stile.ARANCIO)
        f4, self.s_avanza, self.n_avanza = stile.scheda("Turni con infermieri in più", stile.VERDE)
        for f in (f1, f2, f3, f4):
            f.setMinimumWidth(190)
            schede.addWidget(f)
        schede.addStretch()
        v.addLayout(schede)

        carta = QFrame(objectName="carta")
        ch = QHBoxLayout(carta)
        ch.setContentsMargins(10, 10, 10, 10)
        div = QSplitter(Qt.Horizontal)
        ch.addWidget(div)
        self.t = QTableWidget()
        self.t.setHorizontalHeader(stile.Intestazione(self.t))
        self.t.verticalHeader().hide()
        self.t.setSelectionMode(QAbstractItemView.NoSelection)
        self.t.setEditTriggers(QAbstractItemView.CurrentChanged | QAbstractItemView.DoubleClicked
                               | QAbstractItemView.AnyKeyPressed)
        self.t.itemChanged.connect(self.cambiata)
        for k in range(3):
            self.t.setItemDelegateForColumn(2 + k, CampoNumero(self.t))
        div.addWidget(self.t)
        lato = QWidget()
        lato.setMinimumWidth(300)
        lv = QVBoxLayout(lato)
        lv.setContentsMargins(12, 2, 4, 2)
        lv.addWidget(QLabel("Riepilogo del mese", objectName="sezione"))
        self.testo = QTextEdit(readOnly=True)
        lv.addWidget(self.testo, 1)
        lv.addWidget(QLabel("Scrivi i pazienti nelle colonne arancioni e premi Invio: si salvano subito. "
                            "Casella vuota = valgono i numeri delle impostazioni (in grigio). Infermieri che "
                            "servono = pazienti diviso 4, arrotondato per eccesso (17 = 5, 13 = 4). Per adattare i "
                            "turni usa \"Calcola un solo mese\".", objectName="nota", wordWrap=True))
        div.addWidget(lato)
        div.setStretchFactor(0, 1)
        div.setSizes([1100, 340])
        v.addWidget(carta, 1)

    # ---------- dati ----------
    def ricarica(self):
        try:
            self.cfg, self.cal = turni.prepara()
        except ErroreUtente as e:
            self.cfg = self.cal = None
            self.t.clear()
            self.t.setRowCount(0)
            self.testo.setPlainText(f"Non posso mostrare i pazienti: {e}")
            return
        self.dati = pazienti.leggi(turni.percorso(pazienti.FILE))
        self.nomi_mesi = [f"{MESI[m - 1]} {a}" for a, m in self.cal.mesi]
        voluto = self.editor.scelta.currentText() if self.editor.dati is not None else self.scelta.currentText()
        self.scelta.blockSignals(True)
        self.scelta.clear()
        self.scelta.addItems(self.nomi_mesi)
        self.scelta.setCurrentText(voluto if voluto in self.nomi_mesi else self.nomi_mesi[0])
        self.scelta.blockSignals(False)
        self.mostra_mese()

    def _griglia(self):
        return self.editor.griglia if self.editor.dati is not None else None

    def mese(self):
        return self.cal.mesi[self.nomi_mesi.index(self.scelta.currentText())]

    def sposta(self, passo):
        if self.cal is None:
            return
        k = self.scelta.currentIndex() + passo
        if 0 <= k < len(self.nomi_mesi):
            self.scelta.setCurrentIndex(k)
            self.mostra_mese()

    # ---------- tabella ----------
    def mostra_mese(self):
        if self.cal is None:
            return
        self._riempio = True
        t = self.t
        self.giorni = self.cal.del_mese(self.mese())
        if hasattr(self.finestra, "mese_mostrato"):
            self.finestra.mese_mostrato(self.mese())
        colonne = ["Data", "Giorno", "Pazienti\nmattina", "Pazienti\npomeriggio", "Pazienti\nnotte",
                   "Servono\nmattina", "Servono\npomeriggio", "Servono\nnotte",
                   "Nei turni\nmattina", "Nei turni\npomeriggio", "Nei turni\nnotte"]
        t.clear()
        t.clearSpans()               # la riga del totale del mese prima non deve unire un giorno
        t.setColumnCount(len(colonne))
        t.setRowCount(len(self.giorni) + 1)
        t.setHorizontalHeaderLabels(colonne)
        t.horizontalHeader().colori = ([stile.VERDE] * 2 + [stile.ARANCIO] * 3 + [stile.VERDE_2] * 3
                                       + [stile.VERDE] * 3)
        t.horizontalHeader().setFixedHeight(46)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.verticalHeader().setDefaultSectionSize(25)
        grassetto = QFont("Segoe UI", 10)
        grassetto.setBold(True)
        for r, i in enumerate(self.giorni):
            g = self.cal.giorni[i]
            rosso = not g.lavorativo or g.festa
            sfondo = QColor(stile.ROSSO_GIORNO if not g.lavorativo else ("#fafbfa" if r % 2 else "white"))
            for c in range(t.columnCount()):
                it = QTableWidgetItem("")
                it.setFlags(Qt.ItemIsEnabled)
                it.setTextAlignment(Qt.AlignCenter)
                it.setBackground(sfondo)
                t.setItem(r, c, it)
            t.item(r, 0).setText(f"{g.data:%d/%m}")
            t.item(r, 1).setText(g.nome)
            for c in (0, 1):
                t.item(r, c).setForeground(QColor(stile.ROSSO_T if rosso else "#444"))
                if rosso:
                    t.item(r, c).setFont(grassetto)
            paz = self.dati.get(g.data.isoformat(), {})
            for k, tp in enumerate(pazienti.TURNI_PAZIENTI):
                it = t.item(r, 2 + k)
                it.setFont(grassetto)
                if g.lavorativo and (k < 2 or g.notte):
                    it.setText(str(paz.get(tp, "")))
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
                    it.setBackground(QColor(stile.PESCA))
                elif g.lavorativo:
                    it.setBackground(QColor("#f0f0f0"))
        r = len(self.giorni)
        for c in range(t.columnCount()):
            it = QTableWidgetItem("Totale" if c == 0 else "")
            it.setFlags(Qt.ItemIsEnabled)
            it.setTextAlignment(Qt.AlignCenter)
            it.setFont(grassetto)
            it.setForeground(QColor(stile.VERDE))
            it.setBackground(QColor(stile.VERDE_CH))
            t.setItem(r, c, it)
        t.setSpan(r, 0, 1, 2)
        self._riempio = False
        self.aggiorna()
        t.scrollToTop()

    def aggiorna(self):
        self._riempio = True
        t = self.t
        griglia = self._griglia()
        nP = len(self.cfg["persone"])
        tot_paz, tot_serv, tot_messi = [0, 0, 0], [0, 0, 0], [0, 0, 0]
        mancano, avanzano = [], []
        for r, i in enumerate(self.giorni):
            g = self.cal.giorni[i]
            if not g.lavorativo:
                continue
            v = voluti(self.cfg, g)
            paz = self.dati.get(g.data.isoformat(), {})
            if griglia is not None:
                cod = [griglia.get((p, i), "") for p in range(nP)]
                n = (sum(s == "M" or lunga(s) for s in cod), sum(s == "P" or lunga(s) for s in cod),
                     sum(notte(s) for s in cod))
            for k, tp in enumerate(pazienti.TURNI_PAZIENTI):
                serv, messi = t.item(r, 5 + k), t.item(r, 8 + k)
                if k == 2 and not g.notte:
                    for it in (serv, messi):
                        it.setText("")
                        it.setBackground(QColor("#f0f0f0"))
                    continue
                tot_paz[k] += paz.get(tp, 0)
                tot_serv[k] += v[k]
                serv.setText(str(v[k]))
                serv.setForeground(QColor("#1d2b24" if tp in paz else "#9aa8a0"))
                if griglia is None:
                    messi.setText("")
                    continue
                tot_messi[k] += n[k]
                ok = n[k] == v[k]
                messi.setText(str(n[k]))
                messi.setBackground(QColor("white" if ok else stile.ROSA))
                messi.setForeground(QColor(stile.OK_T if ok else stile.ROSA_T))
                f = messi.font()
                f.setBold(True)
                messi.setFont(f)
                if n[k] < v[k]:
                    mancano.append(f"{g.data:%d/%m} {NOMI_TURNO[tp]}: {n[k]} su {v[k]}")
                elif n[k] > v[k]:
                    avanzano.append(f"{g.data:%d/%m} {NOMI_TURNO[tp]}: {n[k]} su {v[k]}")
        r = len(self.giorni)
        for k in range(3):
            t.item(r, 2 + k).setText(str(tot_paz[k] or ""))
            t.item(r, 5 + k).setText(str(tot_serv[k]))
            t.item(r, 8 + k).setText(str(tot_messi[k]) if griglia is not None else "")
        self._riempio = False
        # schede e riepilogo
        giorni_lav = [i for i in self.giorni if self.cal.giorni[i].lavorativo]
        scritti = sum(1 for i in giorni_lav if self.dati.get(self.cal.giorni[i].data.isoformat()))
        self.s_paz.setText(str(sum(tot_paz)))
        self.n_paz.setText(f"M {tot_paz[0]}  ·  P {tot_paz[1]}  ·  notte {tot_paz[2]}")
        self.s_giorni.setText(f"{scritti}/{len(giorni_lav)}")
        self.n_giorni.setText("altri: impostazioni")
        self.s_manca.setText(str(len(mancano)) if griglia is not None else "-")
        self.s_manca.setStyleSheet(f"color:{stile.ROSSO_T if mancano else '#1d2b24'}")
        self.n_manca.setText("da sistemare ricalcolando" if mancano else "tutto a posto")
        self.s_avanza.setText(str(len(avanzano)) if griglia is not None else "-")
        self.n_avanza.setText("si potrebbe risparmiare" if avanzano else "nessuno")
        html = [f"<h3 style='color:{stile.VERDE}; margin:0'>{self.scelta.currentText()}</h3>",
                f"<p>Ogni infermiere segue al massimo <b>{self.cfg['pazienti_per_infermiere']}</b> pazienti; al massimo "
                f"<b>{self.cfg['max_pazienti_turno']}</b> pazienti di mattina o pomeriggio e "
                f"<b>{self.cfg['max_pazienti_notte']}</b> di notte.</p>"]
        for k, tp in enumerate(pazienti.TURNI_PAZIENTI):
            valori = [self.dati[d][tp] for d in (self.cal.giorni[i].data.isoformat() for i in giorni_lav)
                      if tp in self.dati.get(d, {})]
            if valori:
                html.append(f"<p style='margin:2px 0'>{NOMI_TURNO[tp].capitalize()}: <b>{sum(valori)}</b> pazienti, "
                            f"media {stile.numero(sum(valori) / len(valori), 1)} al giorno</p>")
        if griglia is None:
            html.append("<p style='color:#888'>I turni non sono ancora calcolati: dopo il calcolo qui si vede se "
                        "gli infermieri bastano.</p>")
        elif not mancano and not avanzano:
            html.append(f"<p style='background:#e8f5e9; color:{stile.OK_T}; font-weight:700; padding:8px'>"
                        "✔ In tutti i turni ci sono gli infermieri che servono</p>")
        else:
            if mancano:
                html.append(f"<p style='color:{stile.ROSSO_T}; font-weight:700; margin-bottom:2px'>Mancano "
                            f"infermieri ({len(mancano)} turni)</p>" + "<br>".join(mancano))
            if avanzano:
                html.append(f"<p style='color:{stile.ARANCIO_SC}; font-weight:700; margin-bottom:2px'>Infermieri "
                            f"in più ({len(avanzano)} turni)</p>" + "<br>".join(avanzano))
        self.testo.setHtml("".join(html))

    # ---------- scrittura ----------
    def _salva(self):
        try:
            pazienti.salva(turni.percorso(pazienti.FILE), self.dati)
        except OSError as e:
            stile.errore(self, f"Non riesco a salvare {pazienti.FILE}: {e}")
            return False
        pazienti.applica(self.cfg, self.cal, self.dati)
        self.editor.usa_pazienti(self.dati)
        self.aggiorna()
        return True

    def cambiata(self, it):
        if self._riempio or self.cal is None:
            return
        r, c = it.row(), it.column()
        if not 2 <= c <= 4 or r >= len(self.giorni):
            return
        tp = pazienti.TURNI_PAZIENTI[c - 2]
        g = self.cal.giorni[self.giorni[r]]
        chiave = g.data.isoformat()
        vecchio = self.dati.get(chiave, {}).get(tp)

        def rimetti():
            self._riempio = True
            it.setText("" if vecchio is None else str(vecchio))
            self._riempio = False

        if self.editor.bloccato or self.finestra.occupato:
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
        giorno = dict(self.dati.get(chiave, {}))
        if nuovo is None:
            giorno.pop(tp, None)
        else:
            giorno[tp] = nuovo
        if giorno:
            self.dati[chiave] = giorno
        else:
            self.dati.pop(chiave, None)
        if self._salva():
            v = voluti(self.cfg, g)[pazienti.TURNI_PAZIENTI.index(tp)]
            self.finestra.stato(f"{g.data:%d/%m} {NOMI_TURNO[tp]}: {nuovo if nuovo is not None else 'nessun numero'} "
                                f"pazienti, servono {v} infermieri.")

    def svuota_mese(self):
        if self.cal is None or self.editor.bloccato or self.finestra.occupato:
            return
        date = [self.cal.giorni[i].data.isoformat() for i in self.giorni]
        if not any(d in self.dati for d in date):
            self.finestra.stato("In questo mese non ci sono pazienti scritti.")
            return
        if not stile.domanda(self, f"Cancello tutti i pazienti scritti in {self.scelta.currentText()}?\n"
                                   "In quei giorni torneranno i numeri delle impostazioni.", predefinito=False):
            return
        for d in date:
            self.dati.pop(d, None)
        if self._salva():
            self.mostra_mese()
            self.finestra.stato(f"Pazienti di {self.scelta.currentText()} cancellati.")
