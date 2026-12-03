"""Motore del calcolo (OR-Tools CP-SAT).

Si calcola un mese alla volta, in ordine. Ogni mese viene risolto INSIEME alla prima
settimana del mese dopo ("sguardo avanti"): cosi le scelte di fine mese non mettono in
difficolta il mese successivo. Della soluzione si tiene solo il mese; la settimana dopo
verra ricalcolata con il proprio mese.

Ogni regola di regole.py e un vincolo. La copertura (5 M, 5 P, notti) e "morbida":
se e impossibile (troppe assenze, troppi turni scritti a mano) il calcolo va avanti e
lo segnala, invece di fermarsi.
"""
import os
from collections import defaultdict
from datetime import timedelta

from ortools.sat.python import cp_model

from regole import ASSENZE, TURNI, squadre_A

GIORNI_AVANTI = 7
PER_MANSIONI = 3           # regola 16: blu, verde e arancione -> almeno 3 persone per turno nel sottogruppo

# pesi dell'obiettivo: piu alto = piu importante
P_NOTTE_A = 200_000        # persona del gruppo A con meno di 2 notti nel mese (regola prioritaria)
P_COPERTURA = 100_000      # manca (o e in piu) una mattina, un pomeriggio o una notte
P_LUNGA_A = 5_000          # persona del gruppo A con meno lunghe del dovuto nel mese
P_MANSIONI = 2_000         # per ogni persona che manca per avere 3 dello stesso sottogruppo nello stesso turno
# (provata il 03/12/2026 una penalita "per giorno scoperto" in piu: con lo stesso tempo dava 10 giorni
# senza i 3 colori invece di 6 e 104 riposi del gruppo A invece di 70, quindi e stata tolta)
P_RIPOSO_A = 1_000         # persona del gruppo A che non lavora in un giorno lavorativo
P_DESIDERIO = 500          # regola 17: richiesta "se possibile" non accontentata
P_NOTTE_B = 300            # notte fatta dal gruppo B
P_LUNGA_B = 300            # lunga fatta dal gruppo B
P_ORE_A = 40               # per ogni mezz'ora di differenza di ore nel gruppo A (dall'inizio anno)
P_ORE_B = 20               # idem nel gruppo B
P_NOTTI = 150              # per ogni notte di differenza dall'inizio anno, dentro il gruppo
P_MP = 3                   # squilibrio tra mattine e pomeriggi della persona (dall'inizio anno)
FATTORE_AVANTI = 0.4       # i giorni dello sguardo avanti contano meno

# processori usati: quelli del PC (al massimo 16). Con la ricerca "a turni" (interleave_search)
# il risultato non dipende dal numero di processori ne da quanto e occupato il PC.
PROCESSORI = max(1, min(os.cpu_count() or 8, 16))
RIPETIBILE = True          # True = stesso risultato a ogni calcolo con le stesse richieste
LAVORO_PER_SECONDO = 4.0   # lavoro "deterministico" per ogni secondo di "secondi_per_mese": con 4 la
                           # qualita e come il vecchio calcolo a tempo (provato il 28/11/2026, 12 processori)
MARGINE_TEMPO = 5          # limite di sicurezza in secondi veri: 5 volte "secondi_per_mese"
FRAZIONE_PRIMA_FASE = 0.5  # tempo della prima fase (senza mansioni) rispetto a "secondi_per_mese"


def _mezzore(ore):
    return int(round(ore * 2))


def _risolvi_finestra(G, n_mese, persone, nA, ore, fissi, desideri, prima, prec, regole, secondi,
                      con_mansioni=True, suggerimento=None, diagnosi=False):
    """G: giorni della finestra (il mese + lo sguardo avanti); i primi n_mese sono il mese.
    fissi: {(p, k)} richieste; desideri: {(p, k): 'M?' ...} richieste "se possibile";
    prima: {(p, delta)} giorni gia decisi prima della finestra;
    prec: {p: (mezzore, notti, m_meno_p)} gia fatti nell'anno; regole: numeri di config.json.
    con_mansioni: False = senza la regola delle 3 persone per sottogruppo (prima fase);
    suggerimento: {(p, k): codice} soluzione da cui partire (seconda fase);
    diagnosi: True = solo per capire quali richieste scritte a mano rendono il mese impossibile."""
    lunghe_mese, max_notti = regole["lunghe_mese"], regole["max_notti"]
    nG, nP = len(G), len(persone)
    A, B = range(nA), range(nA, nP)
    m = cp_model.CpModel()
    x = {(p, k, s): m.new_bool_var(f"x{p}_{k}_{s}") for p in range(nP) for k in range(nG) for s in TURNI}
    peso_giorno = [1.0 if k < n_mese else FATTORE_AVANTI for k in range(nG)]
    ipotesi = {}                    # diagnosi: letterale -> (p, k, richiesta)

    def lav(p, k):
        return sum(x[p, k, s] for s in TURNI)

    def f(p, k):
        return fissi.get((p, k), "")

    def richiesta(vincolo, p, k):
        """Vincolo di una richiesta scritta a mano: nella diagnosi si puo "togliere"."""
        if diagnosi:
            lit = m.new_bool_var(f"rich{p}_{k}")
            vincolo.only_enforce_if(lit)
            ipotesi[lit] = (p, k, f(p, k))

    ob = []

    # celle: un solo turno; richieste; nessun turno automatico se non si lavora
    for p in range(nP):
        for k, g in enumerate(G):
            m.add(lav(p, k) <= 1)
            if f(p, k) in ASSENZE:
                richiesta(m.add(lav(p, k) == 0), p, k)
            elif f(p, k) in TURNI:
                richiesta(m.add(x[p, k, f(p, k)] == 1), p, k)
            elif not g.lavorativo:
                m.add(lav(p, k) == 0)
            # regola 14: gruppo A, mai la lunga di sabato o nei festivi
            if p < nA and (g.data.weekday() == 5 or g.festa) and f(p, k) != "MP":
                m.add(x[p, k, "MP"] == 0)

    # regola 15: squadre del gruppo A (prime meta e seconda meta): chi della squadra fa M o P
    # fa lo stesso turno dei compagni; lunghe, notti, assenze e richieste scritte a mano escluse
    for squadra in squadre_A(nA):
        for k, g in enumerate(G):
            if not g.lavorativo:
                continue
            mattina = m.new_bool_var(f"squadra{squadra[0]}_{k}")      # 1 = mattina, 0 = pomeriggio
            for p in squadra:
                if not f(p, k):
                    m.add(x[p, k, "M"] <= mattina)
                    m.add(x[p, k, "P"] <= 1 - mattina)

    # regola 16: per coprire le 3 mansioni (blu, verde, arancione) ogni giorno almeno 3 persone
    # del sottogruppo fanno M o P (con la regola 15 fanno tutte lo stesso turno). Lunghe, notti e
    # riposi non contano: mettere a riposo qualcuno non aiuta, quindi lunghe e notti vengono
    # distribuite in modo da non togliere troppe persone allo stesso sottogruppo nello stesso giorno.
    # Regola morbida: si rispetta quando possibile.
    for squadra in squadre_A(nA):
        if len(squadra) < PER_MANSIONI or not con_mansioni:
            continue
        for k, g in enumerate(G):
            if not g.lavorativo:
                continue
            manca = m.new_int_var(0, PER_MANSIONI, f"mancaMans{squadra[0]}_{k}")
            m.add(sum(x[p, k, "M"] + x[p, k, "P"] for p in squadra) + manca >= PER_MANSIONI)
            ob.append(int(P_MANSIONI * peso_giorno[k]) * manca)

    # regola 17: richieste "se possibile" (penalita se non accontentate)
    senza_riposo = set()            # R? del gruppo A: quel riposo non e penalizzato
    for (p, k), d in desideri.items():
        if k >= nG or not G[k].lavorativo or f(p, k):
            continue
        peso = int(P_DESIDERIO * peso_giorno[k])
        if d == "R?":
            ob.append(peso * lav(p, k))
            senza_riposo.add((p, k))
        else:
            ob.append(peso * (1 - x[p, k, d[:-1]]))

    # copertura del giorno
    scoperti = []
    for k, g in enumerate(G):
        if not g.lavorativo:
            continue
        for nome, espr, voluto in (
                ("mattine", sum(x[p, k, "M"] + x[p, k, "MP"] for p in range(nP)), regole["mattine"]),
                ("pomeriggi", sum(x[p, k, "P"] + x[p, k, "MP"] for p in range(nP)), regole["pomeriggi"]),
                ("notti", sum(x[p, k, "S"] for p in range(nP)), regole["notti"] if g.notte else 0)):
            manca = m.new_int_var(0, max(voluto, 0), f"manca_{nome}_{k}")
            troppi = m.new_int_var(0, nP, f"troppi_{nome}_{k}")
            m.add(espr + manca - troppi == voluto)
            ob += [int(P_COPERTURA * peso_giorno[k]) * manca, int(P_COPERTURA * peso_giorno[k]) * troppi]
            if k < n_mese:
                scoperti += [(manca, g.data, nome), (troppi, g.data, nome + " in piu")]

    # giorni consecutivi: dopo la notte il pomeriggio; mai lo stesso M o P due giorni di fila
    for p in range(nP):
        for k in range(nG - 1):
            entrambi = f(p, k) and f(p, k + 1)
            if G[k + 1].lavorativo and not entrambi:
                m.add(x[p, k + 1, "P"] >= x[p, k, "S"])
            for s in ("M", "P"):
                if not (f(p, k) == s and f(p, k + 1) == s):
                    m.add(x[p, k, s] + x[p, k + 1, s] <= 1)
        ieri = prima.get((p, 1), "")
        if not f(p, 0):
            if ieri == "S" and G[0].lavorativo:
                m.add(x[p, 0, "P"] == 1)
            if ieri in ("M", "P"):
                m.add(x[p, 0, ieri] == 0)

    # settimane: al massimo una lunga; mai lunga e notte insieme (contando i giorni prima)
    settimane = defaultdict(list)
    for k, g in enumerate(G):
        settimane[g.settimana].append(k)
    lunedi = sorted(settimane)
    wd0 = G[0].data.weekday()
    for p in range(nP):
        ha = {}                     # lunedi -> (haL, haS, lunga gia decisa, notte gia decisa)
        for lun in lunedi:
            giorni = settimane[lun]
            L0 = S0 = 0
            if lun == G[0].settimana:
                for delta in range(1, wd0 + 1):
                    L0 += prima.get((p, delta), "") == "MP"
                    S0 += prima.get((p, delta), "") == "S"
            fL = sum(f(p, k) == "MP" for k in giorni)
            fS = sum(f(p, k) == "S" for k in giorni)
            nL = sum(x[p, k, "MP"] for k in giorni)
            nS = sum(x[p, k, "S"] for k in giorni)
            m.add(nL + L0 <= max(1, L0 + fL))
            if p < nA:                      # gruppo A: al massimo una notte a settimana
                m.add(nS + S0 <= max(1, S0 + fS))
            haL, haS = m.new_bool_var(f"haL{p}_{lun}"), m.new_bool_var(f"haS{p}_{lun}")
            m.add(nL <= 7 * haL)
            m.add(nS <= 7 * haS)
            if L0:
                m.add(haL == 1)
            if S0:
                m.add(haS == 1)
            if (L0 or fL) and (S0 or fS):
                # conflitto gia scritto a mano: non se ne aggiungono altri (lo segnala il controllo)
                for k in giorni:
                    for s in ("MP", "S"):
                        if f(p, k) != s:
                            m.add(x[p, k, s] == 0)
            else:
                m.add(haL + haS <= 1)
            ha[lun] = (haL, haS, bool(L0 or fL), bool(S0 or fS))
        # regola 7: gruppo A, lunghe a settimane alterne e notti a settimane alterne
        if p < nA:
            prec_L = any(prima.get((p, d), "") == "MP" for d in range(wd0 + 1, wd0 + 8))
            prec_S = any(prima.get((p, d), "") == "S" for d in range(wd0 + 1, wd0 + 8))
            for n, lun in enumerate(lunedi):
                haL, haS, fissaL, fissaS = ha[lun]
                if n == 0:
                    if prec_L and not fissaL:
                        m.add(haL == 0)
                    if prec_S and not fissaS:
                        m.add(haS == 0)
                else:
                    pL, pS, pfL, pfS = ha[lunedi[n - 1]]
                    if not (fissaL and pfL):
                        m.add(haL + pL <= 1)
                    if not (fissaS and pfS):
                        m.add(haS + pS <= 1)

    # regola 13: gruppo A, lunedi M -> sabato P, lunedi P -> sabato M (stessa settimana)
    indice = {g.data: k for k, g in enumerate(G)}
    for p in A:
        for lun in lunedi:
            ks = indice.get(lun + timedelta(days=5))
            if ks is None or not G[ks].lavorativo or f(p, ks) in ASSENZE:
                continue
            km = indice.get(lun)
            if km is None:                                   # lunedi gia deciso prima della finestra
                gia = prima.get((p, (G[0].data - lun).days), "")
                for a, b in (("M", "P"), ("P", "M")):
                    if gia == a and not f(p, ks):
                        m.add(x[p, ks, b] == 1)
                continue
            if not G[km].lavorativo or f(p, km) in ASSENZE or (f(p, km) and f(p, ks)):
                continue
            for a, b in (("M", "P"), ("P", "M")):
                m.add(x[p, ks, b] >= x[p, km, a])

    # per mese (anche la parte di mese dopo nello sguardo avanti): notti massime, lunghe
    lunghe_mancanti, notti_mancanti = [], []
    assenti = set()                 # persone del gruppo A con assenze nel mese: le mancanze sono inevitabili
    per_mese = defaultdict(list)
    for k, g in enumerate(G):
        per_mese[g.mese].append(k)
    for mese, giorni in per_mese.items():
        e_il_mese = giorni[0] < n_mese
        for p in range(nP):
            fN = sum(f(p, k) == "S" for k in giorni)
            fL = sum(f(p, k) == "MP" for k in giorni)
            m.add(sum(x[p, k, "S"] for k in giorni) <= max(max_notti, fN))
            tot_L = sum(x[p, k, "MP"] for k in giorni)
            m.add(tot_L <= max(lunghe_mese, fL))
            if e_il_mese and p < nA:
                if any(f(p, k) in ASSENZE for k in giorni):
                    assenti.add(p)
                manca = m.new_int_var(0, lunghe_mese, f"mancaL{p}")
                m.add(tot_L + manca >= lunghe_mese)
                ob.append(P_LUNGA_A * manca)
                lunghe_mancanti.append((manca, p))
                # gruppo A: esattamente max_notti notti nel mese (prioritaria)
                manca_s = m.new_int_var(0, max_notti, f"mancaS{p}")
                m.add(sum(x[p, k, "S"] for k in giorni) + manca_s >= max_notti)
                ob.append(P_NOTTE_A * manca_s)
                notti_mancanti.append((manca_s, p))

    # gruppo A sempre in turno, gruppo B solo gli avanzi
    for p in A:
        for k, g in enumerate(G):
            if g.lavorativo and f(p, k) not in ASSENZE and (p, k) not in senza_riposo:
                r = m.new_bool_var(f"riposo{p}_{k}")
                m.add(lav(p, k) + r == 1)
                ob.append(int(P_RIPOSO_A * peso_giorno[k]) * r)
    for p in B:
        for k in range(nG):
            if f(p, k) != "S":
                ob.append(int(P_NOTTE_B * peso_giorno[k]) * x[p, k, "S"])
            if f(p, k) != "MP":
                ob.append(int(P_LUNGA_B * peso_giorno[k]) * x[p, k, "MP"])

    # equita dall'inizio dell'anno (solo i giorni del mese; un'assenza vale una mattina)
    tot_ore, tot_notti = {}, {}
    for p in range(nP):
        h0, n0, mp0 = prec[p]
        credito = sum(ore["M"] for k in range(n_mese) if G[k].lavorativo and f(p, k) in ASSENZE)
        tot_ore[p] = m.new_int_var(0, 1_000_000, f"ore{p}")
        m.add(tot_ore[p] == h0 + credito + sum(ore[s] * x[p, k, s] for k in range(n_mese) for s in TURNI))
        tot_notti[p] = m.new_int_var(0, 10_000, f"notti{p}")
        m.add(tot_notti[p] == n0 + sum(x[p, k, "S"] for k in range(n_mese)))
        squilibrio = m.new_int_var(0, 10_000, f"mp{p}")
        m.add_abs_equality(squilibrio, mp0 + sum(x[p, k, "M"] - x[p, k, "P"] for k in range(n_mese)))
        ob.append(P_MP * squilibrio)
    for gruppo, peso_ore in ((list(A), P_ORE_A), (list(B), P_ORE_B)):
        if len(gruppo) < 2:
            continue
        for valori, peso, nome in (([tot_ore[p] for p in gruppo], peso_ore, "ore"),
                                   ([tot_notti[p] for p in gruppo], P_NOTTI, "notti")):
            alto = m.new_int_var(0, 1_000_000, f"max_{nome}_{gruppo[0]}")
            basso = m.new_int_var(0, 1_000_000, f"min_{nome}_{gruppo[0]}")
            m.add_max_equality(alto, valori)
            m.add_min_equality(basso, valori)
            ob.append(peso * (alto - basso))

    if diagnosi:
        # nessun obiettivo: basta sapere se esiste una soluzione. Le richieste sono "ipotesi":
        # se il mese e impossibile, CP-SAT dice quali ipotesi insieme lo rendono impossibile.
        m.add_assumptions(list(ipotesi))
        solver = cp_model.CpSolver()
        solver.parameters.num_workers = 1                # le ipotesi in conflitto si trovano con 1 processore
        solver.parameters.max_time_in_seconds = float(secondi)
        stato = solver.solve(m)
        conflitto = []
        if stato == cp_model.INFEASIBLE:
            per_indice = {lit.index: v for lit, v in ipotesi.items()}
            conflitto = sorted(per_indice[i] for i in solver.sufficient_assumptions_for_infeasibility()
                               if i in per_indice)
        return None, {"stato": solver.status_name(stato), "tempo": solver.wall_time, "conflitto": conflitto}

    m.minimize(sum(ob))
    if suggerimento:                                     # si parte dalla soluzione della prima fase
        for (p, k, s), v in x.items():
            m.add_hint(v, suggerimento.get((p, k), "") == s)
    solver = cp_model.CpSolver()
    # tempo "deterministico" (misura il lavoro fatto, non i secondi dell'orologio) e ricerca a turni:
    # con le stesse richieste il risultato e sempre lo stesso. Il limite in secondi veri resta solo
    # come sicurezza, se il PC e molto lento.
    if RIPETIBILE:
        solver.parameters.max_deterministic_time = float(secondi) * LAVORO_PER_SECONDO
        solver.parameters.max_time_in_seconds = float(secondi) * MARGINE_TEMPO
        solver.parameters.interleave_search = True
    else:
        solver.parameters.max_time_in_seconds = float(secondi)
    solver.parameters.num_workers = PROCESSORI
    solver.parameters.random_seed = 1
    stato = solver.solve(m)
    if stato not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, {"stato": solver.status_name(stato), "tempo": solver.wall_time}
    ris = {}
    for p in range(nP):
        for k in range(n_mese):
            if f(p, k) in ASSENZE:
                ris[p, k] = f(p, k)
            else:
                ris[p, k] = next((s for s in TURNI if solver.value(x[p, k, s])), "")
    return ris, {
        "stato": solver.status_name(stato),
        "tempo": solver.wall_time,
        "scoperti": [(d, nome, solver.value(v)) for v, d, nome in scoperti if solver.value(v)],
        "lunghe_mancanti": [(p, solver.value(v)) for v, p in lunghe_mancanti if solver.value(v)],
        "notti_mancanti": [(p, solver.value(v)) for v, p in notti_mancanti if solver.value(v)],
        "assenti": assenti,
        "tutto": {(p, k): next((s for s in TURNI if solver.value(x[p, k, s])), "")
                  for p in range(nP) for k in range(nG)},
    }


def _mancanze(i):
    """Turni scoperti, notti e lunghe mancanti (pesati); quelli di chi ha assenze non contano."""
    return (sum(v for _, n, v in i["scoperti"] if not n.endswith("in piu")) * 10
            + sum(v for p, v in i["notti_mancanti"] if p not in i["assenti"]) * 20
            + sum(v for p, v in i["lunghe_mancanti"] if p not in i["assenti"]))


def _risolvi_due_fasi(argomenti, secondi):
    """Prima fase senza la regola delle mansioni (lunghe e notti vengono messe bene), seconda
    fase con tutte le regole partendo da quella soluzione. Si tiene la seconda, a meno che
    abbia piu mancanze della prima."""
    r1, i1 = _risolvi_finestra(*argomenti, secondi * FRAZIONE_PRIMA_FASE, con_mansioni=False)
    if r1 is None:
        return _risolvi_finestra(*argomenti, secondi)
    r2, i2 = _risolvi_finestra(*argomenti, secondi, suggerimento=i1["tutto"])
    tempo = i1["tempo"] + i2["tempo"]
    if r2 is None or _mancanze(i2) > _mancanze(i1):
        i1["tempo"] = tempo
        return r1, i1
    i2["tempo"] = tempo
    return r2, i2


def calcola(cal, cfg, fissi, contesto, avanzamento=print, desideri=None):
    """fissi: {(p, indice_giorno): codice}; contesto: {(p, delta)} giorni prima del periodo;
    desideri: {(p, indice_giorno): 'M?' | 'P?' | 'S?' | 'MP?' | 'R?'} (regola 17).
    -> (griglia {(p, indice): codice}, info)"""
    persone, nA = cfg["persone"], cfg["gruppo_A"]
    nP = len(persone)
    ore = {s: _mezzore(cfg["ore"][s]) for s in TURNI}
    regole = {"lunghe_mese": int(cfg["lunghe_al_mese_gruppo_A"]), "max_notti": int(cfg["max_notti_al_mese"]),
              "mattine": cfg["mattine_al_giorno"], "pomeriggi": cfg["pomeriggi_al_giorno"],
              "notti": cfg["notti_al_giorno"]}
    desideri = desideri or {}
    griglia = {}
    info = {"tempo": 0.0, "scoperti": [], "lunghe_mancanti": [], "notti_mancanti": [], "mesi_non_ottimi": []}
    anno, prec = None, {}
    for mese in cal.mesi:
        idx = cal.del_mese(mese)
        avanti = list(range(idx[-1] + 1, min(idx[-1] + 1 + GIORNI_AVANTI, len(cal.giorni))))
        finestra = idx + avanti
        if mese[0] != anno:                              # anno nuovo: il pareggio riparte
            anno, prec = mese[0], {p: (0, 0, 0) for p in range(nP)}
        prima = {}
        for delta in range(1, 15):          # 2 settimane: servono per le settimane alterne
            j = idx[0] - delta
            for p in range(nP):
                c = griglia.get((p, j), "") if j >= 0 else contesto.get((p, delta - idx[0]), "")
                if c:
                    prima[p, delta] = c
        loc = {(p, k): fissi[p, i] for k, i in enumerate(finestra) for p in range(nP) if (p, i) in fissi}
        loc_d = {(p, k): desideri[p, i] for k, i in enumerate(finestra) for p in range(nP) if (p, i) in desideri}
        argomenti = ([cal.giorni[i] for i in finestra], len(idx), persone, nA, ore, loc, loc_d, prima, prec, regole)
        ris, inf = _risolvi_due_fasi(argomenti, cfg["secondi_per_mese"])
        # si riprova con piu tempo (2 e poi 4 volte) se non ha trovato nessuna soluzione nel tempo,
        # o se mancano turni, notti o lunghe senza la prova che sia il meglio possibile.
        # Se il mese e impossibile (INFEASIBLE) riprovare non serve.
        # (le notti e lunghe che mancano a chi ha assenze nel mese non contano: sono inevitabili)
        mancanze = _mancanze
        for volta in (2, 4):
            if ris is None:
                if inf["stato"] == "INFEASIBLE":
                    break
                motivo = "nessuna soluzione trovata nel tempo"
            elif inf["stato"] == "OPTIMAL" or not mancanze(inf):
                break
            else:
                motivo = "manca un turno, una notte o una lunga"
            if avanzamento:
                avanzamento(f"  {mese[1]:02d}/{mese[0]}: {motivo}, riprovo con piu tempo...")
            ris2, inf2 = _risolvi_due_fasi(argomenti, cfg["secondi_per_mese"] * volta)
            inf2["tempo"] += inf["tempo"]
            if ris2 is not None and (ris is None or mancanze(inf2) <= mancanze(inf)):
                ris, inf = ris2, inf2
            elif ris is None:
                inf = inf2                  # ancora niente: si tiene lo stato dell'ultimo tentativo
            else:
                inf["tempo"] = inf2["tempo"]
        if ris is None:
            info["errore"] = f"nessuna soluzione in {mese[1]:02d}/{mese[0]} ({inf['stato']})"
            if inf["stato"] == "INFEASIBLE":
                # quali richieste scritte a mano, insieme, rendono il mese impossibile
                if avanzamento:
                    avanzamento(f"  {mese[1]:02d}/{mese[0]} e impossibile: cerco le richieste in conflitto...")
                _, diag = _risolvi_finestra(*argomenti, max(30, cfg["secondi_per_mese"] * 3), diagnosi=True)
                info["conflitto"] = [(persone[p], cal.giorni[finestra[k]].data, c) for p, k, c in diag["conflitto"]]
            return None, info
        for (p, k), c in ris.items():
            griglia[p, idx[k]] = c
        info["tempo"] += inf["tempo"]
        info["scoperti"] += inf["scoperti"]
        info["lunghe_mancanti"] += [(persone[p], mese, n) for p, n in inf["lunghe_mancanti"]]
        info["notti_mancanti"] += [(persone[p], mese, n) for p, n in inf["notti_mancanti"]]
        if inf["stato"] != "OPTIMAL":
            info["mesi_non_ottimi"].append(mese)
        for p in range(nP):
            h, n, mp = prec[p]
            for i in idx:
                c = griglia[p, i]
                h += ore.get(c, 0) + (ore["M"] if c in ASSENZE and cal.giorni[i].lavorativo else 0)
                n += c == "S"
                mp += (c == "M") - (c == "P")
            prec[p] = (h, n, mp)
        if avanzamento:
            avanzamento(f"  {mese[1]:02d}/{mese[0]} calcolato in {inf['tempo']:.0f} s"
                        + ("" if inf["stato"] == "OPTIMAL" else " (migliore trovata nel tempo)"))
    info["tempo"] = round(info["tempo"], 1)
    return griglia, info
