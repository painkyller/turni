# Turni

Programma per Windows che calcola i turni di lavoro di un reparto per un anno intero, rispettando un insieme di regole (copertura giornaliera, notti, turni lunghi, settimane alterne, sottogruppi, mansioni a rotazione, pareggio delle ore).

- **Python** + **[OR-Tools CP-SAT](https://developers.google.com/optimization)** per il calcolo
- **openpyxl** per i file Excel (richieste in entrata, turni calcolati in uscita)
- **tkinter** per la finestra
- **PyInstaller** per creare `Turni.exe`

## Come funziona

1. In `Richieste.xlsx` si scrivono solo le decisioni fisse: ferie, permessi, turni obbligati, oppure richieste "se possibile" (`M?`, `P?`, `S?`, `MP?`, `R?`).
2. Il programma calcola un mese alla volta, guardando avanti di una settimana, e scrive `Turni.xlsx`: un foglio per mese, riepilogo annuale e avvisi.
3. Un controllo indipendente (`verifica.py`) rilegge il risultato e segnala ogni regola non rispettata. Se un mese è impossibile, il programma indica quali richieste sono in conflitto.

Le regole complete sono in [`LEGGIMI.txt`](LEGGIMI.txt) e in `sorgenti/regole.py`.

## Avvio dai sorgenti

```
pip install ortools openpyxl
python sorgenti/turni.py
```

Al primo avvio viene creato `config.json` con persone e impostazioni di esempio, modificabili dalla finestra *Impostazioni*.
Per creare l'eseguibile: `sorgenti\Crea Turni.exe.bat` (richiede `pyinstaller`).

`sorgenti/upx/upx.exe` è [UPX](https://upx.github.io/), distribuito con la sua licenza (`sorgenti/upx/LICENSE`).

## Licenza

[PolyForm Noncommercial 1.0.0](LICENSE): puoi guardare, usare e modificare il codice per scopi
personali, di studio o non commerciali. **L'uso commerciale (vendere il programma o usarlo in un
prodotto o servizio a pagamento) non è permesso** senza il consenso scritto dell'autore:
contattami tramite GitHub ([painkyller](https://github.com/painkyller)).

Le librerie usate restano sotto le loro licenze.
