# Turni

Programma per Windows che calcola i turni di lavoro di un reparto per un anno intero, rispettando un insieme di regole (copertura giornaliera, notti, turni lunghi, settimane alterne, sottogruppi, mansioni a rotazione, pareggio delle ore).

- **Python** + **[OR-Tools CP-SAT](https://developers.google.com/optimization)** per il calcolo
- **openpyxl** per i file Excel (richieste in entrata, turni calcolati in uscita)
- **Qt (PySide6)** per la finestra: barra laterale con pagine e comandi, turni da modificare a mano, pagina dei pazienti
- **PyInstaller** per creare `Turni.exe`

## Come funziona

1. In `Richieste.xlsx` si scrivono solo le decisioni fisse: ferie, permessi, turni obbligati, oppure richieste "se possibile" (`M?`, `P?`, `S?`, `MP?`, `R?`).
2. Il programma calcola un mese alla volta, guardando avanti di una settimana, e scrive `Turni.xlsx`: un foglio per mese, riepilogo annuale e avvisi.
3. Gli infermieri che servono si possono far dipendere dai pazienti di ogni turno (un infermiere ogni 4 pazienti), dalla pagina *Gestione pazienti*.
4. Assenze improvvise: "Chi può sostituire?" propone chi è a riposo e può fare il turno senza rompere regole; "Scambia" scambia i turni di due persone controllando le regole; "Calcola un solo mese" può cambiare il meno possibile i turni già fatti.
5. "Calendari per il telefono" crea un file `.ics` per persona, da aprire con Google Calendar, iPhone o Outlook.
6. Un controllo indipendente (`verifica.py`) rilegge il risultato e segnala ogni regola non rispettata. Se un mese è impossibile, il programma indica quali richieste sono in conflitto.

Le regole complete sono in [`LEGGIMI.txt`](LEGGIMI.txt) e in `sorgenti/regole.py`.

## Avvio dai sorgenti

```
pip install ortools openpyxl PySide6-Essentials
python sorgenti/turni.py
```

Al primo avvio viene creato `config.json` con persone e impostazioni di esempio, modificabili dalla finestra *Impostazioni*.
Per creare l'eseguibile: `sorgenti\Crea Turni.exe.bat` (richiede `pyinstaller`).
Il programma si aggiorna da solo dalle [release](https://github.com/painkyller/turni/releases) di questo repository.

## Licenza

[PolyForm Noncommercial 1.0.0](LICENSE): puoi guardare, usare e modificare il codice per scopi
personali, di studio o non commerciali. **L'uso commerciale (vendere il programma o usarlo in un
prodotto o servizio a pagamento) non è permesso** senza il consenso scritto dell'autore:
contattami tramite GitHub ([painkyller](https://github.com/painkyller)).

Le librerie usate restano sotto le loro licenze.
