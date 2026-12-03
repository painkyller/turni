"""TURNI - programma principale.

Doppio clic su Turni.exe: si apre la finestra del programma (gui.py).
Oppure da riga di comando:
  Turni.exe richieste | calcola [--apri] | importa <file.xlsm> | mese <numero o 2027-01> [--apri]
"""
import os
import shutil
import sys
import warnings
from datetime import datetime

# avvisi per i programmatori delle librerie (es. "funzione deprecata"): non servono a chi usa il programma
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

from calendario import MESI, MESI_BREVI, Calendario, nome_foglio
from excel import (importa_vecchio_file, leggi_mesi_precedenti, leggi_richieste, mesi_calcolati,
                   richieste_fuori_periodo, salva_mese, scrivi_richieste, scrivi_turni)
from mansioni import assegna_mansioni
from regole import DESIDERI, ErroreUtente, carica_config
from verifica import desideri_accontentati, pareggio, spiega_scoperto, verifica, verifica_mansioni


def cartella_dati():
    """config.json e i file Excel stanno accanto a Turni.exe (o sopra la cartella 'sorgenti')."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    qui = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(qui) if os.path.basename(qui).lower() == "sorgenti" else qui


CARTELLA = cartella_dati()


def percorso(nome):
    return nome if os.path.isabs(nome) else os.path.join(CARTELLA, nome)


def prepara():
    cfg = carica_config(CARTELLA)
    cal = Calendario(cfg["_inizio"], cfg["_fine"], cfg["_chiusi"], cfg["_feste_extra"], cfg["_giorni_notte"])
    return cfg, cal


def _salva_richieste(cfg, cal, fissi):
    file_r = percorso(cfg["file_richieste"])
    fuori = richieste_fuori_periodo(file_r, cal)
    if fuori:
        copia = file_r[:-5] + f"_backup_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        shutil.copy2(file_r, copia)
        print(f"  Attenzione: {fuori} richieste sono fuori dal periodo: le trovi in {os.path.basename(copia)}")
    try:
        scrivi_richieste(file_r, cal, cfg["persone"], cfg["gruppo_A"], fissi)
    except PermissionError:
        raise ErroreUtente(f"{os.path.basename(file_r)} e aperto in Excel: chiudilo e riprova")
    return file_r


def comando_richieste():
    cfg, cal = prepara()
    file_r = percorso(cfg["file_richieste"])
    fissi, avvisi = leggi_richieste(file_r, cal, cfg["persone"])
    _salva_richieste(cfg, cal, fissi)
    print(f"Richieste pronte: {file_r}  ({len(fissi)} richieste gia scritte mantenute)")
    for a in avvisi:
        print("  Attenzione:", a)


def comando_importa(file_vecchio):
    cfg, cal = prepara()
    file_vecchio = file_vecchio.strip().strip('"')
    if not os.path.isfile(file_vecchio):
        raise ErroreUtente(f"il file \"{file_vecchio}\" non esiste")
    file_r = percorso(cfg["file_richieste"])
    fissi, _ = leggi_richieste(file_r, cal, cfg["persone"])
    nuovi = importa_vecchio_file(file_vecchio, cal, cfg["persone"])
    fissi.update(nuovi)
    _salva_richieste(cfg, cal, fissi)
    print(f"Importate {len(nuovi)} celle (assenze e turni in grassetto) in {file_r}")


def comando_calcola(apri=False):
    from motore import calcola     # OR-Tools si carica solo qui: la finestra si apre prima
    cfg, cal = prepara()
    persone = cfg["persone"]
    file_r = percorso(cfg["file_richieste"])
    if not os.path.exists(file_r):
        _salva_richieste(cfg, cal, {})
    richieste, avvisi_rich = leggi_richieste(file_r, cal, persone)
    # regola 17: i desideri (M?, P?, S?, MP?, R?) sono "se possibile", gli altri codici sono obbligatori
    desideri = {k: c for k, c in richieste.items() if c in DESIDERI}
    fissi = {k: c for k, c in richieste.items() if c not in DESIDERI}
    for a in avvisi_rich:
        print("  Attenzione:", a)
    contesto = {}
    if cfg["file_mesi_precedenti"]:
        f_prec = percorso(cfg["file_mesi_precedenti"])
        if not os.path.isfile(f_prec):
            raise ErroreUtente(f"il file dei mesi precedenti \"{cfg['file_mesi_precedenti']}\" non esiste")
        contesto = leggi_mesi_precedenti(f_prec, cal.giorni[0].data, persone)
    print(f"Periodo {cfg['inizio']} - {cfg['fine']}: {len(cal.mesi)} mesi, {len(persone)} persone, "
          f"{len(fissi)} richieste e {len(desideri)} \"se possibile\". Calcolo in corso, un mese alla volta (circa "
          f"{len(cal.mesi) * cfg['secondi_per_mese'] * 3 // 120 + 1} minuti)...")
    griglia, info = calcola(cal, cfg, fissi, contesto, desideri=desideri)
    if griglia is None:
        if info.get("conflitto"):
            elenco = "; ".join(f"{d:%d/%m} {p} {c}" for p, d, c in info["conflitto"])
            raise ErroreUtente(f"{info['errore']}: queste richieste insieme vanno contro le regole: {elenco}. "
                               "Cambiane almeno una in Richieste.xlsx e ricalcola")
        raise ErroreUtente(info["errore"] + ": controlla le richieste di quel mese")
    problemi, rosse, numeri = verifica(cal, cfg, griglia, fissi, contesto)
    mansioni, avvisi_mansioni = assegna_mansioni(cal, cfg["gruppo_A"], griglia)
    problemi_m, rosse_m = verifica_mansioni(cal, cfg, griglia, mansioni)     # regola 16, controllo da zero
    problemi += problemi_m
    rosse |= rosse_m
    if info["mesi_non_ottimi"]:
        qualita = (f"buona: in {len(info['mesi_non_ottimi'])} mesi su {len(cal.mesi)} il tempo e finito prima "
                   "di dimostrare che sia la migliore (con piu \"secondi_per_mese\" puo migliorare un po')")
    else:
        qualita = "ottima: per ogni mese e dimostrata la migliore possibile"
    avvisi = [f"Calcolato il {datetime.now():%d/%m/%Y %H:%M} in {info['tempo']} secondi. Soluzione {qualita}.", ""]
    avvisi += [f"Richieste: {a}" for a in avvisi_rich]
    # turni scoperti (o in piu), con la spiegazione del perche
    for d, nome, n in info["scoperti"]:
        perche = spiega_scoperto(cal, cfg, griglia, fissi, cal.indice[d], nome)
        if nome.endswith("in piu"):
            avvisi.append(f"{d:%d/%m/%Y}: {n} {nome} del dovuto. Perche: {perche}")
        else:
            avvisi.append(f"{d:%d/%m/%Y}: mancano {n} {nome}. Perche: {perche}")
    avvisi += [f"{p}: {n} notti in meno in {nome_foglio(m)} (assenze o richieste in contrasto)"
               for p, m, n in info["notti_mancanti"]]
    avvisi += [f"{p}: {n} lunghe in meno in {nome_foglio(m)} (assenze o richieste in contrasto)"
               for p, m, n in info["lunghe_mancanti"]]
    avvisi += [f"Mansioni: {a}" for a in avvisi_mansioni]
    # regola 17: richieste "se possibile"
    si = validi = 0
    if desideri:
        si, no, impossibili = desideri_accontentati(cal, cfg, griglia, desideri)
        validi = si + len(no)
        avvisi.append(f"Richieste \"se possibile\": accontentate {si} su {validi}"
                      + (" (tutte)." if not no else ". Non accontentate (andavano contro altre regole):"))
        avvisi += ["   " + t for t in no]
        avvisi += [f"   Ignorata: {t}" for t in impossibili]
    if problemi:
        avvisi.append(f"REGOLE NON RISPETTATE ({len(problemi)}), celle in rosso scuro con scritta gialla:")
        avvisi += ["   " + t for t in problemi]
    else:
        avvisi.append("Tutte le regole sono rispettate (anche le mansioni della regola 16).")
    # regola 10: pareggio di ore e notti, contato come nel calcolo (assenza = una mattina)
    avvisi += ["", "Pareggio (regola 10) - ogni assenza conta come una mattina, come nel calcolo:"]
    for anno, gruppo, h, n in pareggio(cal, cfg, griglia):
        if len(h) < 2:
            continue
        for nome, v, unita in (("ore", h, " ore"), ("notti", n, "")):
            alto, basso = max(v.values()), min(v.values())
            if alto == basso:
                avvisi.append(f"   {anno} gruppo {gruppo}, {nome}: tutti uguali ({alto:g}{unita})")
                continue
            chi_alto = ", ".join(persone[p] for p in v if v[p] == alto)
            chi_basso = ", ".join(persone[p] for p in v if v[p] == basso)
            avvisi.append(f"   {anno} gruppo {gruppo}, {nome}: differenza {alto - basso:g}{unita} "
                          f"(di piu {chi_alto}: {alto:g}; di meno {chi_basso}: {basso:g})")
    nA = cfg["gruppo_A"]
    for anno in sorted({m[0] for m in cal.mesi}):
        giorni = [i for i, g in enumerate(cal.giorni) if g.data.year == anno]
        for c in ("BLU", "VERDE", "ARANCIONE"):
            v = {p: sum(mansioni.get((p, i)) == c for i in giorni) for p in range(nA)}
            v = {p: x for p, x in v.items() if not any(griglia.get((p, i)) in ("F", "104", "VMI") for i in giorni)}
            if len(v) > 1:
                avvisi.append(f"   {anno} mansione {c.lower()} (gruppo A senza assenze): da {min(v.values())} "
                              f"a {max(v.values())} volte a persona")
    avvisi += ["", "Mese        riposi gruppo A   M/P gruppo B   notti gruppo B   lunghe gruppo B"]
    for mese, s in numeri.items():
        avvisi.append(f"{nome_foglio(mese):<12}{s['riposi_A']:>10}{s['MP_B']:>17}{s['notti_B']:>15}{s['lunghe_B']:>17}")
    file_t = percorso(cfg["file_turni"])
    if os.path.exists(file_t):                  # il risultato di prima resta in Turni_precedente.xlsx
        precedente = file_t[:-5] + "_precedente.xlsx"
        try:
            shutil.copy2(file_t, precedente)
        except OSError:
            print(f"  Attenzione: non riesco a salvare la copia {os.path.basename(precedente)} "
                  "(e aperta in Excel?): il calcolo di prima viene sostituito.")
    try:
        scrivi_turni(file_t, cal, cfg, griglia, fissi, rosse, avvisi, mansioni)
    except PermissionError:
        file_t = file_t[:-5] + f"_{datetime.now():%H%M%S}.xlsx"
        scrivi_turni(file_t, cal, cfg, griglia, fissi, rosse, avvisi, mansioni)
        print(f"  {cfg['file_turni']} era aperto in Excel: il risultato e in {os.path.basename(file_t)}")
    print(f"\nFatto: {file_t}")
    print(f"Soluzione {qualita.split(':')[0]}. Regole non rispettate: {len(problemi)}. "
          f"Riposi del gruppo A: {sum(s['riposi_A'] for s in numeri.values())}.")
    if desideri:
        print(f"Richieste \"se possibile\" accontentate: {si} su {validi} (dettagli nel foglio Avvisi).")
    if problemi:
        print("Guarda il foglio Avvisi: le celle in rosso scuro con scritta gialla sono da controllare.")
    if apri:
        os.startfile(file_t)


def comando_salva_mese(scelta=None, apri=False):
    """Salva un mese di Turni.xlsx in Mesi\\Turni <Mese> <anno>.xlsx.
    scelta: numero dell'elenco o mese scritto come '2027-01'; se manca lo chiede."""
    cfg = carica_config(CARTELLA)
    file_t = percorso(cfg["file_turni"])
    if not os.path.exists(file_t):
        raise ErroreUtente(f"{cfg['file_turni']} non esiste ancora: prima calcola i turni")
    mesi = mesi_calcolati(file_t)
    if not mesi:
        raise ErroreUtente(f"in {cfg['file_turni']} non ci sono mesi calcolati")
    if scelta is None:
        print("\nMesi calcolati:")
        for k, nome in enumerate(mesi, 1):
            print(f"  {k:>2}  {nome}")
        scelta = input("Numero del mese da salvare (Invio = annulla): ").replace("﻿", "").strip()
        if not scelta:
            return None
    foglio = None
    if scelta.isdigit() and 1 <= int(scelta) <= len(mesi):
        foglio = mesi[int(scelta) - 1]
    elif "-" in scelta:
        try:
            a, m = (int(v) for v in scelta.split("-"))
            foglio = f"{MESI_BREVI[m - 1]} {a}"
        except (ValueError, IndexError):
            foglio = None
    if foglio not in mesi:
        raise ErroreUtente(f"il mese \"{scelta}\" non c'e in {cfg['file_turni']}")
    breve, anno = foglio.split()
    cartella = percorso("Mesi")
    os.makedirs(cartella, exist_ok=True)
    file_mese = os.path.join(cartella, f"Turni {MESI[MESI_BREVI.index(breve)]} {anno}.xlsx")
    try:
        salva_mese(file_t, foglio, file_mese)
    except PermissionError:
        file_mese = file_mese[:-5] + f" ({datetime.now():%H%M%S}).xlsx"
        salva_mese(file_t, foglio, file_mese)
        print("  Il file del mese era aperto in Excel: salvato con un altro nome.")
    print(f"Salvato: {file_mese}")
    if apri:
        os.startfile(file_mese)
    return file_mese


def _apri(nome):
    f = percorso(nome)
    if not os.path.exists(f):
        print(f"  {nome} non esiste ancora.")
        return
    os.startfile(f)


def _errore_imprevisto():
    """Errore non previsto: lo scrive in errori.log senza chiudere il programma."""
    import traceback
    with open(percorso("errori.log"), "a", encoding="utf-8") as f:
        f.write(f"\n===== {datetime.now():%d/%m/%Y %H:%M:%S} =====\n{traceback.format_exc()}")
    print("\n  ERRORE IMPREVISTO: i dettagli sono in errori.log (mandalo a chi segue il programma).")


def main(argv):
    comando = argv[1].lower() if len(argv) > 1 else ""
    try:
        if comando == "":
            import gui
            gui.avvia()
        elif comando == "richieste":
            comando_richieste()
        elif comando == "calcola":
            comando_calcola(apri="--apri" in argv)
        elif comando == "importa" and len(argv) > 2:
            comando_importa(argv[2])
        elif comando == "mese" and len(argv) > 2:
            comando_salva_mese(argv[2], apri="--apri" in argv)
        else:
            print(__doc__)
            return 1
        return 0
    except ErroreUtente as e:
        print(f"\nERRORE: {e}")
        return 1
    except PermissionError as e:
        print(f"\nERRORE: un file e aperto in Excel, chiudilo e riprova ({e.filename})")
        return 1
    except Exception:
        _errore_imprevisto()
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
