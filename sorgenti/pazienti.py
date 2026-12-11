"""Pazienti per turno (mattina, pomeriggio, notte) giorno per giorno -> infermieri che servono.

Si scrivono nella tabella "Modifica i turni a mano" (colonne Paz M, Paz P, Paz S) e stanno in
Pazienti.json. Infermieri = pazienti diviso "pazienti_per_infermiere" (4), arrotondato per eccesso:
17 pazienti -> 5 infermieri, 13 -> 4. Nei giorni (o turni) senza pazienti scritti valgono i numeri
delle Impostazioni (mattine / pomeriggi / notti al giorno).
"""
import json
import math
import os

FILE = "Pazienti.json"
TURNI_PAZIENTI = ("M", "P", "S")


def leggi(percorso):
    """-> {'2027-03-02': {'M': 17, 'P': 13, 'S': 8}} (vuoto se il file non c'è o è rovinato)."""
    try:
        with open(percorso, encoding="utf-8") as f:
            grezzi = json.load(f).get("pazienti", {})
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
    dati = {}
    for d, v in grezzi.items() if isinstance(grezzi, dict) else ():
        if not isinstance(v, dict):
            continue
        giorno = {}
        for t, n in v.items():          # un numero rovinato si salta, gli altri restano
            try:
                if t in TURNI_PAZIENTI and int(n) >= 0:
                    giorno[t] = int(n)
            except (ValueError, TypeError):
                pass
        if giorno:
            dati[d] = giorno
    return dati


def salva(percorso, dati):
    dati = {d: v for d, v in sorted(dati.items()) if v}
    tmp = percorso + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"versione": 1, "pazienti": dati}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, percorso)


def infermieri(pazienti, per_infermiere):
    return math.ceil(pazienti / per_infermiere) if pazienti > 0 else 0


def applica(cfg, cal, dati):
    """Mette in ogni giorno del calendario i pazienti (g.pazienti) e gli infermieri che servono (g.voluti)."""
    per = cfg["pazienti_per_infermiere"]
    base = (cfg["mattine_al_giorno"], cfg["pomeriggi_al_giorno"], cfg["notti_al_giorno"])
    for g in cal.giorni:
        paz = dati.get(g.data.isoformat(), {}) if g.lavorativo else {}
        g.pazienti = dict(paz)
        if paz:
            g.voluti = tuple(infermieri(paz[t], per) if t in paz else base[k]
                             for k, t in enumerate(TURNI_PAZIENTI))
        else:
            g.voluti = None
