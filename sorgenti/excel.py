"""File Excel: Richieste.xlsx (in entrata), Turni.xlsx (risultato), importazione, mesi precedenti."""
import os
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from calendario import MESI, nome_foglio
from regole import ASSENZE, CODICI, DESIDERI, NOMI_SOTTOGRUPPI, TURNI, VECCHI_CODICI, squadre_A

VALIDI = CODICI + DESIDERI       # codici ammessi in Richieste.xlsx

PRIMA_RIGA = 5            # riga del primo giorno
PRIMA_COL = 3             # colonna C = prima persona
RIGA_TOTALI = 38          # sotto i 31 giorni

DESCRIZIONE = {"M": "Mattina", "P": "Pomeriggio", "S": "Notte", "MP": "Lunga (mattina + pomeriggio)",
               "F": "Ferie", "104": "Permesso legge 104", "VMI": "Visita medica"}
BIANCO = "FFFFFF"         # le celle dei turni sono bianche; rosse solo domeniche, chiusi ed errori
BLU, BLU_2, GRIGIO = "1F3864", "2E75B6", "595959"    # gruppo A-1, gruppo A-2, gruppo B
ROSSO, ROSSO_T, ROSSO_SCRITTA = "FF3B3B", "9C0006", "FFFFFF"   # domeniche, chiusi, festivi
ERRORE, ERRORE_T = "C00000", "FFFF00"   # regola non rispettata: rosso scuro, scritta gialla
ROSA, ROSA_T = "FFC7CE", "9C0006"        # conteggio da controllare
COLORE_MANSIONE = {"BLU": "5B9BD5", "VERDE": "70AD47", "ARANCIONE": "F4A140"}   # regola 16
TUTTE_MANSIONI = tuple(COLORE_MANSIONE) + ("LIBERA",)    # mansione libera = cella bianca
_linea = Side(style="thin", color="BFBFBF")
BORDO = Border(left=_linea, right=_linea, top=_linea, bottom=_linea)
CENTRO = Alignment(horizontal="center", vertical="center")


def _sfondo(colore):
    return PatternFill("solid", fgColor=colore)


def codice(valore):
    """Valore di una cella -> codice ('' se vuota). 104 scritto come numero vale '104'."""
    if valore is None:
        return ""
    if isinstance(valore, float) and valore.is_integer():
        valore = int(valore)
    c = str(valore).strip().upper()
    if c.endswith("?"):                     # desiderio: "m ?" -> "M?"
        c = c.replace(" ", "")
    return VECCHI_CODICI.get(c, c)          # N, L, V delle versioni precedenti -> S, MP, VMI


def _cella(c):
    return 104 if c == "104" else c


def _data(v):
    if isinstance(v, datetime):
        return v.date()
    return v if isinstance(v, date) else None


def _salva(wb, percorso):
    """Salva prima in un file a parte e poi lo mette al posto giusto: se il programma si chiude
    a meta salvataggio, il file vecchio resta intatto."""
    tmp = percorso[:-5] + "_in_salvataggio.xlsx"
    try:
        wb.save(tmp)
        os.replace(tmp, percorso)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


COLONNE_SERVIZIO = {"FESTIVITÀ", "FESTIVITA", "MATTINE", "POMERIGGI", "NOTTI", "LEGENDA"}


def _colonne(ws, persone):
    """Colonna di ogni persona nel foglio, cercata per NOME nella riga 4: cosi le richieste restano
    alla persona giusta anche se l'ordine delle persone cambia. Se il nome non c'e (persona
    rinominata) si usa la stessa posizione, ma solo se quella colonna non e di un'altra persona.
    -> ([colonna o None per ogni persona], [persone trovate per posizione], [persone non trovate])"""
    nomi = [codice(n) for n in persone]
    intest = [codice(ws.cell(4, c).value) for c in range(PRIMA_COL, max(ws.max_column, PRIMA_COL + len(persone)) + 1)]
    colonne, per_posizione, mancanti = [], [], []
    senza_nomi = not any(h in nomi for h in intest)       # foglio senza nomi: valgono le posizioni
    for p, n in enumerate(nomi):
        if n in intest:
            colonne.append(PRIMA_COL + intest.index(n))
        elif intest[p] in COLONNE_SERVIZIO:
            colonne.append(None)
            mancanti.append(persone[p])
        elif senza_nomi or (intest[p] and intest[p] not in nomi):
            colonne.append(PRIMA_COL + p)
            if intest[p]:
                per_posizione.append(persone[p])
        else:
            colonne.append(None)
            mancanti.append(persone[p])
    return colonne, per_posizione, mancanti


def _intestazione(ws, titolo, nota, persone, nA, extra):
    ws["A1"] = titolo
    ws["A1"].font = Font(bold=True, size=14, color=BLU)
    ws["A2"] = nota
    ws["A2"].font = Font(italic=True, size=9)
    nP = len(persone)
    gruppi = [(PRIMA_COL + sq[0], len(sq), f"Gruppo {NOMI_SOTTOGRUPPI[k]} (persone {sq[0] + 1}-{sq[-1] + 1})", colore)
              for k, (sq, colore) in enumerate(zip(squadre_A(nA), (BLU, BLU_2))) if sq]
    gruppi.append((PRIMA_COL + nA, nP - nA, f"Gruppo B (persone {nA + 1}-{nP})", GRIGIO))
    for col0, n, testo, colore in gruppi:
        if n <= 0:
            continue
        ws.cell(3, col0, testo)
        if n > 1:
            ws.merge_cells(start_row=3, start_column=col0, end_row=3, end_column=col0 + n - 1)
        c = ws.cell(3, col0)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), _sfondo(colore), CENTRO
    for k, t in enumerate(["Data", "Giorno"] + persone + extra):
        c = ws.cell(4, 1 + k, t)
        c.font, c.fill, c.border = Font(bold=True, color="FFFFFF"), _sfondo(BLU), BORDO
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[4].height = 30
    ws.column_dimensions["A"].width = 11
    ws.column_dimensions["B"].width = 7
    for k in range(nP + len(extra)):
        ws.column_dimensions[get_column_letter(PRIMA_COL + k)].width = 10
    ws.freeze_panes = "C5"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def _riga_giorno(ws, r, g, col_festa):
    ws.cell(r, 1, g.data).number_format = "dd/mm/yyyy"
    ws.cell(r, 2, g.nome)
    if not g.lavorativo or g.festa:
        for col in (1, 2):
            ws.cell(r, col).fill = _sfondo(ROSSO)
            ws.cell(r, col).font = Font(color=ROSSO_SCRITTA, bold=True)
    testo = ("CHIUSO " if g.chiuso else "") + g.festa
    if testo:
        ws.cell(r, col_festa, testo).font = Font(color=ROSSO_T, size=9, bold=True)


# ======================== RICHIESTE ========================
def leggi_richieste(percorso, cal, persone):
    """-> ({(p, i): codice}, [avvisi]). Contiene anche i desideri (M?, P?, S?, MP?, R?):
    li separa chi calcola, cosi riscrivendo il file non si perdono."""
    fissi, avvisi = {}, []
    if not os.path.exists(percorso):
        return fissi, avvisi
    wb = load_workbook(percorso, data_only=True)
    per_posizione, mancanti = set(), set()
    for ws in wb.worksheets:
        colonne, pos, manca = _colonne(ws, persone)
        usato = False
        for r in range(PRIMA_RIGA, PRIMA_RIGA + 31):
            d = _data(ws.cell(r, 1).value)
            if d not in cal.indice:
                continue
            usato = True
            for p, nome in enumerate(persone):
                if colonne[p] is None:
                    continue
                c = codice(ws.cell(r, colonne[p]).value)
                if not c:
                    continue
                if c not in VALIDI:
                    avvisi.append(f"{d:%d/%m/%Y} {nome}: '{c}' non e un codice valido (M, P, S, MP, F, 104, VMI "
                                  "oppure M?, P?, S?, MP?, R? se possibile): ignorato")
                    continue
                fissi[p, cal.indice[d]] = c
        if usato:
            per_posizione.update(pos)
            mancanti.update(manca)
    if per_posizione:
        avvisi.append(f"In Richieste.xlsx non trovo per nome {', '.join(sorted(per_posizione))}: uso la colonna nella "
                      "stessa posizione. Usa 'Prepara richieste' per aggiornare i nomi.")
    if mancanti:
        avvisi.append(f"In Richieste.xlsx non c'e la colonna di {', '.join(sorted(mancanti))}: per ora nessuna "
                      "richiesta. Usa 'Prepara richieste' per aggiungerla.")
    return fissi, avvisi


def richieste_fuori_periodo(percorso, cal):
    if not os.path.exists(percorso):
        return 0
    n = 0
    for ws in load_workbook(percorso, data_only=True).worksheets:
        for r in range(PRIMA_RIGA, PRIMA_RIGA + 31):
            d = _data(ws.cell(r, 1).value)
            if d is not None and d not in cal.indice:
                n += sum(codice(ws.cell(r, c).value) in VALIDI for c in range(PRIMA_COL, ws.max_column + 1))
    return n


def scrivi_richieste(percorso, cal, persone, nA, fissi):
    wb = Workbook()
    wb.remove(wb.active)
    nP = len(persone)
    for mese in cal.mesi:
        ws = wb.create_sheet(nome_foglio(mese))
        _intestazione(ws, f"Richieste - {MESI[mese[1] - 1]} {mese[0]}",
                      "Scrivi SOLO quello che decidi tu: F ferie, 104 permesso, VMI visita medica, un turno fisso "
                      "M, P, S (notte), MP (lunga), oppure SE POSSIBILE M?, P?, S?, MP?, R? (riposo). "
                      "C'e il menu a tendina. Le celle vuote le riempie il programma.",
                      persone, nA, ["Festività"])
        tendina = DataValidation(type="list", formula1='"' + ",".join(VALIDI) + '"', allow_blank=True,
                                 showErrorMessage=False)
        ws.add_data_validation(tendina)
        for k, i in enumerate(cal.del_mese(mese)):
            g, r = cal.giorni[i], PRIMA_RIGA + k
            _riga_giorno(ws, r, g, PRIMA_COL + nP)
            for p in range(nP):
                c = ws.cell(r, PRIMA_COL + p, _cella(fissi.get((p, i), "")) or None)
                c.alignment, c.border = CENTRO, BORDO
                if not g.lavorativo:
                    c.fill = _sfondo(ROSSO)
                elif fissi.get((p, i), "") in DESIDERI:          # "se possibile": in corsivo
                    c.font = Font(italic=True, color="7F7F7F")
            tendina.add(f"{get_column_letter(PRIMA_COL)}{r}:{get_column_letter(PRIMA_COL + nP - 1)}{r}")
    _salva(wb, percorso)


# ======================== MESI PRECEDENTI E IMPORTAZIONE ========================
def _fogli_turni(percorso):
    wb = load_workbook(percorso, data_only=True, keep_vba=False)
    for ws in wb.worksheets:
        if codice(ws.cell(4, 1).value) == "DATA" and ws.title != "Modello":
            yield ws


def leggi_mesi_precedenti(percorso, primo_giorno, persone):
    """Ultimi 14 giorni prima del periodo da un Turni.xlsx (o dal vecchio file con le macro).
    -> {(p, delta): codice} con delta = 1 per il giorno prima."""
    risultato = {}
    for ws in _fogli_turni(percorso):
        colonne = _colonne(ws, persone)[0]
        for r in range(PRIMA_RIGA, PRIMA_RIGA + 31):
            d = _data(ws.cell(r, 1).value)
            if d is None or not 1 <= (primo_giorno - d).days <= 14:
                continue
            for p in range(len(persone)):
                if colonne[p] is None:
                    continue
                c = codice(ws.cell(r, colonne[p]).value)
                if c in CODICI:
                    risultato[p, (primo_giorno - d).days] = c
    return risultato


def importa_vecchio_file(percorso, cal, persone):
    """Dal vecchio file con le macro: assenze (F, 104, VMI) e turni in grassetto (scritti a mano)."""
    fissi = {}
    for ws in _fogli_turni(percorso):
        colonne = _colonne(ws, persone)[0]
        for r in range(PRIMA_RIGA, PRIMA_RIGA + 31):
            d = _data(ws.cell(r, 1).value)
            if d not in cal.indice:
                continue
            for p in range(len(persone)):
                if colonne[p] is None:
                    continue
                cella = ws.cell(r, colonne[p])
                c = codice(cella.value)
                if c in ASSENZE or (c in TURNI and cella.font is not None and cella.font.b):
                    fissi[p, cal.indice[d]] = c
    return fissi


# ======================== UN MESE IN UN FILE A PARTE ========================
def mesi_calcolati(file_turni):
    """Nomi dei fogli mese presenti in Turni.xlsx, in ordine (es. ['Dic 2026', 'Gen 2027', ...])."""
    wb = load_workbook(file_turni, read_only=True)
    return [n for n in wb.sheetnames if not n.startswith(("Riepilogo", "Avvisi"))]


def salva_mese(file_turni, foglio, file_mese):
    """Copia in un file nuovo solo il foglio del mese, con colori, conteggi e totali."""
    wb = load_workbook(file_turni)
    for nome in list(wb.sheetnames):
        if nome != foglio:
            del wb[nome]
    wb.active = 0
    wb[foglio].sheet_view.tabSelected = True
    _salva(wb, file_mese)


# ======================== TURNI CALCOLATI ========================
def scrivi_turni(percorso, cal, cfg, griglia, fissi, rosse, avvisi, mansioni=None):
    """mansioni: {(p, i): 'BLU' | 'VERDE' | 'ARANCIONE'} -> sfondo della cella del turno."""
    mansioni = mansioni or {}
    persone, nA = cfg["persone"], cfg["gruppo_A"]
    nP = len(persone)
    ore = cfg["ore"]
    lunghe = int(cfg["lunghe_al_mese_gruppo_A"])
    max_notti = int(cfg["max_notti_al_mese"])
    voluti = (cfg["mattine_al_giorno"], cfg["pomeriggi_al_giorno"], cfg["notti_al_giorno"])
    c_m, c_p, c_n, c_f = (PRIMA_COL + nP + k for k in range(4))
    wb = Workbook()
    wb.remove(wb.active)
    dati = {}
    for mese in cal.mesi:
        ws = wb.create_sheet(nome_foglio(mese))
        _intestazione(ws, f"Turni - {MESI[mese[1] - 1]} {mese[0]}",
                      "Calcolato dal programma: per cambiare qualcosa scrivilo in Richieste.xlsx e ricalcola. "
                      "Grassetto = richiesta scritta a mano. Cella vuota = non lavora.",
                      persone, nA, ["Mattine", "Pomeriggi", "Notti", "Festività"])
        idx = cal.del_mese(mese)
        for k, i in enumerate(idx):
            g, r = cal.giorni[i], PRIMA_RIGA + k
            _riga_giorno(ws, r, g, c_f)
            for p in range(nP):
                t = griglia.get((p, i), "")
                c = ws.cell(r, PRIMA_COL + p, _cella(t) or None)
                c.alignment, c.border = CENTRO, BORDO
                if (p, i) in rosse:
                    c.fill, c.font = _sfondo(ERRORE), Font(color=ERRORE_T, bold=True)
                elif not g.lavorativo:
                    c.fill = _sfondo(ROSSO)
                else:
                    c.fill = _sfondo(COLORE_MANSIONE.get(mansioni.get((p, i)), BIANCO))
                    c.font = Font(bold=(p, i) in fissi)
            col_tot = (c_m, c_p, c_n)
            if g.lavorativo:
                cod = [griglia.get((p, i), "") for p in range(nP)]
                for col, n, voluto in ((c_m, sum(s in ("M", "MP") for s in cod), voluti[0]),
                                       (c_p, sum(s in ("P", "MP") for s in cod), voluti[1]),
                                       (c_n, cod.count("S"), voluti[2] if g.notte else 0)):
                    c = ws.cell(r, col, n)
                    ok = n == voluto
                    c.alignment, c.border = CENTRO, BORDO
                    c.fill, c.font = _sfondo(BIANCO if ok else ROSA), Font(bold=True, color=None if ok else ROSA_T)
            else:
                for col in col_tot + (c_f,):
                    ws.cell(r, col).fill = _sfondo(ROSSO)
        # totali per persona
        etichette = ["Mattine (M)", "Pomeriggi (P)", "Notti (S)", "Lunghe (MP)", "Totale ore", "Assenze"]
        for k, e in enumerate(etichette):
            ws.cell(RIGA_TOTALI + k, 1, e).font = Font(bold=True)
        for p in range(nP):
            cod = [griglia.get((p, i), "") for i in idx]
            n = {s: cod.count(s) for s in TURNI}
            h = sum(n[s] * ore[s] for s in TURNI)
            ass = sum(c in ASSENZE for c in cod)
            # per il pareggio (regola 10) un'assenza in un giorno con turni vale una mattina, come nel calcolo
            credito = ore["M"] * sum(c in ASSENZE and cal.giorni[i].lavorativo for c, i in zip(cod, idx))
            dati[mese, p] = dict(n, ore=h, assenze=ass, credito=credito)
            for m in TUTTE_MANSIONI:
                dati[mese, p][m] = sum(mansioni.get((p, i)) == m for i in idx)
            for k, v in enumerate((n["M"], n["P"], n["S"], n["MP"], h, ass)):
                c = ws.cell(RIGA_TOTALI + k, PRIMA_COL + p, v)
                c.alignment, c.border = CENTRO, BORDO
                c.font = Font(bold=k == 4)
            ok_n = n["S"] <= max_notti and (p >= nA or n["S"] == max_notti or ass)
            ok_l = (n["MP"] == lunghe or (n["MP"] < lunghe and ass)) if p < nA else n["MP"] <= lunghe
            for k, ok in ((2, ok_n), (3, ok_l)):
                c = ws.cell(RIGA_TOTALI + k, PRIMA_COL + p)
                c.fill, c.font = _sfondo(BIANCO if ok else ROSA), Font(color=None if ok else ROSA_T)
        r0 = RIGA_TOTALI + len(etichette) + 1
        ws.cell(r0, 1, "Ore per turno").font = Font(bold=True)
        for k, s in enumerate(TURNI):
            ws.cell(r0 + 1 + k, 1, f"{s} ({DESCRIZIONE[s].split(' (')[0].lower()})")
            ws.cell(r0 + 1 + k, 2, ore[s])
        _legenda(ws, c_f + 2)
    _riepilogo(wb, cal, persone, nA, dati)
    _avvisi(wb, avvisi)
    _salva(wb, percorso)


def _legenda(ws, col):
    ws.cell(4, col, "Legenda").font = Font(bold=True)
    for k, s in enumerate(DESCRIZIONE):
        c = ws.cell(5 + k, col, _cella(s))
        c.font, c.alignment, c.border = Font(bold=True), CENTRO, BORDO
        ws.cell(5 + k, col + 1, DESCRIZIONE[s])
    for k, t in enumerate(["Righe rosse = domenica o giorno CHIUSO; data rossa = festività (si lavora).",
                           "Rosso scuro con scritta gialla = regola non rispettata (vedi foglio Avvisi).",
                           "Conteggi: rosa = da controllare."]):
        ws.cell(13 + k, col, t).font = Font(italic=True, size=9)
    ws.cell(17, col, "Mansioni (gruppo A, M e P)").font = Font(bold=True)
    for k, m in enumerate(TUTTE_MANSIONI):
        c = ws.cell(18 + k, col)
        c.fill, c.border = _sfondo(COLORE_MANSIONE.get(m, BIANCO)), BORDO
        ws.cell(18 + k, col + 1, f"Mansione {m.lower()}" + (" (M o P in bianco)" if m == "LIBERA" else ""))
    ws.column_dimensions[get_column_letter(col + 1)].width = 28


def _riepilogo(wb, cal, persone, nA, dati):
    nP = len(persone)
    for anno in sorted({m[0] for m in cal.mesi}):
        ws = wb.create_sheet(f"Riepilogo {anno}")
        ws["A1"] = f"Riepilogo {anno}"
        ws["A1"].font = Font(bold=True, size=14, color=BLU)
        for k, t in enumerate(["Mese"] + persone + ["Totale"]):
            c = ws.cell(3, 1 + k, t)
            c.font, c.fill = Font(bold=True, color="FFFFFF"), _sfondo(BLU)
            c.alignment = Alignment(horizontal="center", wrap_text=True)
        mesi = [m for m in cal.mesi if m[0] == anno]
        r, tot = 4, [0.0] * nP
        for mese in mesi:
            ws.cell(r, 1, nome_foglio(mese)).font = Font(bold=True)
            for p in range(nP):
                tot[p] += dati[mese, p]["ore"]
                ws.cell(r, 2 + p, dati[mese, p]["ore"])
            ws.cell(r, 2 + nP, sum(dati[mese, p]["ore"] for p in range(nP)))
            r += 1
        ws.cell(r, 1, "TOTALE ORE").font = Font(bold=True)
        for p in range(nP):
            c = ws.cell(r, 2 + p, tot[p])
            c.font, c.fill = Font(bold=True), _sfondo("DDEBF7")
        ws.cell(r, 2 + nP, sum(tot)).font = Font(bold=True)
        r += 2
        for chiave, titolo in (("M", "Mattine"), ("P", "Pomeriggi"), ("S", "Notti"), ("MP", "Lunghe"),
                               ("assenze", "Assenze (F, 104, VMI)")) + tuple(
                (m, f"Mansione {m.lower()}") for m in TUTTE_MANSIONI):
            c = ws.cell(r, 1, titolo)
            c.font = Font(bold=True)
            if chiave in COLORE_MANSIONE:
                c.fill = _sfondo(COLORE_MANSIONE[chiave])
            for p in range(nP if chiave not in TUTTE_MANSIONI else nA):
                ws.cell(r, 2 + p, sum(dati[m, p][chiave] for m in mesi))
            r += 1
        # ore per il pareggio: le ore fatte + una mattina per ogni assenza (come le conta il calcolo)
        par = [tot[p] + sum(dati[m, p]["credito"] for m in mesi) for p in range(nP)]
        c = ws.cell(r, 1, "Ore per il pareggio")
        c.font = Font(bold=True)
        for p in range(nP):
            c = ws.cell(r, 2 + p, par[p])
            c.font, c.fill = Font(bold=True), _sfondo("DDEBF7")
        r += 2
        for nome, gruppo in (("A", range(nA)), ("B", range(nA, nP))):
            if not gruppo:
                continue
            alto, basso = max(par[p] for p in gruppo), min(par[p] for p in gruppo)
            chi_alto = ", ".join(persone[p] for p in gruppo if par[p] == alto)
            chi_basso = ", ".join(persone[p] for p in gruppo if par[p] == basso)
            ws.cell(r, 1, f"Differenza di ore nel gruppo {nome}: {alto - basso:g}   "
                          f"(di piu {chi_alto}: {alto:g}; di meno {chi_basso}: {basso:g})").font = Font(bold=True)
            r += 1
        ws.cell(r, 1, "Le assenze non si recuperano: nelle \"Ore per il pareggio\" ogni assenza conta come una "
                      "mattina, cosi chi e stato assente non viene caricato di turni dopo.").font = Font(italic=True, size=9)
        ws.column_dimensions["A"].width = 22
        for k in range(nP + 1):
            ws.column_dimensions[get_column_letter(2 + k)].width = 10


def _avvisi(wb, avvisi):
    ws = wb.create_sheet("Avvisi")
    ws["A1"] = "Avvisi del calcolo"
    ws["A1"].font = Font(bold=True, size=14, color=BLU)
    for k, t in enumerate(avvisi):
        ws.cell(3 + k, 1, t)
    ws.column_dimensions["A"].width = 130
