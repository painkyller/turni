"""REGOLE DEI TURNI e impostazioni (config.json).

Le regole fisse sono descritte qui; i numeri modificabili stanno in config.json.

 1. Si lavora dal lunedì al sabato; domeniche e giorni CHIUSI senza turni.
    Nei festivi si lavora normalmente (sono solo segnati in rosso).
 2. Ogni giorno lavorativo: 5 mattine (M) e 5 pomeriggi (P); la lunga (MP) vale mattina + pomeriggio.
 3. Notti (S) solo lunedì, mercoledì e venerdì: 2 persone; gli altri giorni nessuna notte.
 4. Dopo la notte, il giorno dopo si fa il pomeriggio.
 5. Mai lo stesso turno (M o P) in due giorni consecutivi.
 6. Al massimo 2 notti al mese a persona.
 7. Gruppo A (le prime persone) sempre in turno: fa le notti e 2 lunghe al mese, a settimane
    alterne: la stessa persona non fa lunghe in due settimane di fila, ne notti in due settimane di fila.
    Notti del gruppo A: esattamente 2 al mese a persona, al massimo una a settimana (quindi in
    settimane diverse e non di fila). E la regola PRIORITARIA: pesa più anche della copertura.
 8. Gruppo B solo gli avanzi: le notti che il gruppo A non può fare, una lunga solo se in quel
    giorno mancano sia una mattina sia un pomeriggio, e i turni che il gruppo A non copre.
 9. Lunga e notte mai nella stessa settimana (lunedì-domenica); al massimo una lunga a settimana.
10. Ore e notti pareggiate sull'anno dentro ogni gruppo.
11. Assenze solo a mano: F ferie, 104 permesso legge 104, VMI visita medica.
    Non contano nelle ore e non si recuperano. Cella vuota = la persona non lavora.
12. I turni scritti a mano nelle richieste vengono sempre rispettati; se vanno contro
    una regola, il risultato lo segnala in rosso (anche quando più richieste insieme rendono
    impossibili le regole sui giorni vicini: il calcolo non si ferma).
13. Gruppo A: se il lunedì fa la mattina, il sabato della stessa settimana fa il pomeriggio;
    se il lunedì fa il pomeriggio, il sabato fa la mattina (la regola non vale se il lunedì
    o il sabato è un'assenza o un giorno senza turni).
14. Gruppo A: mai la lunga di sabato o in un giorno festivo.
15. Gruppo A diviso in due sottogruppi, A-1 (persone 1-5) e A-2 (persone 6-10): ogni giorno chi
    del sottogruppo fa mattina o pomeriggio fa lo stesso turno dei compagni. Non vale per lunghe
    (MP), notti (S), assenze e turni scritti a mano.
16. Mansioni blu, verde e arancione (mansioni.py): nei sottogruppi A-1 e A-2, tra chi fa lo
    stesso turno (M o P), ogni giorno UNA persona blu, UNA verde e UNA arancione; gli altri
    (con il sottogruppo al completo, 2 su 5) hanno mansione libera. Rotazione su tutti e 5:
    blu -> verde -> arancione -> libera -> libera. In Turni.xlsx è il colore della cella
    (libera = bianca).
    Per questo il calcolo cerca di avere almeno 3 persone del sottogruppo nello stesso turno
    (regola morbida: conta più di un riposo del gruppo A, meno di copertura, notti e lunghe).
17. Richieste "se possibile" (desideri): M?, P?, S?, MP? = preferirebbe quel turno, R? = preferirebbe
    il riposo. Il calcolo li accontenta quando non va contro le altre regole; nel foglio Avvisi
    c'è quanti sono stati accontentati e quali no. Un riposo chiesto con R? non è un'assenza:
    le ore vengono pareggiate nei giorni seguenti.

I numeri del giorno (mattine, pomeriggi, notti) e i giorni delle notti stanno in config.json e si
cambiano dalla finestra Impostazioni senza rifare Turni.exe.
"""
import json
import os

TURNI = ("M", "P", "S", "MP")     # S = notte, MP = lunga (mattina + pomeriggio)
ASSENZE = ("F", "104", "VMI")
PS = "PS"           # lunga col serale, scritta solo a mano: conta come una lunga (MP) E una notte (S) insieme
CODICI = TURNI + (PS,) + ASSENZE
DESIDERI = ("M?", "P?", "S?", "MP?", "R?")    # regola 17: "se possibile"; R? = riposo
VECCHI_CODICI = {"N": "S", "L": "MP", "V": "VMI"}     # codici delle versioni precedenti, letti come quelli nuovi


def lunga(c):
    """MP o PS: conta come lunga."""
    return c in ("MP", PS)


def notte(c):
    """S o PS: conta come notte (serale)."""
    return c in ("S", PS)


def voluti(cfg, g):
    """Infermieri che servono nel giorno g: (mattine, pomeriggi, notti). Dai pazienti scritti (g.voluti,
    vedi pazienti.py) o, se mancano, dai numeri delle Impostazioni. Notti solo nei giorni delle notti."""
    v = getattr(g, "voluti", None) or (cfg["mattine_al_giorno"], cfg["pomeriggi_al_giorno"], cfg["notti_al_giorno"])
    return v[0], v[1], v[2] if g.notte else 0

# valori predefiniti: quelli usati davvero sono in config.json
MATTINE_AL_GIORNO = 5
POMERIGGI_AL_GIORNO = 5
NOTTI_AL_GIORNO = 2
GIORNI_NOTTE = (0, 2, 4)          # lunedi, mercoledi, venerdi (0 = lunedi)
NOMI_GIORNI_BREVI = ("lun", "mar", "mer", "gio", "ven", "sab", "dom")

CONFIG_PREDEFINITO = {
    "inizio": "2026-12",
    "fine": "2027-12",
    "persone": [f"Persona {i}" for i in range(1, 16)],
    "gruppo_A": 10,
    "ore": {"M": 5.5, "P": 5.5, "S": 5.5, "MP": 11},
    "mattine_al_giorno": MATTINE_AL_GIORNO,
    "pomeriggi_al_giorno": POMERIGGI_AL_GIORNO,
    "notti_al_giorno": NOTTI_AL_GIORNO,
    "pazienti_per_infermiere": 4,     # con i pazienti scritti: infermieri = pazienti / 4 arrotondato per eccesso
    "max_pazienti_turno": 22,         # pazienti al massimo di mattina o di pomeriggio
    "max_pazienti_notte": 8,
    "giorni_notte": [NOMI_GIORNI_BREVI[d] for d in GIORNI_NOTTE],
    "lunghe_al_mese_gruppo_A": 2,
    "max_notti_al_mese": 2,
    "giorni_chiusi": ["01-01", "25-12"],
    "feste_extra": [],
    "file_richieste": "Richieste.xlsx",
    "file_turni": "Turni.xlsx",
    "file_mesi_precedenti": "",
    "secondi_per_mese": 20,
    "intestazione": "",          # riga in alto nella finestra, es. "Coordinatore ..." (vuota = niente)
}


NOMI_SOTTOGRUPPI = ("A-1", "A-2")


def squadre_A(nA):
    """Regola 15: il gruppo A e diviso in due sottogruppi, A-1 (prima metà) e A-2 (seconda metà)."""
    meta = (nA + 1) // 2
    return [list(range(meta)), list(range(meta, nA))]


class ErroreUtente(Exception):
    """Errore da mostrare all'utente con un messaggio chiaro."""


def leggi_mese(testo):
    try:
        a, m = str(testo).strip().split("-")
        a, m = int(a), int(m)
        if not (2000 <= a <= 2100 and 1 <= m <= 12):
            raise ValueError
        return a, m
    except ValueError:
        raise ErroreUtente(f"il mese \"{testo}\" non è valido: scrivilo come \"2027-01\"")


def giorno_mese(testo):
    """'25-12', '25/12' oppure '2027-12-25' -> (25, 12)."""
    parti = str(testo).strip().replace("/", "-").split("-")
    try:
        if len(parti) == 3 and len(parti[0]) == 4:
            g, m = int(parti[2]), int(parti[1])
        else:
            g, m = int(parti[0]), int(parti[1])
        import datetime
        datetime.date(2024, m, g)
        return g, m
    except (ValueError, IndexError):
        raise ErroreUtente(f"la data \"{testo}\" non è valida: scrivila come giorno-mese, es. \"25-12\"")


def leggi_giorni_notte(valore):
    """["lun", "mer", "ven"] oppure "lun, mer, ven" -> (0, 2, 4). La domenica non è ammessa."""
    if isinstance(valore, str):
        valore = [t for t in valore.replace(";", ",").replace(" ", ",").split(",") if t.strip()]
    if not isinstance(valore, list):
        raise ErroreUtente("in config.json \"giorni_notte\" va scritto come [\"lun\", \"mer\", \"ven\"]")
    giorni = set()
    for t in valore:
        t = str(t).strip().lower()[:3]
        if t.isdigit() and 0 <= int(t) <= 5:
            giorni.add(int(t))
        elif t in NOMI_GIORNI_BREVI[:6]:
            giorni.add(NOMI_GIORNI_BREVI.index(t))
        else:
            raise ErroreUtente(f"giorno delle notti \"{t}\" non valido: usa lun, mar, mer, gio, ven, sab")
    return tuple(sorted(giorni))


def carica_config(cartella):
    """Legge config.json (lo crea con i valori predefiniti se manca) e lo controlla."""
    percorso = os.path.join(cartella, "config.json")
    if not os.path.exists(percorso):
        with open(percorso, "w", encoding="utf-8") as f:
            json.dump(CONFIG_PREDEFINITO, f, ensure_ascii=False, indent=2)
        print("Creato config.json con le impostazioni di base: controllalo (periodo e nomi).")
    try:
        with open(percorso, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except json.JSONDecodeError as e:
        raise ErroreUtente(f"config.json non è scritto correttamente (riga {e.lineno}): controlla virgole e virgolette")
    for k, v in CONFIG_PREDEFINITO.items():
        cfg.setdefault(k, v)
    inizio, fine = leggi_mese(cfg["inizio"]), leggi_mese(cfg["fine"])
    if fine < inizio:
        raise ErroreUtente(f"in config.json la fine ({cfg['fine']}) viene prima dell'inizio ({cfg['inizio']})")
    persone = cfg["persone"]
    if not isinstance(persone, list) or not persone or not all(str(p).strip() for p in persone):
        raise ErroreUtente("in config.json \"persone\" deve essere un elenco di nomi")
    cfg["persone"] = persone = [str(p).strip() for p in persone]
    if len({p.upper() for p in persone}) != len(persone):
        raise ErroreUtente("in config.json ci sono due persone con lo stesso nome")
    nA = cfg["gruppo_A"]
    if isinstance(nA, bool) or not isinstance(nA, int) or not 1 <= nA <= len(persone):
        raise ErroreUtente(f"in config.json \"gruppo_A\" deve essere un numero tra 1 e {len(persone)}")
    if not isinstance(cfg["ore"], dict):
        raise ErroreUtente("in config.json \"ore\" va scritto come {\"M\": 5.5, \"P\": 5.5, \"S\": 5.5, \"MP\": 11}")
    for vecchio, nuovo in VECCHI_CODICI.items():           # config.json delle versioni con N e L
        if nuovo not in cfg["ore"] and vecchio in cfg["ore"]:
            cfg["ore"][nuovo] = cfg["ore"].pop(vecchio)
    for s in TURNI:
        v = cfg["ore"].get(s)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
            raise ErroreUtente(f"in config.json mancano o sono sbagliate le ore del turno {s}")
        if abs(v * 2 - round(v * 2)) > 1e-9:          # il calcolo conta in mezz'ore
            raise ErroreUtente(f"le ore del turno {s} ({v}) devono essere a mezz'ore, es. 5.5 o 6")
    cfg["ore"][PS] = cfg["ore"]["MP"] + cfg["ore"]["S"]       # lunga col serale = lunga + notte
    for k in ("lunghe_al_mese_gruppo_A", "max_notti_al_mese", "secondi_per_mese",
              "mattine_al_giorno", "pomeriggi_al_giorno", "notti_al_giorno",
              "pazienti_per_infermiere", "max_pazienti_turno", "max_pazienti_notte"):
        v = cfg[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 or v != int(v):
            raise ErroreUtente(f"in config.json \"{k}\" deve essere un numero intero")
        cfg[k] = int(v)
    if cfg["secondi_per_mese"] < 1:
        raise ErroreUtente("in config.json \"secondi_per_mese\" deve essere almeno 1")
    if cfg["pazienti_per_infermiere"] < 1:
        raise ErroreUtente("in config.json \"pazienti_per_infermiere\" deve essere almeno 1")
    for k in ("mattine_al_giorno", "pomeriggi_al_giorno", "notti_al_giorno"):
        if cfg[k] > len(persone):
            raise ErroreUtente(f"in config.json \"{k}\" ({cfg[k]}) e più delle persone ({len(persone)})")
    cfg["_giorni_notte"] = leggi_giorni_notte(cfg["giorni_notte"])
    if cfg["notti_al_giorno"] and not cfg["_giorni_notte"]:
        raise ErroreUtente("in config.json ci sono notti al giorno ma nessun giorno delle notti (\"giorni_notte\")")
    for k in ("file_richieste", "file_turni", "file_mesi_precedenti"):
        nome = cfg[k]
        if not isinstance(nome, str) or (k != "file_mesi_precedenti" and not nome.strip()):
            raise ErroreUtente(f"in config.json \"{k}\" deve essere il nome di un file")
        cfg[k] = nome = nome.strip()
        if nome and not nome.lower().endswith(".xlsx"):
            raise ErroreUtente(f"in config.json \"{k}\" ({nome}) deve essere un file .xlsx")
    cfg["_inizio"], cfg["_fine"] = inizio, fine
    cfg["_chiusi"] = {giorno_mese(t) for t in cfg["giorni_chiusi"]}
    try:
        cfg["_feste_extra"] = {giorno_mese(f["data"]): str(f["nome"]) for f in cfg["feste_extra"]}
    except (KeyError, TypeError):
        raise ErroreUtente("in config.json \"feste_extra\" va scritto come [{\"data\": \"29-06\", \"nome\": \"Patrono\"}]")
    return cfg
