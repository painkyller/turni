# Turni – programma per calcolare i turni di lavoro di un reparto

**Turni** è un programma per Windows che **calcola in automatico i turni del personale** di un reparto per un anno intero (mattina, pomeriggio, sera/notte e turni lunghi), rispettando le regole del reparto e pareggiando le ore tra le persone.

Pensato per chi organizza i turni di **infermieri, OSS e personale sanitario** (reparti ospedalieri, centri dialisi, RSA, cliniche), ma adatto a qualsiasi squadra che lavora su turni. Funziona in italiano e in inglese.

**È già usato da coordinatori infermieristici, che lo ritengono un ottimo strumento per organizzare i turni del proprio reparto.**

> *English: Turni is a Windows program that automatically builds a full year of work shifts for a hospital ward or any shift-based team, following the ward's rules and balancing hours. Available in Italian and English. Already used by nurse coordinators, who find it an excellent tool.*

## Perché usarlo

- **Niente più turni fatti a mano su Excel**: il programma calcola l'anno in pochi minuti.
- **Le regole sono sempre rispettate**: ogni turno viene ricontrollato e ogni regola non rispettata viene segnata in rosso, con il motivo.
- **Ore e notti pareggiate**: il carico di lavoro è distribuito in modo equo durante l'anno.
- **Assenze improvvise**: il programma propone chi può sostituire e ricalcola solo il mese che serve, cambiando il meno possibile.

## Cosa fa

- **Calcolo automatico dei turni** per tutto il periodo scelto, un mese alla volta.
- **Ferie, permessi (anche legge 104), visite mediche e turni fissi** si scrivono direttamente nella tabella; si possono indicare anche desideri "se possibile".
- **Modifica a mano** con controllo immediato delle regole: celle rosse dove qualcosa non va, annulla con Ctrl+Z, salvataggio automatico.
- **Chi può sostituire?** e **Scambia con...**: proposte di sostituzione e controllo degli scambi tra due persone.
- **File Excel** pronti: `Turni <anno>.xlsx` con un foglio per mese, riepilogo annuale e avvisi, più un file per ogni mese da stampare o inviare.
- **Calendari per il telefono** (uno per persona) da mandare per email, Teams o WhatsApp.
- **Mansioni a rotazione** assegnate in automatico dopo il calcolo.
- **Gestione pazienti**: dal numero di pazienti per turno calcola quanti infermieri servono.
- **Pagina del coordinatore**, separata dagli altri turni.

## Regole che può rispettare

Si impostano dal programma, senza toccare codice:

- quante persone servono ogni giorno per mattina, pomeriggio e sera;
- in quali giorni c'è il turno di sera/notte e quante sere al mese a persona;
- turni lunghi, settimane alterne, mai lo stesso turno due giorni di fila;
- gruppi e sottogruppi di personale (chi lavora sempre insieme);
- giorni di chiusura e feste in più (es. il patrono);
- pareggio delle ore sull'anno.

## Requisiti

- PC con **Windows 10 o 11 a 64 bit**.
- Nessuna installazione e nessun programma in più: basta estrarre la cartella.
- Excel o un programma compatibile solo per aprire i file creati.

## Come si scarica

1. Apri la pagina delle [versioni](https://github.com/painkyller/turni/releases/latest) e scarica **Turni.zip**.
2. Estrai **tutta la cartella** e apri `Turni.exe` (da solo non basta: servono anche i file in `_internal`).

Gli aggiornamenti si fanno dal programma, con **"Aggiorna programma"**: i tuoi dati non vengono toccati.

Le istruzioni complete sono in [`LEGGIMI.txt`](LEGGIMI.txt).

## Domande frequenti

**Serve internet?** No, il programma funziona senza. Internet serve solo per controllare gli aggiornamenti.

**I dati del personale vanno online?** No: nomi, turni e richieste restano solo sul PC.

**Posso correggere i turni dopo il calcolo?** Sì, cella per cella. Le modifiche a mano restano anche quando ricalcoli.

**Quanto ci mette?** Il calcolo dell'anno richiede qualche minuto; un solo mese pochi secondi.

## Prova gratuita e licenza

Copyright (c) 2026 Vincenzo Giordano. Tutti i diritti riservati.

**Italiano:** prova gratuita di 10 giorni per tutti. Poi per calcolare e modificare i turni serve un codice di attivazione da chiedere all'autore: gratuito per uso personale; per lavoro (aziende, enti, strutture sanitarie, associazioni e professionisti) con una licenza a pagamento o un permesso scritto. Finita la prova, senza codice si vede e si salva solo il mese dopo quello della scadenza. Non si può vendere, ridistribuire o modificare senza il consenso scritto dell'autore. Scaricandolo accetti la [licenza completa](LICENSE).

**English:** 10-day free trial for everyone. After that, calculating and editing shifts requires an activation code from the author: free for personal use; for work (companies, public bodies, healthcare facilities, associations and professionals) with a paid licence or written permission. Once the trial is over, without a code only the month after the expiry month can be viewed and saved. It may not be sold, redistributed or modified without the author's written consent. By downloading it you accept the [full licence](LICENSE) (Italian and English).

Qui si trova solo il programma pronto all'uso: il codice sorgente non è pubblico. Le librerie di altri autori restano sotto le loro licenze.

## Contatti

Per un codice di attivazione, una licenza per la tua struttura o un permesso / For a code, a licence or permission: **strizzologiordano@gmail.com**

I turni calcolati vanno sempre controllati da chi è responsabile del reparto.
