"""TURNI - programma principale.

Doppio clic su Turni.exe: si apre la finestra del programma (gui.py).
Oppure da riga di comando:
  Turni.exe richieste | calendari | calcola [--apri] [--da-zero] [--mese=2027-03 [--stabile]] | importa <file.xlsm> | mese <numero o 2027-01> [--apri]
(dal Prompt dei comandi meglio con  start /wait Turni.exe ...  così il prompt aspetta la fine)
"""
import json
import os
import shutil
import sys
import warnings
from datetime import datetime

# avvisi per i programmatori delle librerie (es. "funzione deprecata"): non servono a chi usa il programma
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

from calendario import MESI, MESI_BREVI, Calendario, nome_foglio
from excel_aperti import chiudi_in_excel
from excel import (importa_vecchio_file, leggi_griglia, leggi_mesi_precedenti, leggi_richieste, leggi_totali_anno,
                   mesi_calcolati, richieste_perse, riga_calcolo, salva_mese, scrivi_richieste, scrivi_turni)
import pazienti
from mansioni import assegna_mansioni
from regole import ASSENZE, DESIDERI, ErroreUtente, carica_config
from verifica import desideri_accontentati, pareggio, spiega_scoperto, verifica, verifica_mansioni


def _n(x):
    """148.5 -> '148,5' (numeri all'italiana nei messaggi)."""
    return f"{x:g}".replace(".", ",")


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
    pazienti.applica(cfg, cal, pazienti.leggi(percorso(pazienti.FILE)))     # infermieri che servono, giorno per giorno
    return cfg, cal


def _turni_calcolati(cfg, cal):
    """Turni di Turni.xlsx da mostrare in grigio in Richieste.xlsx ({} se non ci sono o non si leggono)."""
    file_t = percorso(cfg["file_turni"])
    if not os.path.exists(file_t):
        return {}
    try:
        return leggi_griglia(file_t, cal, cfg["persone"])[0]
    except Exception:
        return {}


def _salva_richieste(cfg, cal, fissi, calcolati=None):
    """calcolati: turni da mostrare in grigio; None = presi da Turni.xlsx"""
    file_r = percorso(cfg["file_richieste"])
    if calcolati is None:
        calcolati = _turni_calcolati(cfg, cal)
    fuori, tolte, nomi = richieste_perse(file_r, cal, cfg["persone"])
    if fuori or tolte:
        copia = file_r[:-5] + f"_backup_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        shutil.copy2(file_r, copia)
        if fuori:
            print(f"  Attenzione: {fuori} richieste sono fuori dal periodo: le trovi in {os.path.basename(copia)}")
        if tolte:
            print(f"  Attenzione: {tolte} richieste di persone non più nell'elenco ({', '.join(nomi)}): "
                  f"le trovi in {os.path.basename(copia)}")
    try:
        scrivi_richieste(file_r, cal, cfg["persone"], cfg["gruppo_A"], fissi, calcolati)
    except PermissionError:
        raise ErroreUtente(f"{os.path.basename(file_r)} è aperto in Excel: chiudilo e riprova")
    return file_r


def comando_richieste():
    cfg, cal = prepara()
    file_r = percorso(cfg["file_richieste"])
    fissi, avvisi = leggi_richieste(file_r, cal, cfg["persone"])
    _salva_richieste(cfg, cal, fissi)
    print(f"Richieste pronte: {file_r}  ({len(fissi)} richieste già scritte mantenute)")
    for a in avvisi:
        print("  Attenzione:", a)


def aggiorna_promemoria():
    """Prima di aprire Richieste.xlsx dal programma: rimette in grigio i turni calcolati (e aggiorna periodo e
    persone, come "Prepara"). Se il file è già aperto in Excel lo lascia com'è."""
    cfg, cal = prepara()
    file_r = percorso(cfg["file_richieste"])
    try:
        _chiusi_in_excel(file_r, chiudi=False)
    except ErroreUtente:
        return
    fissi, _ = leggi_richieste(file_r, cal, cfg["persone"])
    _salva_richieste(cfg, cal, fissi)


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


def _mesi_prima(cfg, cal):
    """Dal "File dell'anno prima": ultimi 14 giorni prima del periodo e totali dello stesso anno.
    -> (contesto {(p, delta): codice}, iniziali {p: totali})"""
    contesto, iniziali = {}, {}
    if cfg["file_mesi_precedenti"]:
        primo_giorno = cal.giorni[0].data
        f_prec = percorso(cfg["file_mesi_precedenti"])
        if not os.path.isfile(f_prec):
            raise ErroreUtente(f"il file dei mesi precedenti \"{cfg['file_mesi_precedenti']}\" non esiste")
        contesto = leggi_mesi_precedenti(f_prec, primo_giorno, cfg["persone"])
        if primo_giorno.month != 1:          # regola 10: il pareggio conta anche i mesi prima del periodo
            iniziali = leggi_totali_anno(f_prec, primo_giorno, cfg["persone"], cfg["_chiusi"])
    return contesto, iniziali


def controlla(cal, cfg, griglia, fissi, contesto):
    """Controllo di tutte le regole e delle mansioni (regola 16) sulla griglia.
    -> (problemi, celle_rosse, numeri per mese, mansioni, avvisi delle mansioni)"""
    problemi, rosse, numeri = verifica(cal, cfg, griglia, fissi, contesto)
    mansioni, avvisi_mansioni = assegna_mansioni(cal, cfg["gruppo_A"], griglia)
    problemi_m, rosse_m = verifica_mansioni(cal, cfg, griglia, mansioni)     # regola 16, controllo da zero
    return problemi + problemi_m, rosse | rosse_m, numeri, mansioni, avvisi_mansioni


def _avvisi_finali(cal, cfg, griglia, desideri, iniziali, problemi, mansioni, numeri):
    """Righe del foglio Avvisi uguali per il calcolo e per le modifiche a mano: desideri, regole non
    rispettate, pareggio, mansioni e numeri dei mesi. -> (righe, desideri accontentati, desideri validi)"""
    persone = cfg["persone"]
    avvisi = []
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
    for anno, gruppo, h, n in pareggio(cal, cfg, griglia, iniziali):
        if len(h) < 2:
            continue
        for nome, v, unita in (("ore", h, " ore"), ("notti", n, "")):
            alto, basso = max(v.values()), min(v.values())
            if alto == basso:
                avvisi.append(f"   {anno} gruppo {gruppo}, {nome}: tutti uguali ({_n(alto)}{unita})")
                continue
            chi_alto = ", ".join(persone[p] for p in v if v[p] == alto)
            chi_basso = ", ".join(persone[p] for p in v if v[p] == basso)
            avvisi.append(f"   {anno} gruppo {gruppo}, {nome}: differenza {_n(alto - basso)}{unita} "
                          f"(di più {chi_alto}: {_n(alto)}; di meno {chi_basso}: {_n(basso)})")
    nA = cfg["gruppo_A"]
    for anno in sorted({m[0] for m in cal.mesi}):
        giorni = [i for i, g in enumerate(cal.giorni) if g.data.year == anno]
        for c in ("BLU", "VERDE", "ARANCIONE"):
            v = {p: sum(mansioni.get((p, i)) == c for i in giorni) for p in range(nA)}
            v = {p: x for p, x in v.items() if not any(griglia.get((p, i)) in ASSENZE for i in giorni)}
            if len(v) > 1:
                avvisi.append(f"   {anno} mansione {c.lower()} (gruppo A senza assenze): da {min(v.values())} "
                              f"a {max(v.values())} volte a persona")
    avvisi += ["", "Mese        riposi gruppo A   M/P gruppo B   notti gruppo B   lunghe gruppo B"]
    for mese, s in numeri.items():
        avvisi.append(f"{nome_foglio(mese):<12}{s['riposi_A']:>10}{s['MP_B']:>17}{s['notti_B']:>15}{s['lunghe_B']:>17}")
    return avvisi, si, validi


def _scrivi_turni_con_copia(file_t, cal, cfg, griglia, fissi, rosse, avvisi, mansioni, iniziali):
    """Il risultato di prima resta in Turni_precedente.xlsx; se Turni.xlsx è aperto in Excel
    si salva con un altro nome. -> file scritto"""
    if os.path.exists(file_t):
        precedente = file_t[:-5] + "_precedente.xlsx"
        chiudi_in_excel(file_t, precedente)
        try:
            shutil.copy2(file_t, precedente)
        except OSError:
            print(f"  Attenzione: non riesco a salvare la copia {os.path.basename(precedente)} "
                  "(è aperta in Excel?): il calcolo di prima viene sostituito.")
    try:
        scrivi_turni(file_t, cal, cfg, griglia, fissi, rosse, avvisi, mansioni, iniziali)
    except PermissionError:
        nome = os.path.basename(file_t)
        file_t = file_t[:-5] + f"_{datetime.now():%H%M%S}.xlsx"
        scrivi_turni(file_t, cal, cfg, griglia, fissi, rosse, avvisi, mansioni, iniziali)
        print(f"  {nome} era aperto in Excel: il risultato e in {os.path.basename(file_t)}")
    return file_t


# ======================== MODIFICA A MANO DEI TURNI CALCOLATI ========================
def carica_modifica():
    """Tutto quello che serve alla finestra "Modifica i turni a mano"."""
    cfg, cal = prepara()
    persone = cfg["persone"]
    file_t = percorso(cfg["file_turni"])
    if not os.path.exists(file_t):
        raise ErroreUtente(f"{cfg['file_turni']} non esiste ancora: prima calcola i turni")
    griglia, mesi_mancanti, assenti = leggi_griglia(file_t, cal, persone)
    if mesi_mancanti:
        raise ErroreUtente(f"in {cfg['file_turni']} mancano dei mesi del periodo ("
                           f"{', '.join(nome_foglio(m) for m in mesi_mancanti)}): ricalcola i turni")
    if assenti:
        raise ErroreUtente(f"in {cfg['file_turni']} non ci sono {', '.join(assenti)}: ricalcola i turni")
    richieste, _ = leggi_richieste(percorso(cfg["file_richieste"]), cal, persone)
    contesto, iniziali = _mesi_prima(cfg, cal)
    return {"cfg": cfg, "cal": cal, "griglia": griglia, "richieste": richieste,
            "contesto": contesto, "iniziali": iniziali, "file_turni": file_t}


def fissi_con_modifiche(richieste, modifiche):
    """Richieste di Richieste.xlsx con le modifiche a mano: una modifica e un turno (o assenza) fisso;
    una cella svuotata diventa "R?" (riposo se possibile); None = richiesta tolta. -> (fissi, desideri)"""
    tutte = dict(richieste)
    for k, c in modifiche.items():
        if c is None:                    # richiesta tolta: la cella resta com'e ma non e piu fissa
            tutte.pop(k, None)
        else:
            tutte[k] = c or "R?"
    fissi = {k: c for k, c in tutte.items() if c not in DESIDERI}
    desideri = {k: c for k, c in tutte.items() if c in DESIDERI}
    return fissi, desideri


def _chiusi_in_excel(*files, chiudi=True):
    """Prima di scrivere: i file aperti in Excel si salvano e si chiudono da soli
    (chiudi=False: si controlla soltanto)."""
    if chiudi:
        chiudi_in_excel(*files)
    for f in files:
        if os.path.exists(f):
            try:
                open(f, "r+b").close()
            except PermissionError:
                raise ErroreUtente(f"{os.path.basename(f)} è aperto in Excel: chiudilo e riprova")


def salva_modifiche(dati, griglia, modifiche, titolo=None, richieste=None):
    """Scrive i turni modificati in Turni.xlsx e le modifiche in Richieste.xlsx, così il prossimo calcolo
    le rispetta. modifiche: {(p, i): codice} ('' = cella svuotata).
    richieste: None = rilette da Richieste.xlsx. -> richieste aggiornate"""
    cfg, cal = dati["cfg"], dati["cal"]
    file_r = percorso(cfg["file_richieste"])
    _chiusi_in_excel(dati["file_turni"], file_r)
    if richieste is None:
        richieste, _ = leggi_richieste(file_r, cal, cfg["persone"])     # riletto: puo essere cambiato in Excel
    fissi, desideri = fissi_con_modifiche(richieste, modifiche)
    problemi, rosse, numeri, mansioni, avvisi_mansioni = controlla(cal, cfg, griglia, fissi, dati["contesto"])
    calcolo = riga_calcolo(dati["file_turni"])
    avvisi = [titolo or f"Modificato a mano nel programma il {datetime.now():%d/%m/%Y %H:%M} ({len(modifiche)} celle): "
                        "le modifiche sono anche in Richieste.xlsx, il prossimo calcolo le rispetta."]
    if calcolo:
        avvisi.append(f"Ultimo calcolo: {calcolo}")
    avvisi.append("")
    avvisi += [f"Mansioni: {a}" for a in avvisi_mansioni]
    avvisi += _avvisi_finali(cal, cfg, griglia, desideri, dati["iniziali"], problemi, mansioni, numeri)[0]
    file_t = _scrivi_turni_con_copia(dati["file_turni"], cal, cfg, griglia, fissi, rosse, avvisi, mansioni,
                                     dati["iniziali"])
    nuove = {**fissi, **desideri}
    _salva_richieste(cfg, cal, nuove, griglia)
    if modifiche:
        print(f"Salvate {len(modifiche)} modifiche a mano in {os.path.basename(file_t)} e in "
              f"{os.path.basename(file_r)}. Regole non rispettate: {len(problemi)}.")
        # i mesi modificati vanno anche nella cartella Mesi (come "Salva il mese e aprilo")
        for a, m in sorted({(cal.giorni[i].data.year, cal.giorni[i].data.month) for _, i in modifiche}):
            try:
                comando_salva_mese(f"{a}-{m:02d}")
            except (ErroreUtente, OSError) as e:
                print(f"  Nota: {MESI[m - 1]} {a} non salvato nella cartella Mesi ({e}).")
    return nuove


def cambia_persone(dati, griglia, persone, gruppo_A, titolo, rinomine=None):
    """Aggiunge, toglie o rinomina persone senza ricalcolare: config.json, Turni.xlsx (gli altri turni restano
    uguali, chi è nuovo ha la colonna vuota) e Richieste.xlsx (le richieste di chi è tolto vanno in
    Richieste_backup_....xlsx). rinomine: {nome vecchio: nome nuovo}, turni e richieste passano al nome nuovo.
    -> dati nuovi per la finestra (come carica_modifica)"""
    vecchie = dati["cfg"]["persone"]
    rinomine = {v.upper(): n for v, n in (rinomine or {}).items()}
    nome_ora = [rinomine.get(v.upper(), v).upper() for v in vecchie]
    file_r = percorso(dati["cfg"]["file_richieste"])
    _chiusi_in_excel(dati["file_turni"], file_r)
    richieste, _ = leggi_richieste(file_r, dati["cal"], vecchie)      # coi nomi di prima, poi spostate per nome
    file_c = percorso("config.json")
    with open(file_c, encoding="utf-8-sig") as f:
        testo = f.read()
    grezzo = json.loads(testo)
    grezzo["persone"], grezzo["gruppo_A"] = list(persone), int(gruppo_A)
    with open(file_c, "w", encoding="utf-8") as f:
        json.dump(grezzo, f, ensure_ascii=False, indent=2)
    try:
        cfg, cal = prepara()
        posto = {n.upper(): k for k, n in enumerate(cfg["persone"])}
        nuova = {(posto[nome_ora[p]], i): c for (p, i), c in griglia.items() if nome_ora[p] in posto}
        indice = {g.data: k for k, g in enumerate(cal.giorni)}
        sposta = {}
        for (p, i), c in richieste.items():
            d = dati["cal"].giorni[i].data
            if nome_ora[p] in posto and d in indice:
                sposta[posto[nome_ora[p]], indice[d]] = c
        contesto, iniziali = _mesi_prima(cfg, cal)
        nuovi = {"cfg": cfg, "cal": cal, "griglia": nuova, "richieste": {}, "contesto": contesto,
                 "iniziali": iniziali, "file_turni": dati["file_turni"]}
        nuovi["richieste"] = salva_modifiche(nuovi, nuova, {}, titolo, sposta)
    except BaseException:
        with open(file_c, "w", encoding="utf-8") as f:       # qualcosa e andato storto: persone come prima
            f.write(testo)
        raise
    print(titolo)
    return nuovi


FILE_MEMORIA = "Turni_memoria.json"   # mesi gia calcolati: si riprendono se nulla li cambia
MAX_MESI_IN_MEMORIA = 120


def _leggi_memoria():
    try:
        with open(percorso(FILE_MEMORIA), encoding="utf-8") as f:
            dati = json.load(f)
        return dati["mesi"] if dati.get("versione") == 1 else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}                        # niente memoria (o rovinata): si ricalcola tutto


def _salva_memoria(memoria, usate):
    """Prima i mesi di questo calcolo, poi i più recenti di prima, fino a MAX_MESI_IN_MEMORIA."""
    ordine = list(dict.fromkeys(list(usate) + list(reversed(memoria))))[:MAX_MESI_IN_MEMORIA]
    dati = {"versione": 1, "mesi": {k: memoria[k] for k in reversed(ordine) if k in memoria}}
    file = percorso(FILE_MEMORIA)
    tmp = file + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dati, f, separators=(",", ":"))
        os.replace(tmp, file)
    except OSError:
        print(f"  Attenzione: non riesco a salvare {FILE_MEMORIA}: il prossimo calcolo rifara tutti i mesi.")


def _leggi_mese(testo, cal):
    """'2027-03' (o '03/2027', '3') -> (2027, 3), uno dei mesi del periodo."""
    t = str(testo).strip().replace("/", "-")
    parti = [x for x in t.split("-") if x]
    try:
        if len(parti) == 2:
            a, m = (int(parti[0]), int(parti[1])) if len(parti[0]) == 4 else (int(parti[1]), int(parti[0]))
            cerca = [(a, m)]
        else:
            cerca = [x for x in cal.mesi if x[1] == int(parti[0])]
    except (ValueError, IndexError):
        cerca = []
    for x in cerca:
        if x in cal.mesi:
            return x
    raise ErroreUtente(f"il mese \"{testo}\" non è nel periodo (scrivilo come 2027-03)")


def comando_calcola(apri=False, da_zero=False, mese=None, stabile=False):
    """da_zero: True = ricalcola tutti i mesi, senza riprendere quelli uguali al calcolo precedente.
    mese: '2027-03' = ricalcola solo quel mese; gli altri restano come sono in Turni.xlsx.
    stabile: con mese, cambia il meno possibile i turni già fatti (assenze improvvise, sostituzioni)."""
    from motore import calcola     # OR-Tools si carica solo qui: la finestra si apre prima
    cfg, cal = prepara()
    persone = cfg["persone"]
    solo = esistente = None
    if mese is not None:
        solo = _leggi_mese(mese, cal)
        file_t = percorso(cfg["file_turni"])
        if not os.path.exists(file_t):
            raise ErroreUtente(f"{cfg['file_turni']} non esiste ancora: la prima volta calcola tutto il periodo")
        esistente, mesi_mancanti, assenti = leggi_griglia(file_t, cal, persone)
        if mesi_mancanti or assenti:
            raise ErroreUtente(f"{cfg['file_turni']} non ha tutti i mesi o tutte le persone del periodo: "
                               "calcola tutto il periodo")
    file_r = percorso(cfg["file_richieste"])
    if not os.path.exists(file_r):
        _salva_richieste(cfg, cal, {})
    chiudi_in_excel(file_r, percorso(cfg["file_turni"]))   # aperti in Excel: salvati (così vale quello scritto) e chiusi
    richieste, avvisi_rich = leggi_richieste(file_r, cal, persone)
    # regola 17: i desideri (M?, P?, S?, MP?, R?) sono "se possibile", gli altri codici sono obbligatori
    desideri = {k: c for k, c in richieste.items() if c in DESIDERI}
    fissi = {k: c for k, c in richieste.items() if c not in DESIDERI}
    for a in avvisi_rich:
        print("  Attenzione:", a)
    contesto, iniziali = _mesi_prima(cfg, cal)
    primo_giorno = cal.giorni[0].data
    avviso_pareggio = ""
    if primo_giorno.month != 1 and not iniziali:
        avviso_pareggio = (f"Il periodo parte da {MESI[primo_giorno.month - 1].lower()} e non ci sono i mesi prima "
                           f"del {primo_giorno.year} (\"File dell'anno prima\" nelle Impostazioni): il pareggio "
                           "di ore e notti del primo anno conta solo i mesi calcolati.")
        print("  Attenzione:", avviso_pareggio)
    if solo:
        print(f"Calcolo solo {nome_foglio(solo)} (circa {cfg['secondi_per_mese'] * 3 // 120 + 1} minuti): gli altri "
              f"mesi restano come sono in {cfg['file_turni']}.")
    else:
        print(f"Periodo {cfg['inizio']} - {cfg['fine']}: {len(cal.mesi)} mesi, {len(persone)} persone, "
              f"{len(fissi)} richieste e {len(desideri)} \"se possibile\". Calcolo in corso, un mese alla volta (circa "
              f"{len(cal.mesi) * cfg['secondi_per_mese'] * 3 // 120 + 1} minuti)...")
    memoria = {} if da_zero else _leggi_memoria()
    griglia, info = calcola(cal, cfg, fissi, contesto, desideri=desideri, iniziali=iniziali, memoria=memoria,
                            solo=solo, esistente=esistente, stabile=stabile)
    _salva_memoria(memoria, info["impronte"])
    if griglia is None:
        if info.get("conflitto"):
            elenco = "; ".join(f"{d:%d/%m} {p} {c}" for p, d, c in info["conflitto"])
            raise ErroreUtente(f"{info['errore']}: queste richieste insieme vanno contro le regole: {elenco}. "
                               "Cambiane almeno una in Richieste.xlsx e ricalcola")
        raise ErroreUtente(info["errore"] + ": controlla le richieste di quel mese")
    problemi, rosse, numeri, mansioni, avvisi_mansioni = controlla(cal, cfg, griglia, fissi, contesto)
    n_calcolati = 1 if solo else len(cal.mesi)
    if info["mesi_non_ottimi"]:
        qualita = (f"buona: in {len(info['mesi_non_ottimi'])} mesi su {n_calcolati} il tempo e finito prima "
                   "di dimostrare che sia la migliore (con più \"secondi_per_mese\" può migliorare un po')")
    else:
        qualita = "ottima: per ogni mese e dimostrata la migliore possibile"
    cambiati = ""
    if solo:
        n_cambi = sum(griglia.get((p, i), "") != esistente.get((p, i), "")
                      for i in cal.del_mese(solo) for p in range(len(persone)))
        cambiati = (f" Turni cambiati rispetto a prima: {n_cambi}"
                    + (" (cambiando il meno possibile)." if stabile else "."))
    if solo:
        avvisi = [f"Ricalcolato solo {nome_foglio(solo)} il {datetime.now():%d/%m/%Y %H:%M} in {info['tempo']} secondi "
                  f"(gli altri mesi sono come prima). Soluzione {qualita}.{cambiati}",
                  "Gli avvisi dei turni scoperti, delle notti e delle lunghe qui sotto sono solo di questo mese; "
                  "le regole non rispettate sono di tutto il periodo (controlla la prima settimana del mese dopo).", ""]
    else:
        ripresi = (f" ({info['ripresi']} mesi su {len(cal.mesi)} uguali al calcolo precedente, ripresi senza "
                   "ricalcolarli)" if info["ripresi"] else "")
        avvisi = [f"Calcolato il {datetime.now():%d/%m/%Y %H:%M} in {info['tempo']} secondi{ripresi}. Soluzione {qualita}.", ""]
    avvisi += [f"Richieste: {a}" for a in avvisi_rich]
    if avviso_pareggio:
        avvisi.append(avviso_pareggio)
    # turni scoperti (o in piu), con la spiegazione del perche
    for d, nome, n in info["scoperti"]:
        perche = spiega_scoperto(cal, cfg, griglia, fissi, cal.indice[d], nome, contesto)
        if nome.endswith("in più"):
            avvisi.append(f"{d:%d/%m/%Y}: {n} {nome} del dovuto. Perché: {perche}")
        else:
            avvisi.append(f"{d:%d/%m/%Y}: mancano {n} {nome}. Perché: {perche}")
    avvisi += [f"{p}: {n} notti in meno in {nome_foglio(m)} (assenze o richieste in contrasto)"
               for p, m, n in info["notti_mancanti"]]
    avvisi += [f"{p}: {n} lunghe in meno in {nome_foglio(m)} (assenze o richieste in contrasto)"
               for p, m, n in info["lunghe_mancanti"]]
    avvisi += [f"Mansioni: {a}" for a in avvisi_mansioni]
    righe, si, validi = _avvisi_finali(cal, cfg, griglia, desideri, iniziali, problemi, mansioni, numeri)
    avvisi += righe
    file_t = _scrivi_turni_con_copia(percorso(cfg["file_turni"]), cal, cfg, griglia, fissi, rosse, avvisi,
                                     mansioni, iniziali)
    try:        # in Richieste.xlsx i turni nuovi in grigio (richieste rilette: possono essere cambiate nel frattempo)
        _chiusi_in_excel(file_r)
        _salva_richieste(cfg, cal, leggi_richieste(file_r, cal, persone)[0], griglia)
    except (ErroreUtente, PermissionError):
        print(f"  Nota: {os.path.basename(file_r)} è aperto in Excel: i turni calcolati (in grigio) ci saranno "
              "la prossima volta che lo apri dal programma.")
    print(f"\nFatto: {file_t}")
    if cambiati:
        print(cambiati.strip())
    print(f"Soluzione {qualita.split(':')[0]}. Regole non rispettate: {len(problemi)}. "
          f"Riposi del gruppo A: {sum(s['riposi_A'] for s in numeri.values())}.")
    if desideri:
        print(f"Richieste \"se possibile\" accontentate: {si} su {validi} (dettagli nel foglio Avvisi).")
    if problemi:
        print("Guarda il foglio Avvisi: le celle in rosso scuro con scritta gialla sono da controllare.")
    if solo and solo != cal.mesi[-1]:
        k = cal.mesi.index(solo) + 1
        prob_dopo = [t for t in problemi if t[3:10] == f"{cal.mesi[k][1]:02d}/{cal.mesi[k][0]}"]
        if prob_dopo:
            print(f"Attenzione: in {nome_foglio(cal.mesi[k])} (non ricalcolato) ci sono {len(prob_dopo)} regole non "
                  "rispettate: controllalo o ricalcola anche quel mese.")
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
            if not 1 <= m <= 12:
                raise ValueError
            foglio = f"{MESI_BREVI[m - 1]} {a}"
        except (ValueError, IndexError):
            foglio = None
    if foglio not in mesi:
        raise ErroreUtente(f"il mese \"{scelta}\" non c'è in {cfg['file_turni']}")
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


# ======================== CALENDARI PER IL TELEFONO ========================
NOMI_CODICI = {"M": "Mattina", "P": "Pomeriggio", "S": "Notte", "MP": "Lunga", "PS": "Lunga col serale",
               "F": "Ferie", "104": "Permesso 104", "VMI": "Visita medica"}


def _testo_ics(t):
    return str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _orario(testo):
    """'07:00-13:30' -> ((7, 0), (13, 30)) oppure None."""
    try:
        a, b = str(testo).replace(".", ":").split("-")
        return tuple(tuple(int(x) for x in v.strip().split(":")) for v in (a, b))
    except (ValueError, TypeError):
        return None


def comando_calendari(apri=False):
    """Un file .ics per persona in Calendari\\ con i suoi turni di Turni.xlsx: si manda al telefono (mail,
    WhatsApp...) e si apre con il calendario (Google, iPhone, Outlook). Con "orari" in config.json, es.
    {"M": "07:00-13:00"}, gli eventi hanno l'orario; altrimenti durano tutto il giorno.
    Lo stesso turno ha sempre lo stesso codice (UID): reimportando, i calendari che lo gestiscono aggiornano."""
    import hashlib
    from datetime import datetime as dt, timedelta
    cfg, cal = prepara()
    file_t = percorso(cfg["file_turni"])
    if not os.path.exists(file_t):
        raise ErroreUtente(f"{cfg['file_turni']} non esiste ancora: prima calcola i turni")
    griglia, _, _ = leggi_griglia(file_t, cal, cfg["persone"])
    orari = cfg.get("orari") if isinstance(cfg.get("orari"), dict) else {}
    cartella = percorso("Calendari")
    os.makedirs(cartella, exist_ok=True)
    adesso = dt.now().strftime("%Y%m%dT%H%M%S")
    fatti = 0
    for p, nome in enumerate(cfg["persone"]):
        chi = hashlib.sha1(nome.upper().encode()).hexdigest()[:10]
        righe = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Turni//IT", "CALSCALE:GREGORIAN",
                 "METHOD:PUBLISH", f"X-WR-CALNAME:{_testo_ics('Turni ' + nome)}"]
        for i, g in enumerate(cal.giorni):
            c = griglia.get((p, i), "")
            if not c:
                continue
            righe += ["BEGIN:VEVENT", f"UID:turni-{chi}-{g.data:%Y%m%d}@turni", f"DTSTAMP:{adesso}",
                      f"SUMMARY:{_testo_ics(f'{NOMI_CODICI.get(c, c)} ({c})' if c not in ASSENZE else NOMI_CODICI.get(c, c))}"]
            o = _orario(orari.get(c, "")) if c not in ASSENZE else None
            if o:
                inizio = dt(g.data.year, g.data.month, g.data.day, *o[0])
                fine = dt(g.data.year, g.data.month, g.data.day, *o[1])
                if fine <= inizio:                           # notte: finisce il giorno dopo
                    fine += timedelta(days=1)
                righe += [f"DTSTART:{inizio:%Y%m%dT%H%M%S}", f"DTEND:{fine:%Y%m%dT%H%M%S}"]
            else:
                righe += [f"DTSTART;VALUE=DATE:{g.data:%Y%m%d}", f"DTEND;VALUE=DATE:{g.data + timedelta(days=1):%Y%m%d}",
                          "TRANSP:TRANSPARENT"]
            righe.append("END:VEVENT")
        righe.append("END:VCALENDAR")
        sicuro = "".join(ch if ch.isalnum() or ch in " -_." else "_" for ch in nome).strip() or f"persona {p + 1}"
        with open(os.path.join(cartella, f"Turni {sicuro}.ics"), "w", encoding="utf-8", newline="") as f:
            f.write("\r\n".join(righe) + "\r\n")
        fatti += 1
    print(f"Calendari pronti: {fatti} file in {cartella} (uno per persona). Manda a ognuno il suo file: "
          "aprendolo sul telefono i turni vanno nel calendario.")
    if apri:
        os.startfile(cartella)
    return cartella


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


def _console():
    """Turni.exe e un programma a finestra: lanciato da riga di comando non avrebbe dove scrivere.
    Si collega alla finestra del Prompt dei comandi da cui è stato lanciato."""
    if not getattr(sys, "frozen", False) or sys.stdout is not None:
        return
    try:
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):          # -1 = la console di chi ha lanciato
            sys.stdout = sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)
            sys.stdin = open("CONIN$", encoding="utf-8")
            print()
    except (OSError, AttributeError):
        pass


def main(argv):
    comando = argv[1].lower() if len(argv) > 1 else ""
    if comando:
        _console()
    try:
        if comando == "":
            import gui
            gui.avvia()
        elif comando == "richieste":
            comando_richieste()
        elif comando == "calendari":
            comando_calendari(apri="--apri" in argv)
        elif comando == "calcola":
            mese = next((a.split("=", 1)[1] for a in argv if a.startswith("--mese=")), None)
            comando_calcola(apri="--apri" in argv, da_zero="--da-zero" in argv, mese=mese, stabile="--stabile" in argv)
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
        print(f"\nERRORE: un file è aperto in Excel, chiudilo e riprova ({e.filename})")
        return 1
    except Exception:
        _errore_imprevisto()
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
