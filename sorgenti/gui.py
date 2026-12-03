"""Finestra del programma Turni (si apre con doppio clic su Turni.exe)."""
import json
import os
import queue
import re
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import turni
from excel import mesi_calcolati
from regole import NOMI_GIORNI_BREVI, TURNI, ErroreUtente, carica_config, leggi_giorni_notte

TITOLO = "Turni"
SFONDO = "#f4f6f8"


class _Uscita:
    """Manda tutto quello che il programma scrive con print() nella finestra."""

    def __init__(self, coda):
        self.coda = coda

    def write(self, testo):
        if testo:
            self.coda.put(("testo", testo))

    def flush(self):
        pass


class Finestra:
    def __init__(self, root):
        self.root = root
        self.coda = queue.Queue()
        self.occupato = False
        self.mesi_totali = 0
        self.mesi_fatti = 0
        sys.stdout = sys.stderr = _Uscita(self.coda)
        root.report_callback_exception = self.errore_finestra
        root.protocol("WM_DELETE_WINDOW", self.chiudi)

        root.title(TITOLO)
        root.geometry("920x730")
        root.minsize(780, 670)
        root.configure(bg=SFONDO)
        stile = ttk.Style(root)
        if "vista" in stile.theme_names():
            stile.theme_use("vista")
        stile.configure("Titolo.TLabel", font=("Segoe UI", 18, "bold"), background=SFONDO)
        stile.configure("Coordinatore.TLabel", font=("Segoe UI", 16, "italic"), background=SFONDO,
                        foreground="#1f4e79")
        stile.configure("Info.TLabel", font=("Segoe UI", 10), background=SFONDO, foreground="#444")
        stile.configure("Sezione.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        stile.configure("Grande.TButton", font=("Segoe UI", 10), padding=(10, 6))
        stile.configure("Principale.TButton", font=("Segoe UI", 11, "bold"), padding=(10, 10))

        try:                                    # riga in alto: "intestazione" di config.json
            intestazione = str(carica_config(turni.CARTELLA).get("intestazione", "")).strip()
        except ErroreUtente:
            intestazione = ""
        if intestazione:
            ttk.Label(root, text=intestazione, style="Coordinatore.TLabel").pack(anchor="w", padx=18, pady=(12, 0))
        testa = tk.Frame(root, bg=SFONDO)
        testa.pack(fill="x", padx=16, pady=(0, 6))
        ttk.Label(testa, text="Turni", style="Titolo.TLabel").pack(side="left")
        self.info = ttk.Label(testa, text="", style="Info.TLabel")
        self.info.pack(side="left", padx=16, pady=(6, 0))

        fondo = tk.Frame(root, bg=SFONDO)
        fondo.pack(side="bottom", fill="x", padx=16, pady=(4, 12))
        self.stato = ttk.Label(fondo, text="Pronto.", style="Info.TLabel")
        self.stato.pack(side="left")
        self.barra = ttk.Progressbar(fondo, length=300, mode="determinate")
        self.barra.pack(side="right")

        corpo = tk.Frame(root, bg=SFONDO)
        corpo.pack(fill="both", expand=True, padx=16, pady=6)
        sinistra = tk.Frame(corpo, bg=SFONDO)
        sinistra.pack(side="left", fill="y")
        self.pulsanti = []

        def pulsante(padre, testo, comando, stile_p="Grande.TButton"):
            b = ttk.Button(padre, text=testo, command=comando, style=stile_p)
            b.pack(fill="x", padx=8, pady=3)
            self.pulsanti.append(b)
            return b

        r = ttk.LabelFrame(sinistra, text=" 1. Richieste ", style="Sezione.TLabelframe")
        r.pack(fill="x", pady=(0, 8))
        pulsante(r, "Prepara / aggiorna le richieste", lambda: self.esegui(turni.comando_richieste))
        pulsante(r, "Apri le richieste (Excel)", lambda: self.apri("file_richieste"))
        pulsante(r, "Importa assenze dal vecchio file...", self.importa)

        c = ttk.LabelFrame(sinistra, text=" 2. Calcolo ", style="Sezione.TLabelframe")
        c.pack(fill="x", pady=(0, 8))
        pulsante(c, "CALCOLA I TURNI", self.calcola, "Principale.TButton")
        pulsante(c, "Apri i turni calcolati (Excel)", lambda: self.apri("file_turni"))

        m = ttk.LabelFrame(sinistra, text=" 3. Salva un mese a parte ", style="Sezione.TLabelframe")
        m.pack(fill="x", pady=(0, 8))
        self.mese = ttk.Combobox(m, state="readonly", font=("Segoe UI", 10))
        self.mese.pack(fill="x", padx=8, pady=(6, 3))
        self.pulsanti.append(self.mese)
        pulsante(m, "Salva il mese e aprilo", self.salva_mese)
        pulsante(m, "Apri la cartella Mesi", self.apri_mesi)

        a = ttk.LabelFrame(sinistra, text=" Impostazioni ", style="Sezione.TLabelframe")
        a.pack(fill="x")
        pulsante(a, "Periodo, persone, regole...", self.impostazioni)
        pulsante(a, "Leggimi (istruzioni)", self.leggimi)

        destra = ttk.LabelFrame(corpo, text=" Messaggi ", style="Sezione.TLabelframe")
        destra.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.log = tk.Text(destra, wrap="word", font=("Consolas", 10), relief="flat",
                           bg="white", padx=8, pady=6, state="disabled")
        barra = ttk.Scrollbar(destra, command=self.log.yview)
        self.log.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("errore", foreground="#c00000", font=("Consolas", 10, "bold"))
        self.log.tag_configure("ok", foreground="#1a7f37", font=("Consolas", 10, "bold"))

        self.aggiorna_info()
        self.scrivi("Benvenuto. Passi: 1) prepara e compila le richieste, 2) calcola i turni, "
                    "3) se ti serve salva un mese a parte.\n\n")
        self.root.after(100, self.leggi_coda)

    def errore_finestra(self, *info):
        """Errore imprevisto in un pulsante: va in errori.log, la finestra resta aperta."""
        import traceback
        from datetime import datetime
        with open(turni.percorso("errori.log"), "a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now():%d/%m/%Y %H:%M:%S} =====\n{''.join(traceback.format_exception(*info))}")
        self.scrivi("ERRORE IMPREVISTO: i dettagli sono in errori.log\n", "errore")

    def chiudi(self):
        """Chiusura della finestra: se c'e un lavoro in corso chiede conferma."""
        if self.occupato and not messagebox.askyesno(
                TITOLO, "Il programma sta ancora lavorando (calcolo o salvataggio).\n"
                        "Se chiudi adesso il lavoro va perso (i file salvati prima restano intatti).\n\n"
                        "Vuoi chiudere lo stesso?", icon="warning", default="no"):
            return
        self.root.destroy()

    # ---------- messaggi ----------
    def scrivi(self, testo, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", testo, tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def leggi_coda(self):
        try:
            while True:
                tipo, dato = self.coda.get_nowait()
                if tipo == "testo":
                    tag = "errore" if "ERRORE" in dato else ("ok" if dato.startswith(("Fatto", "Salvato")) else None)
                    self.scrivi(dato, tag)
                    if self.mesi_totali and re.search(r"\d\d/\d{4} calcolato in", dato):
                        self.mesi_fatti += 1
                        self.barra["value"] = 100 * self.mesi_fatti / self.mesi_totali
                        self.stato.configure(text=f"Calcolo: {self.mesi_fatti} mesi su {self.mesi_totali}...")
                elif tipo == "fine":
                    self.fine_lavoro(*dato)
        except queue.Empty:
            pass
        self.root.after(100, self.leggi_coda)

    # ---------- lavori in sottofondo ----------
    def esegui(self, funzione, *argomenti, descrizione="Lavoro in corso...", dopo=None):
        if self.occupato:
            return
        self.occupato = True
        for b in self.pulsanti:
            b.state(["disabled"])
        self.stato.configure(text=descrizione)
        if not self.mesi_totali:
            self.barra.configure(mode="indeterminate")
            self.barra.start(12)

        def lavoro():
            errore = None
            try:
                funzione(*argomenti)
            except ErroreUtente as e:
                errore = str(e)
            except PermissionError as e:
                errore = f"un file e aperto in Excel, chiudilo e riprova ({os.path.basename(str(e.filename))})"
            except Exception:
                turni._errore_imprevisto()
                errore = "errore imprevisto: i dettagli sono in errori.log"
            self.coda.put(("fine", (errore, dopo)))

        threading.Thread(target=lavoro, daemon=True).start()

    def fine_lavoro(self, errore, dopo):
        self.occupato = False
        self.barra.stop()
        self.barra.configure(mode="determinate", value=0)
        self.mesi_totali = self.mesi_fatti = 0
        for b in self.pulsanti:
            b.state(["!disabled"])
        self.mese.state(["readonly"])
        if errore:
            self.scrivi(f"ERRORE: {errore}\n", "errore")
            self.stato.configure(text="Errore.")
            messagebox.showerror(TITOLO, errore[0].upper() + errore[1:])
        else:
            self.stato.configure(text="Fatto.")
        self.aggiorna_info()
        if dopo and not errore:
            dopo()

    # ---------- azioni ----------
    def aggiorna_info(self):
        try:
            cfg = carica_config(turni.CARTELLA)
        except ErroreUtente as e:
            self.info.configure(text="Impostazioni da correggere")
            self.scrivi(f"ERRORE nelle impostazioni: {e}\n", "errore")
            return None
        self.info.configure(text=f"Periodo {cfg['inizio']} - {cfg['fine']}")
        mesi = []
        file_t = turni.percorso(cfg["file_turni"])
        if os.path.exists(file_t):
            try:
                mesi = mesi_calcolati(file_t)
            except Exception:
                mesi = []
        vecchio = self.mese.get()
        self.mese["values"] = mesi
        if mesi:
            self.mese.set(vecchio if vecchio in mesi else mesi[0])
        else:
            self.mese.set("(prima calcola i turni)")
        return cfg

    def calcola(self):
        cfg = self.aggiorna_info()
        if cfg is None:
            return
        n = (cfg["_fine"][0] - cfg["_inizio"][0]) * 12 + cfg["_fine"][1] - cfg["_inizio"][1] + 1
        minuti = n * cfg["secondi_per_mese"] * 3 // 120 + 1      # due fasi: circa 1,5 volte i secondi
        if not messagebox.askokcancel(TITOLO, f"Calcolo di {n} mesi: ci vogliono circa {minuti} minuti.\n"
                                              "Prima salva e chiudi Richieste.xlsx. Continuo?"):
            return
        self.mesi_totali, self.mesi_fatti = n, 0
        self.barra.configure(mode="determinate", value=0)
        self.esegui(turni.comando_calcola, True, descrizione=f"Calcolo: 0 mesi su {n}...")

    def apri(self, chiave):
        cfg = self.aggiorna_info()
        if cfg is None:
            return
        f = turni.percorso(cfg[chiave])
        if not os.path.exists(f):
            consiglio = "prepara le richieste" if chiave == "file_richieste" else "calcola i turni"
            messagebox.showinfo(TITOLO, f"{cfg[chiave]} non esiste ancora: prima {consiglio}.")
            return
        os.startfile(f)

    def importa(self):
        f = filedialog.askopenfilename(title="Scegli il vecchio file Excel con le macro",
                                       filetypes=[("File Excel", "*.xlsm *.xlsx"), ("Tutti i file", "*.*")])
        if f:
            self.esegui(turni.comando_importa, f, descrizione="Importazione...")

    def salva_mese(self):
        mesi = list(self.mese["values"])
        scelta = self.mese.get()
        if scelta not in mesi:
            messagebox.showinfo(TITOLO, "Non ci sono mesi calcolati: prima calcola i turni.")
            return
        self.esegui(turni.comando_salva_mese, str(mesi.index(scelta) + 1), True, descrizione="Salvataggio del mese...")

    def apri_mesi(self):
        cartella = turni.percorso("Mesi")
        os.makedirs(cartella, exist_ok=True)
        os.startfile(cartella)

    def leggimi(self):
        f = turni.percorso("LEGGIMI.txt")
        if os.path.exists(f):
            os.startfile(f)
        else:
            messagebox.showinfo(TITOLO, "LEGGIMI.txt non trovato.")

    def impostazioni(self):
        if self.occupato:
            return
        try:
            carica_config(turni.CARTELLA)            # crea config.json se manca
            with open(turni.percorso("config.json"), encoding="utf-8-sig") as f:
                cfg = json.load(f)
        except (ErroreUtente, json.JSONDecodeError) as e:
            if messagebox.askyesno(TITOLO, f"config.json ha un errore ({e}).\nVuoi aprirlo con il Blocco note?"):
                os.startfile(turni.percorso("config.json"))
            return
        Impostazioni(self, cfg)


class Impostazioni:
    """Finestra per cambiare config.json senza aprirlo a mano."""

    def __init__(self, padre, cfg):
        self.padre = padre
        self.cfg = cfg
        w = self.w = tk.Toplevel(padre.root)
        w.title("Impostazioni")
        w.transient(padre.root)
        w.grab_set()
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack(fill="both", expand=True)

        self.campi = {}
        riga = 0

        def campo(etichetta, chiave, valore, larghezza=12, aiuto=""):
            nonlocal riga
            ttk.Label(f, text=etichetta).grid(row=riga, column=0, sticky="w", pady=3)
            e = ttk.Entry(f, width=larghezza)
            e.insert(0, str(valore))
            e.grid(row=riga, column=1, sticky="w", pady=3)
            if aiuto:
                ttk.Label(f, text=aiuto, foreground="#666").grid(row=riga, column=2, sticky="w", padx=8)
            self.campi[chiave] = e
            riga += 1

        campo("Primo mese", "inizio", cfg["inizio"], aiuto="es. 2026-12")
        campo("Ultimo mese", "fine", cfg["fine"], aiuto="es. 2027-12")
        campo("Persone del gruppo A", "gruppo_A", cfg["gruppo_A"], 5, "le prime dell'elenco; le altre sono il gruppo B")
        campo("Mattine / Pomeriggi / Notti al giorno", "al_giorno",
              f"{cfg.get('mattine_al_giorno', 5)} / {cfg.get('pomeriggi_al_giorno', 5)} / {cfg.get('notti_al_giorno', 2)}",
              12, "es. 5 / 5 / 2 (la lunga conta come mattina e pomeriggio)")
        giorni_n = cfg.get("giorni_notte", ["lun", "mer", "ven"])
        campo("Giorni delle notti", "giorni_notte", ", ".join(giorni_n) if isinstance(giorni_n, list) else giorni_n,
              20, "es. lun, mer, ven")
        campo("Lunghe al mese (gruppo A)", "lunghe_al_mese_gruppo_A", cfg["lunghe_al_mese_gruppo_A"], 5)
        campo("Notti massime al mese", "max_notti_al_mese", cfg["max_notti_al_mese"], 5, "per persona")
        ore = cfg.get("ore", {})
        vecchi = {"S": "N", "MP": "L"}                 # config.json delle versioni precedenti
        campo("Ore M / P / S / MP", "ore", " / ".join(str(ore.get(s, ore.get(vecchi.get(s), ""))) for s in TURNI), 20)
        campo("Giorni chiusi", "giorni_chiusi", ", ".join(cfg["giorni_chiusi"]), 30, "giorno-mese, separati da virgola")
        feste = "; ".join(f"{f.get('data', '')} {f.get('nome', '')}".strip()
                          for f in cfg.get("feste_extra", []) if isinstance(f, dict))
        campo("Feste in piu", "feste_extra", feste, 30, "es. 29-06 Patrono; separate da punto e virgola")
        campo("Secondi di calcolo per mese", "secondi_per_mese", cfg["secondi_per_mese"], 5, "di piu = un po' meglio, ma piu lento")

        ttk.Label(f, text="File dell'anno prima").grid(row=riga, column=0, sticky="w", pady=3)
        rp = ttk.Frame(f)
        rp.grid(row=riga, column=1, columnspan=2, sticky="w")
        self.prec = ttk.Entry(rp, width=40)
        self.prec.insert(0, cfg.get("file_mesi_precedenti", ""))
        self.prec.pack(side="left")
        ttk.Button(rp, text="Scegli...", command=self.scegli_prec).pack(side="left", padx=4)
        ttk.Button(rp, text="Nessuno", command=lambda: self.prec.delete(0, "end")).pack(side="left")
        riga += 1

        ttk.Label(f, text="Persone (una per riga)").grid(row=riga, column=0, sticky="nw", pady=(8, 3))
        self.persone = tk.Text(f, width=30, height=12, font=("Segoe UI", 10))
        self.persone.insert("1.0", "\n".join(cfg["persone"]))
        self.persone.grid(row=riga, column=1, columnspan=2, sticky="w", pady=(8, 3))
        riga += 1
        ttk.Label(f, text="Se cambi i nomi, poi rifai \"Prepara / aggiorna le richieste\".",
                  foreground="#666").grid(row=riga, column=0, columnspan=3, sticky="w", pady=(4, 0))
        riga += 1

        bt = ttk.Frame(f)
        bt.grid(row=riga, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(bt, text="Annulla", command=w.destroy).pack(side="right")
        ttk.Button(bt, text="Salva", command=self.salva).pack(side="right", padx=6)
        w.bind("<Escape>", lambda e: w.destroy())

    def scegli_prec(self):
        f = filedialog.askopenfilename(parent=self.w, title="Turni dell'anno prima",
                                       initialdir=turni.CARTELLA, filetypes=[("File Excel", "*.xlsx")])
        if f:
            if os.path.dirname(os.path.abspath(f)).lower() == turni.CARTELLA.lower():
                f = os.path.basename(f)
            self.prec.delete(0, "end")
            self.prec.insert(0, f)

    def salva(self):
        nuovo = dict(self.cfg)
        try:
            for k in ("inizio", "fine"):
                nuovo[k] = self.campi[k].get().strip()
            for k in ("gruppo_A", "lunghe_al_mese_gruppo_A", "max_notti_al_mese", "secondi_per_mese"):
                testo = self.campi[k].get().strip()
                if not testo.isdigit():
                    raise ErroreUtente(f"\"{testo}\" non e un numero intero")
                nuovo[k] = int(testo)
            valori = [v.strip().replace(",", ".") for v in self.campi["ore"].get().split("/")]
            if len(valori) != 4:
                raise ErroreUtente("scrivi le ore come 5.5 / 5.5 / 5.5 / 11")
            try:
                numeri = [float(v) for v in valori]
            except ValueError:
                raise ErroreUtente("scrivi le ore come 5.5 / 5.5 / 5.5 / 11")
            nuovo["ore"] = {s: (int(n) if n == int(n) else n) for s, n in zip(TURNI, numeri)}
            al_giorno = [v.strip() for v in self.campi["al_giorno"].get().split("/")]
            if len(al_giorno) != 3 or not all(v.isdigit() for v in al_giorno):
                raise ErroreUtente("scrivi mattine, pomeriggi e notti al giorno come 5 / 5 / 2")
            nuovo["mattine_al_giorno"], nuovo["pomeriggi_al_giorno"], nuovo["notti_al_giorno"] = map(int, al_giorno)
            giorni_n = [NOMI_GIORNI_BREVI[d] for d in leggi_giorni_notte(self.campi["giorni_notte"].get())]
            if not giorni_n and nuovo["notti_al_giorno"]:
                raise ErroreUtente("scrivi in quali giorni ci sono le notti (es. lun, mer, ven)")
            nuovo["giorni_notte"] = giorni_n
            nuovo["giorni_chiusi"] = [t.strip() for t in self.campi["giorni_chiusi"].get().split(",") if t.strip()]
            feste = []
            for t in self.campi["feste_extra"].get().split(";"):
                parti = t.strip().split(maxsplit=1)
                if parti:
                    feste.append({"data": parti[0], "nome": parti[1].strip() if len(parti) > 1 else "Festa"})
            nuovo["feste_extra"] = feste
            nuovo["file_mesi_precedenti"] = self.prec.get().strip()
            nuovo["persone"] = [p.strip() for p in self.persone.get("1.0", "end").splitlines() if p.strip()]
        except ErroreUtente as e:
            messagebox.showerror("Impostazioni", str(e), parent=self.w)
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
            messagebox.showerror("Impostazioni", f"Non salvato: {str(e).replace('in config.json ', '')}", parent=self.w)
            return
        self.w.destroy()
        self.padre.scrivi("Impostazioni salvate.\n", "ok")
        self.padre.aggiorna_info()


def avvia():
    root = tk.Tk()
    Finestra(root)
    root.mainloop()


if __name__ == "__main__":
    avvia()
