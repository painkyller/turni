"""Turni - finestra del programma in Qt (PySide6). Si apre con doppio clic su Turni.exe.

A sinistra la barra verde con i comandi e le pagine; a destra la pagina scelta (Modifica i turni o
Gestione pazienti) e sotto i messaggi del programma. In fondo lo stato, la barra di avanzamento e il
pulsante per passare da una pagina all'altra. Calcolo e motore sono gli stessi di Turni.
"""
import json
import os
import re
import sys
import threading
import traceback
from datetime import datetime

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap, QTextCharFormat, QTextCursor, QFont, QPainter
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar,
                               QPushButton, QSplitter, QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

import aggiornamento
import stile
import turni
from calendario import nome_foglio
from excel import mesi_calcolati
from regole import NOMI_GIORNI_BREVI, TURNI, ErroreUtente, carica_config, leggi_giorni_notte

GUIDA = {
    "Prepara le richieste": "Crea Richieste.xlsx per il periodo scelto (o lo aggiorna se cambi periodo o persone), "
                            "tenendo quello che hai già scritto; nelle celle libere mette in grigio i turni già calcolati.",
    "Apri le richieste": "Apre Richieste.xlsx: scrivi SOLO quello che decidi tu. F ferie, 104 permesso, VMI visita "
                         "medica, un turno fisso M, P, S (notte), MP (lunga), PS (lunga col serale, solo a mano), "
                         "oppure \"se possibile\" M?, P?, S?, MP?, R? (riposo). Se resta aperto in Excel, il programma lo salva e lo chiude da solo.",
    "Importa assenze": "Prende ferie, permessi, visite e turni in grassetto dal vecchio Excel con le macro e li mette "
                       "in Richieste.xlsx.",
    "CALCOLA I TURNI": "Calcola i turni di tutto il periodo rispettando regole e richieste, crea Turni.xlsx e lo "
                       "apre. I mesi che non sono cambiati si riprendono dal calcolo di prima.",
    "Calcola un solo mese": "Ricalcola solo il mese che scegli; gli altri mesi restano come sono. Serve aver già "
                            "calcolato tutto il periodo.",
    "Apri i turni (Excel)": "Apre Turni.xlsx: un foglio per mese, Riepilogo e Avvisi.",
    "Modifica i turni": "La tabella dei turni del mese, da modificare a mano.",
    "Gestione pazienti": "Pazienti di ogni turno, infermieri che servono (pazienti / 4) e infermieri nei turni.",
    "Salva il mese": "Crea Mesi\\Turni <mese> <anno>.xlsx con solo il mese scelto sopra, pronto da stampare.",
    "Cartella Mesi": "Apre la cartella con i mesi salvati a parte.",
    "Calendari per il telefono": "Crea un file calendario (.ics) per ogni persona, con i suoi turni, nella cartella "
                                 "Calendari. Mandalo alla persona (mail, WhatsApp): aprendolo sul telefono i turni "
                                 "entrano nel suo calendario (Google, iPhone, Outlook).",
    "Impostazioni": "Primo e ultimo mese, gruppo A, turni al giorno, notti, lunghe, ore, giorni chiusi, feste, "
                    "file dell'anno prima e tempo di calcolo.",
    "Aggiorna programma": "Guarda su internet se c'è una versione nuova del programma e chiede se installarla "
                               "(lo fa anche da solo all'avvio). Impostazioni, richieste e turni non si toccano.",
    "Istruzioni": "Apre LEGGIMI.txt con le istruzioni complete e tutte le regole dei turni.",
}


class Ponte(QObject):
    """Porta i messaggi dei lavori in sottofondo alla finestra (nel suo thread)."""
    messaggio = Signal(str, object)


class _Uscita:
    """Manda tutto quello che il programma scrive con print() nella finestra."""

    def __init__(self, ponte):
        self.ponte = ponte

    def write(self, testo):
        if testo:
            self.ponte.messaggio.emit("testo", testo)

    def flush(self):
        pass


def _pillola(testo, chiave):
    sf, fg = stile.PILLOLA.get(chiave, stile.PILLOLA[None])
    return f"<span style='background:{sf}; color:{fg}; font-weight:700'>&nbsp;{testo}&nbsp;</span>"


COME_SI_USA = f"""
<h3 style='color:{stile.VERDE}'>I passi di ogni mese</h3>
<ol>
<li><b>Prepara le richieste</b> e <b>Apri le richieste</b>: in Excel scrivi solo quello che decidi tu (ferie F,
permessi 104, visite VMI, turni fissi, oppure "se possibile" M? P? S? MP? R?). Se lasci il file aperto, il programma lo salva e lo chiude da solo quando lavora.</li>
<li><b>CALCOLA I TURNI</b>: il programma calcola tutto il periodo rispettando regole e richieste.</li>
<li>Controlla e ritocca a mano nella pagina <b>Modifica i turni</b>, poi <b>Salva</b>.</li>
<li><b>Salva il mese</b> per stamparlo, <b>Calendari per il telefono</b> per mandare a ognuno i suoi turni.</li>
</ol>
<h3 style='color:{stile.VERDE}'>Pagina Modifica i turni</h3>
<ul>
<li><b>Clic su un turno</b>: menu per cambiarlo, <b>Chi può sostituire?</b> (assenza improvvisa) e
<b>Scambia il turno con...</b>; accanto a ogni nome c'è se si rompono regole.</li>
<li>Con il mouse sopra un turno puoi anche premere un tasto (le scorciatoie sono a destra nella pagina).</li>
<li><b>Clic sul nome</b> in cima alla colonna per cambiarlo, <b>clic destro</b> per togliere la persona;
<b>+ Persona</b> per aggiungerne una.</li>
<li>Colonne <b>Paz M P S</b>: i pazienti del turno (servono pazienti / 4 infermieri, per eccesso).</li>
<li>Ogni modifica ricontrolla subito tutte le regole; a destra l'elenco dei problemi del mese, e con il mouse
sopra una cella rossa il motivo.</li>
</ul>
<h3 style='color:{stile.VERDE}'>Cosa vuol dire</h3>
<p>{_pillola("M", "BLU")} {_pillola("M", "VERDE")} {_pillola("M", "ARANCIONE")} mansione blu, verde, arancione
(gruppo A); {_pillola("M", None)} mansione libera o gruppo B.<br>
<span style='background:{stile.ERRORE}; color:white; font-weight:700'>&nbsp;S&nbsp;</span> regola non rispettata &nbsp; <b>M</b> grassetto = scritto a mano &nbsp;
<u><b>M</b></u> sottolineato con puntino arancione = modifica non ancora salvata.<br>
Conteggi M P S <span style='background:{stile.ROSA}; color:{stile.ROSA_T}; font-weight:700'>&nbsp;5/6&nbsp;</span>
= ci sono 5 infermieri ma ne servono 6.</p>
<h3 style='color:{stile.VERDE}'>Assenza improvvisa</h3>
<p>Clic sul turno &rarr; <b>Chi può sostituire?</b>. Se nessuno va bene, metti solo l'assenza e usa
<b>Calcola un solo mese</b> con la spunta <b>Cambia il meno possibile</b>: cambiano solo i turni che servono.</p>
<p style='color:#7a8a82'>Tieni il mouse fermo su un comando della barra verde per sapere a cosa serve.
Le istruzioni complete e tutte le regole sono nel tasto col libro (LEGGIMI.txt).</p>
"""


def _icona():
    """Icona della finestra: quadrato verde con la T arancione."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(stile.VERDE))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    f = QFont("Segoe UI", 34)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(stile.ARANCIO))
    p.drawText(pm.rect(), Qt.AlignCenter, "T")
    p.end()
    return QIcon(pm)


class Finestra(QMainWindow):
    def __init__(self):
        super().__init__()
        self.occupato = False
        self.cerco_aggiornamenti = False
        self._esco = False                      # True = chiusura per l'aggiornamento (niente domande)
        self.mesi_totali = self.mesi_fatti = 0
        self.ponte = Ponte()
        self.ponte.messaggio.connect(self.ricevi)
        sys.stdout = sys.stderr = _Uscita(self.ponte)
        sys.excepthook = self.errore_finestra
        self.setWindowTitle(f"{stile.TITOLO} - versione {aggiornamento.VERSIONE}")
        self.setWindowIcon(_icona())
        self.resize(1400, 860)
        self.setMinimumSize(1100, 680)
        self.comandi = []                       # fermi durante i lavori

        base = QWidget()
        self.setCentralWidget(base)
        riga = QHBoxLayout(base)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(0)

        # ---- barra laterale ----
        lato = QFrame(objectName="lato")
        lato.setFixedWidth(250)
        lv = QVBoxLayout(lato)
        lv.setContentsMargins(14, 20, 14, 14)
        lv.setSpacing(2)
        lv.addWidget(QLabel("Turni", objectName="logo"))
        self.l_ruolo = QLabel("", objectName="ruolo", wordWrap=True)
        lv.addWidget(self.l_ruolo)
        self.l_periodo = QLabel("", objectName="periodo")
        lv.addWidget(self.l_periodo)

        def gruppo(nome):
            lv.addWidget(QLabel(nome, objectName="gruppo"))

        def pulsante(testo, icona, azione, nome=None, ferma=True):
            b = QPushButton(f"{icona}   {testo}", clicked=azione)
            if nome:
                b.setObjectName(nome)
            b.setToolTip(GUIDA.get(testo, ""))
            b.setCursor(Qt.PointingHandCursor)
            lv.addWidget(b)
            if ferma:
                self.comandi.append(b)
            return b

        gruppo("PAGINE")
        self.p_turni = pulsante("Modifica i turni", "\U0001F5D3", lambda: self.pagina(0), ferma=False)
        self.p_paz = pulsante("Gestione pazienti", "\U0001F465", lambda: self.pagina(1), ferma=False)
        pagine = QButtonGroup(self)
        for b in (self.p_turni, self.p_paz):
            b.setCheckable(True)
            pagine.addButton(b)
        self.p_turni.setChecked(True)
        gruppo("RICHIESTE")
        pulsante("Prepara le richieste", "\U0001F4DD", lambda: self.esegui(turni.comando_richieste))
        pulsante("Apri le richieste", "\U0001F4C2", lambda: self.apri("file_richieste"))
        pulsante("Importa assenze", "\U0001F4E5", self.importa)
        gruppo("CALCOLO")
        pulsante("CALCOLA I TURNI", "⚡", self.calcola, "calcola")
        pulsante("Calcola un solo mese", "\U0001F4C5", self.calcola_mese)
        pulsante("Apri i turni (Excel)", "\U0001F4CA", lambda: self.apri("file_turni"))
        gruppo("MESI A PARTE")
        self.mese = QComboBox()
        self.mese.setToolTip("Il mese da salvare a parte (ci sono solo i mesi già calcolati). Segue il mese "
                             "mostrato nella pagina, e scegliendolo qui la pagina va su quel mese.")
        self.mese.activated.connect(self.mese_scelto_a_lato)
        lv.addWidget(self.mese)
        self.comandi.append(self.mese)
        pulsante("Salva il mese", "\U0001F4BE", self.salva_mese)
        pulsante("Cartella Mesi", "\U0001F5C2", self.apri_mesi, ferma=False)
        pulsante("Calendari per il telefono", "\U0001F4F1", self.calendari)
        gruppo("PROGRAMMA")
        pulsante("Impostazioni", "⚙", self.impostazioni)
        pulsante("Aggiorna programma", "\U0001F504", lambda: self.controlla_aggiornamenti(), ferma=False)
        r_agg = QHBoxLayout()
        r_agg.setContentsMargins(8, 2, 0, 0)
        r_agg.setSpacing(8)
        for icona, azione, spiega in (
                ("\U0001F4D6", self.leggimi, "<b>Istruzioni complete</b><br>Apre LEGGIMI.txt: tutte le regole dei "
                 "turni, le impostazioni e la spiegazione di ogni comando."),
                ("?", self.come_si_usa, "<b>Come si usa</b><br>Guida veloce di una pagina: i passi di ogni mese, "
                 "la pagina Modifica, il significato dei colori, cosa fare per un'assenza improvvisa.")):
            b = QPushButton(icona, objectName="aiuto" if icona == "?" else "libro", clicked=azione, toolTip=spiega)
            b.setFixedSize(32, 32)
            b.setCursor(Qt.PointingHandCursor)
            r_agg.addWidget(b)
        r_agg.addStretch()
        lv.addLayout(r_agg)
        lv.addStretch()
        versione = QLabel(f"Turni · versione {aggiornamento.VERSIONE}", objectName="periodo")
        lv.addWidget(versione)
        riga.addWidget(lato)

        # ---- destra ----
        destra = QWidget(objectName="destra")
        dv = QVBoxLayout(destra)
        dv.setContentsMargins(24, 18, 24, 12)
        dv.setSpacing(10)
        div = QSplitter(Qt.Vertical)
        self.pile = QStackedWidget()
        import editor
        import pagina_pazienti
        self.editor = editor.Modifica(self)
        self.pag_pazienti = pagina_pazienti.GestionePazienti(self, self.editor)
        self.pile.addWidget(self.editor)
        self.pile.addWidget(self.pag_pazienti)
        div.addWidget(self.pile)
        messaggi = QFrame(objectName="carta")
        mv = QVBoxLayout(messaggi)
        mv.setContentsMargins(14, 8, 10, 8)
        mv.addWidget(QLabel("Messaggi", objectName="sezione"))
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setFont(QFont("Consolas", 10))
        mv.addWidget(self.log)
        div.addWidget(messaggi)
        div.setStretchFactor(0, 1)
        div.setSizes([780, 90])
        messaggi.setMinimumHeight(70)
        dv.addWidget(div, 1)

        fondo = QHBoxLayout()
        self.l_stato = QLabel("Pronto.", objectName="nota")
        fondo.addWidget(self.l_stato, 1)
        self.barra = QProgressBar()
        self.barra.setFixedWidth(280)
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        fondo.addWidget(self.barra)
        dv.addLayout(fondo)
        riga.addWidget(destra, 1)

        for testo, tipo in getattr(self, "_in_attesa", []):
            self.scrivi(testo, tipo)
        self.aggiorna_info()
        self.scrivi("Benvenuto in Turni: tieni il mouse fermo su un comando a sinistra per sapere a cosa serve.\n")
        QApplication.instance().applicationStateChanged.connect(
            lambda s: s == Qt.ApplicationActive and self.editor.controlla_file())
        QTimer.singleShot(2000, lambda: self.controlla_aggiornamenti(silenzioso=True))

    # ---------- pagine ----------
    def pagina(self, n):
        if n == self.pile.currentIndex():
            return
        if n == 1:
            self.pile.setCurrentIndex(1)
            self.pag_pazienti.ricarica()
            self.p_paz.setChecked(True)
        else:
            e = self.editor
            if e.dati is not None:
                if self.pag_pazienti.cal is not None and self.pag_pazienti.scelta.currentText() in e.nomi_mesi:
                    e.scelta.setCurrentText(self.pag_pazienti.scelta.currentText())
                e.mostra_mese()
            self.pile.setCurrentIndex(0)
            self.p_turni.setChecked(True)

    def cambia_pagina(self):
        self.pagina(1 - self.pile.currentIndex())

    # ---------- il mese della barra segue quello mostrato, e viceversa ----------
    def mese_mostrato(self, mese):
        """La pagina mostra il mese (anno, mese): la tendina di "Salva il mese" va sullo stesso."""
        if not isinstance(getattr(self, "mese", None), QComboBox):
            return                                                     # finestra ancora in costruzione
        nome = nome_foglio(mese)
        if self.mese.findText(nome) >= 0:
            self.mese.setCurrentText(nome)

    def mese_scelto_a_lato(self, _=None):
        """Scelto un mese nella barra: la pagina aperta (turni o pazienti) mostra quel mese."""
        e = self.editor
        if e.dati is None:
            return
        for k, m in enumerate(e.cal.mesi):
            if nome_foglio(m) == self.mese.currentText():
                if self.pile.currentIndex() == 0:
                    if e.scelta.currentIndex() != k:
                        e.scelta.setCurrentIndex(k)
                        e.mostra_mese()
                else:
                    p = self.pag_pazienti
                    if p.cal is not None and p.scelta.findText(e.nomi_mesi[k]) >= 0 \
                            and p.scelta.currentText() != e.nomi_mesi[k]:
                        p.scelta.setCurrentText(e.nomi_mesi[k])
                        p.mostra_mese()
                return

    # ---------- messaggi ----------
    def scrivi(self, testo, tipo=None):
        if not hasattr(self, "log"):              # messaggi mentre la finestra si sta ancora costruendo
            self._in_attesa = getattr(self, "_in_attesa", []) + [(testo, tipo)]
            return
        c = self.log.textCursor()
        c.movePosition(QTextCursor.End)
        f = QTextCharFormat()
        if tipo == "errore":
            f.setForeground(QColor(stile.ROSSO_T))
            f.setFontWeight(QFont.Bold)
        elif tipo == "ok":
            f.setForeground(QColor(stile.VERDE))
            f.setFontWeight(QFont.Bold)
        c.insertText(testo, f)
        self.log.setTextCursor(c)
        self.log.ensureCursorVisible()

    def stato(self, testo):
        self.l_stato.setText(testo)

    def ricevi(self, tipo, dato):
        if tipo == "testo":
            t = "errore" if "ERRORE" in dato else ("ok" if dato.startswith(("Fatto", "Salvato")) else None)
            self.scrivi(dato, t)
            if self.mesi_totali and re.search(r"\d\d/\d{4}(?: calcolato in|: uguale al calcolo precedente)", dato):
                self.mesi_fatti += 1
                self.barra.setRange(0, 100)
                self.barra.setValue(int(100 * self.mesi_fatti / self.mesi_totali))
                self.stato(f"Calcolo: {self.mesi_fatti} mesi su {self.mesi_totali}...")
        elif tipo == "fine":
            self.fine_lavoro(*dato)
        elif tipo == "aggiornamento":
            self.esito_aggiornamento(*dato)

    def errore_finestra(self, *info):
        """Errore imprevisto in un comando: va in errori.log, la finestra resta aperta."""
        if getattr(self, "_in_errore", False):
            return
        self._in_errore = True
        try:
            with open(turni.percorso("errori.log"), "a", encoding="utf-8") as f:
                f.write(f"\n===== {datetime.now():%d/%m/%Y %H:%M:%S} =====\n"
                        f"{''.join(traceback.format_exception(*info))}")
            self.scrivi("ERRORE IMPREVISTO: i dettagli sono in errori.log\n", "errore")
        except Exception:
            pass
        finally:
            self._in_errore = False

    def closeEvent(self, e):
        if self._esco:
            e.accept()
            return
        if not self.occupato and not self.editor.lascia():
            e.ignore()
            return
        if self.occupato and not stile.domanda(
                self, "Il programma sta ancora lavorando (calcolo o salvataggio).\nSe chiudi adesso il lavoro va "
                      "perso (i file salvati prima restano intatti).\n\nVuoi chiudere lo stesso?",
                si="Chiudi", no="Aspetta", predefinito=False):
            e.ignore()
            return
        e.accept()

    # ---------- lavori in sottofondo ----------
    def esegui(self, funzione, *argomenti, descrizione="Lavoro in corso...", dopo=None):
        if self.occupato or not self.editor.lascia():
            return
        self.occupato = True
        self.editor.blocca(True)
        for b in self.comandi:
            b.setEnabled(False)
        self.stato(descrizione)
        if not self.mesi_totali:
            self.barra.setRange(0, 0)              # barra che scorre

        def lavoro():
            errore = None
            try:
                funzione(*argomenti)
            except ErroreUtente as e:
                errore = str(e)
            except PermissionError as e:
                errore = f"un file è aperto in Excel, chiudilo e riprova ({os.path.basename(str(e.filename))})"
            except Exception:
                turni._errore_imprevisto()
                errore = "errore imprevisto: i dettagli sono in errori.log"
            self.ponte.messaggio.emit("fine", (errore, dopo))

        threading.Thread(target=lavoro, daemon=True).start()

    def fine_lavoro(self, errore, dopo):
        self.occupato = False
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.mesi_totali = self.mesi_fatti = 0
        for b in self.comandi:
            b.setEnabled(True)
        self.editor.blocca(False)
        self.editor.ricarica()
        if self.pile.currentIndex() == 1:
            self.pag_pazienti.ricarica()
        if errore:
            self.scrivi(f"ERRORE: {errore}\n", "errore")
            self.stato("Errore.")
            stile.errore(self, errore)
        else:
            self.stato("Fatto.")
        self.aggiorna_info()
        if dopo and not errore:
            dopo()

    # ---------- aggiornamento online ----------
    def controlla_aggiornamenti(self, silenzioso=False):
        """silenzioso (all'avvio): dice qualcosa solo se c'è una versione nuova."""
        if self.cerco_aggiornamenti:
            return
        self.cerco_aggiornamenti = True
        if not silenzioso:
            self.stato("Controllo gli aggiornamenti...")

        def lavoro():
            try:
                esito = ("ok", aggiornamento.cerca())
            except aggiornamento.ErroreAggiornamento as e:
                esito = ("errore", str(e))
            except Exception as e:
                esito = ("errore", f"errore imprevisto ({e})")
            self.ponte.messaggio.emit("aggiornamento", (esito, silenzioso))

        threading.Thread(target=lavoro, daemon=True).start()

    def esito_aggiornamento(self, esito, silenzioso):
        self.cerco_aggiornamenti = False
        if not silenzioso and not self.occupato:
            self.stato("Pronto.")
        tipo, dato = esito
        if tipo == "errore":
            if not silenzioso:
                stile.avviso(self, f"Non riesco a controllare gli aggiornamenti: {dato}.")
            return
        if dato is None:
            if not silenzioso:
                stile.info(self, f"Hai già l'ultima versione ({aggiornamento.VERSIONE}).")
            return
        versione, zip_, note = dato
        if len(note) > 800:
            note = note[:800] + "..."
        testo = (f"E disponibile la versione {versione} del programma (adesso hai la {aggiornamento.VERSIONE}).\n\n"
                 + (f"Novità:\n{note}\n\n" if note else "")
                 + "Aggiorno adesso? Il programma si chiude e si riapre da solo dopo qualche secondo.\n"
                   "Le tue impostazioni, le richieste e i turni non vengono toccati.")
        if not stile.domanda(self, testo, si="Aggiorna", no="Non ora"):
            self.scrivi(f"C'è la versione {versione} del programma: per installarla usa \"Controlla "
                        "aggiornamenti\" nella barra a sinistra.\n")
            return
        if self.occupato:
            stile.info(self, "Il programma sta lavorando: aspetta che finisca, poi usa \"Aggiorna programma\".")
            return
        pronto = {}

        def scarica():
            try:
                pronto["script"] = aggiornamento.prepara(zip_)
            except aggiornamento.ErroreAggiornamento as e:
                raise ErroreUtente(f"aggiornamento non riuscito: {e}")
            print(f"Versione {versione} scaricata: il programma si chiude e si riapre aggiornato.")

        def installa():
            aggiornamento.avvia_installazione(pronto["script"])
            self._esco = True
            self.close()

        self.esegui(scarica, descrizione=f"Scarico la versione {versione}...", dopo=installa)

    # ---------- azioni ----------
    def aggiorna_info(self):
        try:
            cfg = carica_config(turni.CARTELLA)
        except ErroreUtente as e:
            self.l_periodo.setText("Impostazioni da correggere")
            self.scrivi(f"ERRORE nelle impostazioni: {e}\n", "errore")
            return None
        self.l_ruolo.setText(str(cfg.get("intestazione", "")).strip())
        self.l_periodo.setText(f"Periodo {cfg['inizio']} → {cfg['fine']}")
        mesi = []
        file_t = turni.percorso(cfg["file_turni"])
        if os.path.exists(file_t):
            try:
                mesi = mesi_calcolati(file_t)
            except Exception:
                mesi = []
        vecchio = self.mese.currentText()
        self.mese.clear()
        if mesi:
            self.mese.addItems(mesi)
            self.mese.setCurrentText(vecchio if vecchio in mesi else mesi[0])
            e = getattr(self, "editor", None)
            if e is not None and e.dati is not None and e.scelta.currentText() in e.nomi_mesi:
                self.mese_mostrato(e.mese())
        else:
            self.mese.addItem("(prima calcola i turni)")
        return cfg

    def calcola(self):
        cfg = self.aggiorna_info()
        if cfg is None:
            return
        n = (cfg["_fine"][0] - cfg["_inizio"][0]) * 12 + cfg["_fine"][1] - cfg["_inizio"][1] + 1
        minuti = n * cfg["secondi_per_mese"] * 3 // 120 + 1
        if not stile.domanda(self, f"Calcolo di {n} mesi: al massimo circa {minuti} minuti (i mesi che non cambiano "
                                   "si riprendono dal calcolo precedente).\nI file aperti in Excel vengono salvati e chiusi. Continuo?",
                             si="Calcola", no="Annulla"):
            return
        self.mesi_totali, self.mesi_fatti = n, 0
        self.barra.setRange(0, 100)
        self.esegui(turni.comando_calcola, True, descrizione=f"Calcolo: 0 mesi su {n}...")

    def calcola_mese(self):
        cfg = self.aggiorna_info()
        if cfg is None:
            return
        if not os.path.exists(turni.percorso(cfg["file_turni"])):
            stile.info(self, f"{cfg['file_turni']} non esiste ancora: la prima volta calcola tutto il periodo con "
                             "\"CALCOLA I TURNI\".")
            return
        from calendario import MESI
        (a, m), fine = cfg["_inizio"], tuple(cfg["_fine"])
        mesi = []
        while (a, m) <= fine:
            mesi.append((f"{MESI[m - 1]} {a}", f"{a}-{m:02d}"))
            a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        d = QDialog(self)
        d.setWindowTitle("Calcola un solo mese")
        v = QVBoxLayout(d)
        v.setContentsMargins(22, 18, 22, 16)
        v.addWidget(QLabel("Mese da ricalcolare", objectName="sezione"))
        scelta = QComboBox()
        scelta.addItems([n for n, _ in mesi])
        attuale = self.editor.scelta.currentText()
        scelta.setCurrentText(attuale if attuale in dict(mesi) else mesi[0][0])
        v.addWidget(scelta)
        stabile = QCheckBox("Cambia il meno possibile i turni già fatti del mese")
        stabile.setChecked(True)
        stabile.setToolTip("Per un'assenza improvvisa o pochi pazienti in più: si cambiano solo i turni che servono, "
                           "così chi ha già i turni del mese li ritrova quasi tutti uguali. Senza la spunta il mese si "
                           "ricalcola liberamente (ore e notti più pareggiate, ma più turni diversi).")
        v.addWidget(stabile)
        v.addWidget(QLabel("Gli altri mesi restano come sono. I file aperti in Excel vengono salvati e chiusi.", objectName="nota"))
        bt = QHBoxLayout()
        bt.addStretch()
        bt.addWidget(QPushButton("Annulla", clicked=d.reject))
        bt.addWidget(QPushButton("Calcola", objectName="primario", clicked=d.accept, default=True))
        v.addLayout(bt)
        if d.exec() != QDialog.Accepted:
            return
        nome = scelta.currentText()
        self.mesi_totali, self.mesi_fatti = 1, 0
        self.esegui(turni.comando_calcola, True, False, dict(mesi)[nome], stabile.isChecked(),
                    descrizione=f"Calcolo di {nome}...")
        if not self.occupato:
            self.mesi_totali = 0

    def apri(self, chiave):
        cfg = self.aggiorna_info()
        if cfg is None:
            return
        f = turni.percorso(cfg[chiave])
        if not os.path.exists(f):
            consiglio = "prepara le richieste" if chiave == "file_richieste" else "calcola i turni"
            stile.info(self, f"{cfg[chiave]} non esiste ancora: prima {consiglio}.")
            return
        if chiave == "file_richieste":
            self.esegui(turni.aggiorna_promemoria, descrizione="Preparo le richieste...", dopo=lambda: os.startfile(f))
            return
        os.startfile(f)

    def importa(self):
        f, _ = QFileDialog.getOpenFileName(self, "Scegli il vecchio file Excel con le macro", turni.CARTELLA,
                                           "File Excel (*.xlsm *.xlsx);;Tutti i file (*.*)")
        if f:
            self.esegui(turni.comando_importa, f, descrizione="Importazione...")

    def salva_mese(self):
        mesi = [self.mese.itemText(k) for k in range(self.mese.count())]
        scelta = self.mese.currentText()
        if scelta not in mesi or scelta.startswith("("):
            stile.info(self, "Non ci sono mesi calcolati: prima calcola i turni.")
            return
        self.esegui(turni.comando_salva_mese, str(mesi.index(scelta) + 1), True, descrizione="Salvataggio del mese...")

    def calendari(self):
        cfg = self.aggiorna_info()
        if cfg is None:
            return
        if not os.path.exists(turni.percorso(cfg["file_turni"])):
            stile.info(self, f"{cfg['file_turni']} non esiste ancora: prima calcola i turni.")
            return
        self.esegui(turni.comando_calendari, True, descrizione="Preparo i calendari...")

    def apri_mesi(self):
        cartella = turni.percorso("Mesi")
        os.makedirs(cartella, exist_ok=True)
        os.startfile(cartella)

    def come_si_usa(self):
        """Finestra "Come si usa": la guida veloce (quella completa e LEGGIMI.txt, tasto col libro)."""
        d = QDialog(self)
        d.setWindowTitle("Come si usa")
        d.resize(760, 640)
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 16)
        v.addWidget(QLabel("Come si usa", objectName="titolo"))
        t = QTextEdit(readOnly=True)
        t.setHtml(COME_SI_USA)
        v.addWidget(t, 1)
        bt = QHBoxLayout()
        bt.addWidget(QPushButton("Istruzioni complete (LEGGIMI)", clicked=self.leggimi))
        bt.addStretch()
        bt.addWidget(QPushButton("Chiudi", objectName="primario", clicked=d.accept, default=True))
        v.addLayout(bt)
        d.exec()

    def leggimi(self):
        f = turni.percorso("LEGGIMI.txt")
        if os.path.exists(f):
            os.startfile(f)
        else:
            stile.info(self, "LEGGIMI.txt non trovato.")

    def impostazioni(self):
        if self.occupato or not self.editor.lascia():
            return
        try:
            carica_config(turni.CARTELLA)
            with open(turni.percorso("config.json"), encoding="utf-8-sig") as f:
                cfg = json.load(f)
        except (ErroreUtente, json.JSONDecodeError) as e:
            if stile.domanda(self, f"config.json ha un errore ({e}).\nVuoi aprirlo con il Blocco note?"):
                os.startfile(turni.percorso("config.json"))
            return
        Impostazioni(self, cfg).exec()


class Impostazioni(QDialog):
    """Finestra per cambiare config.json senza aprirlo a mano."""

    def __init__(self, padre, cfg):
        super().__init__(padre)
        self.padre, self.cfg = padre, cfg
        self.setWindowTitle("Impostazioni")
        self.setMinimumWidth(640)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 16)
        v.addWidget(QLabel("Impostazioni", objectName="titolo"))
        modulo = QFormLayout()
        modulo.setHorizontalSpacing(16)
        modulo.setVerticalSpacing(8)
        v.addLayout(modulo)
        self.campi = {}

        def campo(etichetta, chiave, valore, aiuto=""):
            e = QLineEdit(str(valore))
            e.setPlaceholderText(aiuto)
            e.setToolTip(aiuto)
            self.campi[chiave] = e
            modulo.addRow(etichetta, e)

        campo("Primo mese", "inizio", cfg["inizio"], "es. 2026-12")
        campo("Ultimo mese", "fine", cfg["fine"], "es. 2027-12")
        campo("Persone del gruppo A", "gruppo_A", cfg["gruppo_A"], "le prime dell'elenco; le altre sono il gruppo B")
        campo("Mattine / Pomeriggi / Notti al giorno", "al_giorno",
              f"{cfg.get('mattine_al_giorno', 5)} / {cfg.get('pomeriggi_al_giorno', 5)} / {cfg.get('notti_al_giorno', 2)}",
              "es. 5 / 5 / 2 (dove non sono scritti i pazienti)")
        giorni_n = cfg.get("giorni_notte", ["lun", "mer", "ven"])
        campo("Giorni delle notti", "giorni_notte", ", ".join(giorni_n) if isinstance(giorni_n, list) else giorni_n,
              "es. lun, mer, ven")
        campo("Lunghe al mese (gruppo A)", "lunghe_al_mese_gruppo_A", cfg["lunghe_al_mese_gruppo_A"])
        campo("Notti massime al mese", "max_notti_al_mese", cfg["max_notti_al_mese"], "per persona")
        ore = cfg.get("ore", {})
        vecchi = {"S": "N", "MP": "L"}
        campo("Ore M / P / S / MP", "ore", " / ".join(str(ore.get(s, ore.get(vecchi.get(s), ""))).replace(".", ",") for s in TURNI))
        campo("Pazienti per infermiere", "pazienti_per_infermiere", cfg.get("pazienti_per_infermiere", 4),
              "infermieri = pazienti / questo numero, per eccesso")
        campo("Pazienti massimi M-P / notte", "max_paz",
              f"{cfg.get('max_pazienti_turno', 22)} / {cfg.get('max_pazienti_notte', 8)}", "es. 22 / 8")
        campo("Giorni chiusi", "giorni_chiusi", ", ".join(cfg["giorni_chiusi"]), "giorno-mese, separati da virgola")
        feste = "; ".join(f"{f.get('data', '')} {f.get('nome', '')}".strip()
                          for f in cfg.get("feste_extra", []) if isinstance(f, dict))
        campo("Feste in più", "feste_extra", feste, "es. 29-06 Patrono; separate da punto e virgola")
        campo("Secondi di calcolo per mese", "secondi_per_mese", cfg["secondi_per_mese"], "di più = meglio ma più lento")
        rp = QHBoxLayout()
        self.prec = QLineEdit(cfg.get("file_mesi_precedenti", ""))
        rp.addWidget(self.prec, 1)
        rp.addWidget(QPushButton("Scegli...", clicked=self.scegli_prec))
        rp.addWidget(QPushButton("Nessuno", clicked=self.prec.clear))
        modulo.addRow("File dell'anno prima", rp)
        self.persone = None
        if os.path.exists(turni.percorso(cfg["file_turni"])):
            v.addWidget(QLabel(f"Persone: {len(cfg['persone'])}. Per aggiungerle, toglierle o cambiare i nomi usa la "
                               "pagina \"Modifica i turni\".", objectName="nota"))
        else:
            self.persone = QTextEdit()
            self.persone.setPlainText("\n".join(cfg["persone"]))
            self.persone.setFixedHeight(180)
            modulo.addRow("Persone (una per riga)", self.persone)
        bt = QHBoxLayout()
        bt.addStretch()
        bt.addWidget(QPushButton("Annulla", clicked=self.reject))
        bt.addWidget(QPushButton("Salva", objectName="primario", clicked=self.salva, default=True))
        v.addLayout(bt)

    def scegli_prec(self):
        f, _ = QFileDialog.getOpenFileName(self, "Turni dell'anno prima", turni.CARTELLA, "File Excel (*.xlsx)")
        if f:
            if os.path.dirname(os.path.abspath(f)).lower() == turni.CARTELLA.lower():
                f = os.path.basename(f)
            self.prec.setText(f)

    def salva(self):
        nuovo = dict(self.cfg)
        try:
            for k in ("inizio", "fine"):
                nuovo[k] = self.campi[k].text().strip()
            for k in ("gruppo_A", "lunghe_al_mese_gruppo_A", "max_notti_al_mese", "secondi_per_mese",
                      "pazienti_per_infermiere"):
                testo = self.campi[k].text().strip()
                if not testo.isdigit():
                    raise ErroreUtente(f"\"{testo}\" non è un numero intero")
                nuovo[k] = int(testo)
            if nuovo["secondi_per_mese"] < 1:
                raise ErroreUtente("i secondi di calcolo per mese devono essere almeno 1")
            valori = [x.strip().replace(",", ".") for x in self.campi["ore"].text().split("/")]
            try:
                numeri = [float(x) for x in valori]
            except ValueError:
                numeri = []
            if len(numeri) != 4:
                raise ErroreUtente("scrivi le ore come 5.5 / 5.5 / 5.5 / 11")
            nuovo["ore"] = {s: (int(n) if n == int(n) else n) for s, n in zip(TURNI, numeri)}
            al_giorno = [x.strip() for x in self.campi["al_giorno"].text().split("/")]
            if len(al_giorno) != 3 or not all(x.isdigit() for x in al_giorno):
                raise ErroreUtente("scrivi mattine, pomeriggi e notti al giorno come 5 / 5 / 2")
            nuovo["mattine_al_giorno"], nuovo["pomeriggi_al_giorno"], nuovo["notti_al_giorno"] = map(int, al_giorno)
            mp = [x.strip() for x in self.campi["max_paz"].text().split("/")]
            if len(mp) != 2 or not all(x.isdigit() for x in mp):
                raise ErroreUtente("scrivi i pazienti massimi come 22 / 8")
            nuovo["max_pazienti_turno"], nuovo["max_pazienti_notte"] = map(int, mp)
            giorni_n = [NOMI_GIORNI_BREVI[d] for d in leggi_giorni_notte(self.campi["giorni_notte"].text())]
            if not giorni_n and nuovo["notti_al_giorno"]:
                raise ErroreUtente("scrivi in quali giorni ci sono le notti (es. lun, mer, ven)")
            nuovo["giorni_notte"] = giorni_n
            nuovo["giorni_chiusi"] = [x.strip() for x in self.campi["giorni_chiusi"].text().split(",") if x.strip()]
            feste = []
            for x in self.campi["feste_extra"].text().split(";"):
                parti = x.strip().split(maxsplit=1)
                if parti:
                    feste.append({"data": parti[0], "nome": parti[1].strip() if len(parti) > 1 else "Festa"})
            nuovo["feste_extra"] = feste
            nuovo["file_mesi_precedenti"] = self.prec.text().strip()
            if self.persone is not None:
                nuovo["persone"] = [p.strip() for p in self.persone.toPlainText().splitlines() if p.strip()]
        except ErroreUtente as e:
            stile.errore(self, str(e))
            return
        file_c = turni.percorso("config.json")
        with open(file_c, encoding="utf-8-sig") as f:
            vecchio = f.read()
        with open(file_c, "w", encoding="utf-8") as f:
            json.dump(nuovo, f, ensure_ascii=False, indent=2)
        try:
            carica_config(turni.CARTELLA)
        except ErroreUtente as e:
            with open(file_c, "w", encoding="utf-8") as f:
                f.write(vecchio)
            stile.errore(self, f"Non salvato: {str(e).replace('in config.json ', '')}")
            return
        self.accept()
        self.padre.scrivi("Impostazioni salvate.\n", "ok")
        self.padre.aggiorna_info()
        self.padre.editor.ricarica()
        if self.padre.pile.currentIndex() == 1:          # pazienti massimi e per infermiere nuovi
            self.padre.pag_pazienti.ricarica()


def avvia():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(stile.QSS)
    w = Finestra()
    w.showMaximized()
    app.exec()


if __name__ == "__main__":
    avvia()
