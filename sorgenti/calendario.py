"""Giorni del periodo, festivita italiane e giorni di chiusura."""
from datetime import date, timedelta

from regole import GIORNI_NOTTE

MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio",
        "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]
MESI_BREVI = ["Gen", "Feb", "Mar", "Apr", "Mag", "Giu", "Lug", "Ago", "Set", "Ott", "Nov", "Dic"]
NOMI_GIORNI = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]


def pasqua(anno):
    """Domenica di Pasqua (algoritmo di Meeus/Jones/Butcher)."""
    a = anno % 19
    b, c = divmod(anno, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mese, giorno = divmod(h + l - 7 * m + 114, 31)
    return date(anno, mese, giorno + 1)


def feste_nazionali(anno):
    p = pasqua(anno)
    feste = {date(anno, 1, 1): "Capodanno", date(anno, 1, 6): "Epifania", p: "Pasqua",
             p + timedelta(days=1): "Lunedì dell'Angelo", date(anno, 4, 25): "Festa della Liberazione",
             date(anno, 5, 1): "Festa del Lavoro", date(anno, 6, 2): "Festa della Repubblica",
             date(anno, 8, 15): "Ferragosto", date(anno, 11, 1): "Ognissanti",
             date(anno, 12, 8): "Immacolata Concezione", date(anno, 12, 25): "Natale",
             date(anno, 12, 26): "Santo Stefano"}
    if anno >= 2026:
        feste[date(anno, 10, 4)] = "San Francesco d'Assisi"
    return feste


def nome_foglio(mese):
    return f"{MESI_BREVI[mese[1] - 1]} {mese[0]}"


class Giorno:
    def __init__(self, data, festa, chiuso, giorni_notte=GIORNI_NOTTE):
        self.data = data
        self.festa = festa
        self.chiuso = chiuso
        self.lavorativo = data.weekday() != 6 and not chiuso
        self.notte = self.lavorativo and data.weekday() in giorni_notte
        self.settimana = data - timedelta(days=data.weekday())     # lunedi della settimana
        self.mese = (data.year, data.month)
        self.nome = NOMI_GIORNI[data.weekday()]


class Calendario:
    def __init__(self, inizio, fine, chiusi=(), feste_extra=None, giorni_notte=GIORNI_NOTTE):
        """inizio, fine = (anno, mese); chiusi = {(giorno, mese)}; feste_extra = {(giorno, mese): nome};
        giorni_notte = giorni della settimana con le notti (0 = lunedi)"""
        feste_extra = feste_extra or {}
        primo = date(inizio[0], inizio[1], 1)
        ultimo = date(fine[0] + fine[1] // 12, fine[1] % 12 + 1, 1) - timedelta(days=1)
        feste = {}
        for anno in range(primo.year, ultimo.year + 1):
            feste.update(feste_nazionali(anno))
        self.giorni = []
        d = primo
        while d <= ultimo:
            gm = (d.day, d.month)
            self.giorni.append(Giorno(d, feste.get(d) or feste_extra.get(gm, ""), gm in set(chiusi), giorni_notte))
            d += timedelta(days=1)
        self.indice = {g.data: i for i, g in enumerate(self.giorni)}
        self.mesi = sorted({g.mese for g in self.giorni})

    def del_mese(self, mese):
        return [i for i, g in enumerate(self.giorni) if g.mese == mese]
