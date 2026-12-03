"""Regola 16: mansioni blu, verde e arancione nei sottogruppi A-1 e A-2 del gruppo A.

Si assegnano DOPO il calcolo dei turni (non li cambiano):
- valgono solo per chi fa mattina (M) o pomeriggio (P) nel gruppo A; lunghe, notti, assenze
  e gruppo B non hanno mansione;
- ogni giorno, in ogni sottogruppo (A-1 persone 1-5, A-2 persone 6-10), tra chi fa lo stesso
  turno c'e UNA persona blu, UNA verde e UNA arancione; gli altri hanno mansione LIBERA;
- rotazione su tutti e 5, un passo per ogni giorno lavorato:
  blu -> verde -> arancione -> libera -> libera -> blu ...
  (con il sottogruppo al completo ogni giorno si coprono esattamente i 3 colori + 2 liberi).
  Se qualcuno manca (lunga, notte, assenza) e un colore resterebbe scoperto, lo prende chi e
  libero e lo ha fatto meno volte; se un colore e doppio, chi lo ha fatto piu volte passa a libera.
"""
from regole import NOMI_SOTTOGRUPPI, squadre_A

MANSIONI = ("BLU", "VERDE", "ARANCIONE")
LIBERA = "LIBERA"
CICLO = MANSIONI + (LIBERA, LIBERA)      # 5 passi: 3 colori e 2 giorni di mansione libera


def assegna_mansioni(cal, nA, griglia):
    """-> ({(p, i): 'BLU' | 'VERDE' | 'ARANCIONE' | 'LIBERA'}, [avvisi])"""
    mansione, avvisi = {}, []
    passo = {}                           # p -> posizione nel CICLO dell'ultimo giorno lavorato
    fatte = {}                           # (p, mansione) -> volte
    for squadra in squadre_A(nA):
        for k, p in enumerate(squadra):  # partenza sfalsata: il primo giorno blu, verde, arancione, libera, libera
            passo[p] = (k - 1) % len(CICLO)

    def volte(p, m):
        return fatte.get((p, m), 0)

    for i, g in enumerate(cal.giorni):
        if not g.lavorativo:
            continue
        for nome, squadra in zip(NOMI_SOTTOGRUPPI, squadre_A(nA)):
            for turno in ("M", "P"):
                gruppo = [p for p in squadra if griglia.get((p, i)) == turno]
                if not gruppo:
                    continue
                nuovo = {p: (passo[p] + 1) % len(CICLO) for p in gruppo}          # rotazione
                scelta = {p: CICLO[nuovo[p]] for p in gruppo}
                for m in MANSIONI:                       # colore doppio: gli altri passano a libera
                    chi = sorted((p for p in gruppo if scelta[p] == m), key=lambda q: (volte(q, m), q))
                    for p in chi[1:]:
                        scelta[p] = LIBERA
                for m in MANSIONI:                       # colore scoperto: lo prende un libero
                    if m in scelta.values():
                        continue
                    liberi = [p for p in gruppo if scelta[p] == LIBERA]
                    if not liberi:
                        break
                    scelta[min(liberi, key=lambda q: (volte(q, m), q))] = m
                if len(gruppo) < len(MANSIONI):
                    avvisi.append(f"{g.data:%d/%m/%Y}: sottogruppo {nome} con solo {len(gruppo)} di {turno}, "
                                  f"non tutte le mansioni sono coperte")
                for p, m in scelta.items():
                    # il passo segue la mansione fatta davvero (libera: si resta nella parte libera del ciclo)
                    passo[p] = CICLO.index(m) if m != LIBERA else (nuovo[p] if CICLO[nuovo[p]] == LIBERA else 3)
                    mansione[p, i] = m
                    fatte[p, m] = volte(p, m) + 1
    return mansione, avvisi
