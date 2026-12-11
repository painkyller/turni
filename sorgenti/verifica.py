"""Controllo indipendente: rilegge la griglia finale e verifica ogni regola.

Non usa niente del motore di calcolo, cosi un errore nel motore non passa inosservato.
"""
from collections import defaultdict
from datetime import timedelta

from calendario import nome_foglio
from regole import ASSENZE, NOMI_SOTTOGRUPPI, PS, lunga, notte, squadre_A, voluti


def verifica(cal, cfg, griglia, fissi, contesto):
    """-> (problemi [testo], celle_rosse {(p, i)}, numeri per mese {mese: dict})"""
    persone, nA = cfg["persone"], cfg["gruppo_A"]
    lunghe, max_notti = int(cfg["lunghe_al_mese_gruppo_A"]), int(cfg["max_notti_al_mese"])
    G, nP = cal.giorni, len(persone)
    problemi, rosse = [], set()

    def segnala(i, p, testo):
        chi = f" {persone[p]}" if p is not None else ""
        problemi.append(f"{G[i].data:%d/%m/%Y}{chi}: {testo}")
        if p is not None:
            rosse.add((p, i))

    def turno(p, i):
        return griglia.get((p, i), "") if i >= 0 else contesto.get((p, -i), "")

    # giorno per giorno
    for i, g in enumerate(G):
        for p in range(nP):
            richiesto = fissi.get((p, i))
            if richiesto and turno(p, i) != richiesto:
                segnala(i, p, f"la richiesta '{richiesto}' non e stata rispettata")
            if not g.lavorativo and turno(p, i) in ("M", "P", "S", "MP", PS) and (p, i) not in fissi:
                segnala(i, p, "turno in un giorno senza turni")
        if g.lavorativo:
            c = [turno(p, i) for p in range(nP)]
            MATTINE_AL_GIORNO, POMERIGGI_AL_GIORNO, notti_giorno = voluti(cfg, g)    # anche dai pazienti
            for nome, n, voluto in (("mattine", sum(s == "M" or lunga(s) for s in c), MATTINE_AL_GIORNO),
                                    ("pomeriggi", sum(s == "P" or lunga(s) for s in c), POMERIGGI_AL_GIORNO),
                                    ("notti", sum(notte(s) for s in c), notti_giorno)):
                if n != voluto:
                    segnala(i, None, f"{nome} {n} invece di {voluto}")
            # regola 8: lunga del gruppo B solo se senza di lei mancano sia una mattina sia un pomeriggio
            for p in range(nA, nP):
                if c[p] == "MP" and fissi.get((p, i)) != "MP":
                    altri = c[:p] + c[p + 1:]
                    if (sum(s == "M" or lunga(s) for s in altri) >= MATTINE_AL_GIORNO
                            or sum(s == "P" or lunga(s) for s in altri) >= POMERIGGI_AL_GIORNO):
                        segnala(i, p, "lunga del gruppo B senza che mancassero sia una mattina sia un pomeriggio")
    # giorni consecutivi (il primo giorno si confronta con il giorno prima del periodo)
    for p in range(nP):
        for i, g in enumerate(G):
            ieri, oggi = turno(p, i - 1 if i else -1), turno(p, i)
            if notte(ieri) and g.lavorativo and oggi != "P":
                segnala(i, p, f"dopo la notte c'e '{oggi or 'niente'}' invece del pomeriggio")
            if oggi in ("M", "P") and oggi == ieri:
                segnala(i, p, f"stesso turno {oggi} del giorno prima")
    # settimane
    settimane = defaultdict(list)
    for i, g in enumerate(G):
        settimane[g.settimana].append(i)
    for p in range(nP):
        for lun, giorni in settimane.items():
            codici = [turno(p, i) for i in giorni]
            if lun == G[0].settimana:
                codici += [turno(p, -d) for d in range(1, G[0].data.weekday() + 1)]
            n_s = sum(notte(c) for c in codici)
            n_l = sum(lunga(c) for c in codici)
            if p < nA and n_s > 1:
                segnala(giorni[0], p, f"{n_s} notti nella settimana del {lun:%d/%m}")
                rosse.update((p, i) for i in giorni if notte(turno(p, i)))
            if n_l > 1:
                segnala(giorni[0], p, f"{n_l} lunghe nella settimana del {lun:%d/%m}")
            # lunga e notte nella stessa settimana (una PS da sola e tutte e due, ed e permessa)
            if n_l and n_s and sum(lunga(c) or notte(c) for c in codici) > 1:
                segnala(giorni[0], p, f"lunga e notte nella settimana del {lun:%d/%m}")
                rosse.update((p, i) for i in giorni if lunga(turno(p, i)) or notte(turno(p, i)))
    # regola 7: gruppo A, lunghe e notti a settimane alterne (anche con la settimana prima del periodo)
    wd0 = G[0].data.weekday()
    for p in range(nA):
        def tipi(codici):
            return {t for c in codici for t, si in (("MP", lunga(c)), ("S", notte(c))) if si}

        prima = tipi(turno(p, -d) for d in range(wd0 + 1, wd0 + 8))
        for lun in sorted(settimane):
            giorni = settimane[lun]
            codici = tipi(turno(p, i) for i in giorni)
            if lun == G[0].settimana:
                codici |= tipi(turno(p, -d) for d in range(1, wd0 + 1))
            for s, nome, e_lui in (("MP", "lunghe", lunga), ("S", "notti", notte)):
                if s in codici and s in prima:
                    segnala(giorni[0], p, f"{nome} in due settimane di fila (settimana del {lun:%d/%m})")
                    rosse.update((p, i) for i in giorni if e_lui(turno(p, i)))
            prima = codici
    # regola 15: nei sottogruppi A-1 e A-2 chi fa M o P (non scritto a mano) fa lo stesso turno
    for nome, squadra in zip(NOMI_SOTTOGRUPPI, squadre_A(nA)):
        if not squadra:
            continue
        for i, g in enumerate(G):
            turni_squadra = {turno(p, i) for p in squadra if (p, i) not in fissi} & {"M", "P"}
            if len(turni_squadra) > 1:
                segnala(i, None, f"sottogruppo {nome} con turni diversi (M e P)")
                rosse.update((p, i) for p in squadra if turno(p, i) in ("M", "P") and (p, i) not in fissi)
    # regole 13 e 14: gruppo A, sabato opposto al lunedi; mai la lunga di sabato o nei festivi
    pos = {g.data: i for i, g in enumerate(G)}
    for p in range(nA):
        for i, g in enumerate(G):
            t = turno(p, i)
            if lunga(t) and (g.data.weekday() == 5 or g.festa):
                segnala(i, p, "lunga di sabato o in un giorno festivo")
            if g.data.weekday() != 5 or not g.lavorativo or t in ASSENZE:
                continue
            lun = g.data - timedelta(days=5)
            j = pos.get(lun)
            if j is not None and not G[j].lavorativo:
                continue
            t_lun = turno(p, j) if j is not None else contesto.get((p, (G[0].data - lun).days), "")
            voluto = {"M": "P", "P": "M"}.get(t_lun)
            if voluto and t != voluto:
                segnala(i, p, f"lunedi {lun:%d/%m} '{t_lun}', il sabato doveva essere '{voluto}' invece di '{t or 'niente'}'")
    # mesi
    numeri = {}
    for mese in cal.mesi:
        idx = cal.del_mese(mese)
        riposi_a = turni_b = notti_b = lunghe_b = 0
        for p in range(nP):
            c = [turno(p, i) for i in idx]
            n_s, n_l = sum(notte(s) for s in c), sum(lunga(s) for s in c)
            if n_s > max_notti:
                segnala(idx[0], p, f"{n_s} notti in {nome_foglio(mese)} (massimo {max_notti})")
            assente = any(s in ASSENZE for s in c)
            if p < nA and n_s < max_notti and not assente:
                segnala(idx[0], p, f"{n_s} notti in {nome_foglio(mese)} invece di {max_notti}")
            if p < nA and (n_l > lunghe or (n_l < lunghe and not assente)):
                segnala(idx[0], p, f"{n_l} lunghe in {nome_foglio(mese)} invece di {lunghe}")
            if p >= nA and n_l > lunghe:
                segnala(idx[0], p, f"{n_l} lunghe in {nome_foglio(mese)} (massimo {lunghe})")
            for i, s in zip(idx, c):
                if G[i].lavorativo:
                    if p < nA:
                        riposi_a += s == ""
                    else:
                        turni_b += s in ("M", "P")
                        notti_b += notte(s)
                        lunghe_b += lunga(s)
        numeri[mese] = {"riposi_A": riposi_a, "MP_B": turni_b, "notti_B": notti_b, "lunghe_B": lunghe_b}
    return problemi, rosse, numeri


COLORI = ("BLU", "VERDE", "ARANCIONE")      # regola 16 (scritti qui per non dipendere da mansioni.py)


def verifica_mansioni(cal, cfg, griglia, mansioni):
    """Regola 16, controllata da zero sulla griglia finale e sulle mansioni assegnate.
    -> (problemi [testo], celle_rosse {(p, i)})"""
    persone, nA = cfg["persone"], cfg["gruppo_A"]
    G, nP = cal.giorni, len(persone)
    problemi, rosse = [], set()

    def segnala(i, p, testo):
        problemi.append(f"{G[i].data:%d/%m/%Y} {persone[p]}: {testo}")
        rosse.add((p, i))

    # chi ha una mansione: solo il gruppo A, solo M o P, solo nei giorni con turni
    for i, g in enumerate(G):
        for p in range(nP):
            t, m = griglia.get((p, i), ""), mansioni.get((p, i))
            deve = p < nA and g.lavorativo and t in ("M", "P")
            if deve and m not in COLORI + ("LIBERA",):
                segnala(i, p, f"fa '{t}' ma non ha nessuna mansione")
            elif not deve and m:
                segnala(i, p, f"ha la mansione {m.lower()} ma non dovrebbe averla ('{t or 'niente'}')")
    # ogni giorno, per sottogruppo e turno: un blu, un verde e un arancione (se sono almeno 3)
    for nome, squadra in zip(NOMI_SOTTOGRUPPI, squadre_A(nA)):
        for i, g in enumerate(G):
            if not g.lavorativo:
                continue
            for t in ("M", "P"):
                gruppo = [p for p in squadra if griglia.get((p, i)) == t]
                if not gruppo:
                    continue
                colori = [mansioni.get((p, i)) for p in gruppo if mansioni.get((p, i)) in COLORI]
                for c in COLORI:
                    if colori.count(c) > 1:
                        problemi.append(f"{g.data:%d/%m/%Y}: sottogruppo {nome} di {t} con {colori.count(c)} "
                                        f"persone di mansione {c.lower()}")
                        rosse.update((p, i) for p in gruppo if mansioni.get((p, i)) == c)
                if len(set(colori)) < min(len(COLORI), len(gruppo)):
                    mancano = ", ".join(c.lower() for c in COLORI if c not in colori)
                    problemi.append(f"{g.data:%d/%m/%Y}: sottogruppo {nome} di {t} senza mansione {mancano}")
                    rosse.update((p, i) for p in gruppo)
    return problemi, rosse


def desideri_accontentati(cal, cfg, griglia, desideri):
    """Regola 17: quali richieste "se possibile" sono state accontentate.
    -> (accontentati, [testi dei non accontentati], [testi dei desideri impossibili])"""
    persone, G = cfg["persone"], cal.giorni
    si, no, impossibili = 0, [], []
    for (p, i), d in sorted(desideri.items(), key=lambda v: (v[0][1], v[0][0])):
        g, t = G[i], griglia.get((p, i), "")
        voluto = "" if d == "R?" else d[:-1]
        if not g.lavorativo or (voluto == "S" and not g.notte):
            impossibili.append(f"{g.data:%d/%m/%Y} {persone[p]}: '{d}' in un giorno senza "
                               + ("notti" if g.lavorativo else "turni"))
            continue
        if t == voluto:
            si += 1
        else:
            fatto = t or "riposo"
            no.append(f"{g.data:%d/%m/%Y} {persone[p]}: chiedeva '{d}', ha {fatto}")
    return si, no, impossibili


def spiega_scoperto(cal, cfg, griglia, fissi, i, nome, contesto=None):
    """Regola 12 / avvisi: perche in un giorno mancano (o sono in piu) mattine, pomeriggi o notti.
    Conta chi non poteva coprire il turno e per quale motivo. -> testo"""
    persone, G = cfg["persone"], cal.giorni
    g, nP = G[i], len(persone)
    contesto = contesto or {}
    cod = {p: griglia.get((p, i), "") for p in range(nP)}
    assenti = [f"{persone[p]} ({cod[p]})" for p in range(nP) if cod[p] in ASSENZE]
    fissi_giorno = [f"{persone[p]} {fissi[p, i]}" for p in range(nP) if fissi.get((p, i)) in ("M", "P", "S", "MP", PS)]
    di_notte = [persone[p] for p in range(nP) if notte(cod[p])]
    ieri = {p: griglia.get((p, i - 1), "") if i > 0 else contesto.get((p, 1), "") for p in range(nP)}
    dopo_notte = [persone[p] for p in range(nP) if notte(ieri[p])]
    riposo = [persone[p] for p in range(nP) if cod[p] == ""]
    vm, vp, vs = voluti(cfg, g)
    servono = vm + vp + vs
    presenti = nP - len(assenti)
    parti = []
    if nome.endswith("in piu"):
        parti.append(f"turni scritti a mano quel giorno: {', '.join(fissi_giorno) or 'nessuno'}")
    else:
        parti.append(f"presenti {presenti} su {nP} per {servono} turni ({vm} M + "
                     f"{vp} P" + (f" + {vs} notti" if vs else "")
                     + "; una lunga copre M e P)")
        if assenti:
            parti.append(f"assenti: {', '.join(assenti)}")
        if di_notte:
            parti.append(f"di notte: {', '.join(di_notte)}")
        if dopo_notte and nome == "mattine":
            parti.append(f"dopo la notte devono fare il pomeriggio: {', '.join(dopo_notte)}")
        if fissi_giorno:
            parti.append(f"turni scritti a mano: {', '.join(fissi_giorno)}")
        if riposo:
            parti.append(f"a riposo per le altre regole (stesso turno del giorno prima, settimane alterne, "
                         f"sottogruppi): {', '.join(riposo)}")
    return "; ".join(parti)


def pareggio(cal, cfg, griglia, iniziali=None):
    """Regola 10: ore e notti per anno dentro ogni gruppo, come le conta il calcolo
    (un'assenza in un giorno con turni vale una mattina). iniziali: {p: {"M", "P", "S", "MP",
    "assenze": volte}} dei mesi dello stesso anno prima del periodo (si aggiungono al primo anno).
    -> [(anno, gruppo, {p: ore}, {p: notti})]"""
    persone, nA = cfg["persone"], cfg["gruppo_A"]
    ore, G = cfg["ore"], cal.giorni
    iniziali = iniziali or {}
    vuoto = {"M": 0, "P": 0, "S": 0, "MP": 0, "assenze": 0}
    risultato = []
    primo_anno = G[0].data.year
    for anno in sorted({g.data.year for g in G}):
        giorni = [i for i, g in enumerate(G) if g.data.year == anno]
        for nome, gruppo in (("A", range(nA)), ("B", range(nA, len(persone)))):
            if not gruppo:
                continue
            h, n = {}, {}
            for p in gruppo:
                cod = [(griglia.get((p, i), ""), G[i].lavorativo) for i in giorni]
                h[p] = sum(ore.get(c, 0) + (ore["M"] if c in ASSENZE and lav else 0) for c, lav in cod)
                n[p] = sum(notte(c) for c, _ in cod)
                if anno == primo_anno:
                    t = iniziali.get(p, vuoto)
                    h[p] += sum(t[s] * ore[s] for s in ("M", "P", "S", "MP")) + t["assenze"] * ore["M"]
                    n[p] += t["S"]
            risultato.append((anno, nome, h, n))
    return risultato
