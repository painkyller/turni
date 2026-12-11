"""Aggiornamento online di Turni.exe dalle "release" di GitHub (repository painkyller/turni).

Si aggiorna SOLO il programma (Turni.exe, la cartella _internal e LEGGIMI.txt): config.json, Richieste.xlsx,
Turni.xlsx, Mesi e la memoria dei calcoli non si toccano mai.
Per scaricare si usa curl.exe di Windows (c'e da Windows 10): Turni.exe non contiene la parte HTTPS di Python.
Per pubblicare una versione: cambiare VERSIONE, ricreare Turni.exe e mettere su GitHub una release con tag
"v<VERSIONE>" e allegato Turni.zip (dentro: Turni.exe, _internal, LEGGIMI.txt).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

VERSIONE = "2.0.0"
INDIRIZZO = "https://api.github.com/repos/painkyller/turni/releases/latest"
ALLEGATO = "Turni.zip"
_SENZA_FINESTRA = 0x08000000          # CREATE_NO_WINDOW: curl non apre la finestra nera


class ErroreAggiornamento(Exception):
    pass


def numero(versione):
    """'v1.2.10' -> (1, 2, 10), per confrontare le versioni."""
    parti = []
    for p in str(versione).strip().lstrip("vV").split("."):
        cifre = "".join(ch for ch in p if ch.isdigit())
        parti.append(int(cifre) if cifre else 0)
    return tuple(parti + [0] * (3 - len(parti)))


def _curl(*argomenti, secondi=15):
    curl = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
    if not os.path.exists(curl):
        curl = shutil.which("curl") or ""
    if not curl:
        raise ErroreAggiornamento("su questo computer manca curl.exe (serve Windows 10 o piu recente)")
    try:
        r = subprocess.run([curl, "-sSfL", "--max-time", str(secondi), "-H", "User-Agent: Turni-aggiornamento",
                            *argomenti], capture_output=True, creationflags=_SENZA_FINESTRA)
    except OSError as e:
        raise ErroreAggiornamento(f"non riesco ad avviare curl ({e})")
    if r.returncode:
        errore = r.stderr.decode("utf-8", "replace").strip()
        if "404" in errore:
            raise ErroreAggiornamento("su GitHub non c'e ancora nessuna versione pubblicata")
        raise ErroreAggiornamento("non riesco a collegarmi a internet o a GitHub"
                                  + (f" ({errore[:150]})" if errore else ""))
    return r.stdout


def cerca():
    """-> (versione, indirizzo dello zip, note) se c'e una versione piu nuova, altrimenti None."""
    indirizzo = os.environ.get("TURNI_AGGIORNAMENTI", INDIRIZZO)     # per le prove
    try:
        dati = json.loads(_curl("-H", "Accept: application/vnd.github+json", indirizzo, secondi=10))
        versione = dati["tag_name"]
    except (ValueError, KeyError, TypeError):
        raise ErroreAggiornamento("risposta di GitHub non comprensibile")
    if numero(versione) <= numero(VERSIONE):
        return None
    zip_ = next((a.get("browser_download_url") for a in dati.get("assets", []) if a.get("name") == ALLEGATO), None)
    if not zip_:
        raise ErroreAggiornamento(f"la versione {versione} su GitHub non ha il file {ALLEGATO}")
    return versione.lstrip("vV"), zip_, str(dati.get("body") or "").strip()


def cartella_programma():
    if not getattr(sys, "frozen", False):
        raise ErroreAggiornamento("l'aggiornamento automatico funziona solo con Turni.exe (non dai sorgenti)")
    return os.path.dirname(os.path.abspath(sys.executable))


def prepara(zip_):
    """Scarica e controlla la nuova versione, poi scrive lo script che la installa quando il programma
    e chiuso. -> percorso dello script da lanciare (con avvia_installazione) subito prima di chiudere."""
    cartella = cartella_programma()
    prova = os.path.join(cartella, "_prova_scrittura.tmp")
    try:
        open(prova, "w").close()
        os.remove(prova)
    except OSError:
        raise ErroreAggiornamento(f"non posso scrivere nella cartella del programma ({cartella})")
    lavoro = tempfile.mkdtemp(prefix="turni_aggiornamento_")
    try:
        file_zip = os.path.join(lavoro, ALLEGATO)
        _curl("-o", file_zip, zip_, secondi=600)
        nuovo = os.path.join(lavoro, "nuovo")
        try:
            with zipfile.ZipFile(file_zip) as z:
                if z.testzip() is not None:
                    raise ErroreAggiornamento("il file scaricato e rovinato: riprova")
                for nome in z.namelist():                       # niente percorsi fuori dalla cartella
                    if nome.startswith(("/", "\\")) or ".." in nome.replace("\\", "/").split("/"):
                        raise ErroreAggiornamento("il file scaricato non e valido")
                z.extractall(nuovo)
        except zipfile.BadZipFile:
            raise ErroreAggiornamento("il file scaricato non e valido: riprova")
        os.remove(file_zip)
        if not (os.path.isfile(os.path.join(nuovo, "Turni.exe")) and os.path.isdir(os.path.join(nuovo, "_internal"))):
            raise ErroreAggiornamento("nel file scaricato mancano Turni.exe o la cartella _internal")
        script = os.path.join(lavoro, "installa.bat")
        import ctypes
        codifica = f"cp{ctypes.windll.kernel32.GetOEMCP()}"          # cmd legge i .bat nella codifica OEM
        try:
            with open(script, "w", encoding=codifica, newline="\r\n") as f:
                f.write(_SCRIPT.format(pid=os.getpid(), app=cartella, nuovo=nuovo, lavoro=lavoro))
        except UnicodeEncodeError:
            raise ErroreAggiornamento(f"il percorso del programma ha caratteri speciali ({cartella})")
        return script
    except BaseException:
        shutil.rmtree(lavoro, ignore_errors=True)
        raise


def avvia_installazione(script):
    """Lancia lo script (aspetta che Turni.exe si chiuda, sostituisce i file e lo riapre)."""
    subprocess.Popen(["cmd.exe", "/c", script], creationflags=_SENZA_FINESTRA | 0x00000200,   # nuovo gruppo
                     close_fds=True, cwd=os.path.dirname(script))


# Se qualcosa va storto rimette la versione di prima. Nel log in %TEMP% resta traccia dell'ultimo aggiornamento.
_SCRIPT = r"""@echo off
set LOG=%TEMP%\turni_aggiornamento.log
echo Aggiornamento del %DATE% %TIME% > "%LOG%"
:attesa
tasklist /fi "PID eq {pid}" /nh | find " {pid} " >nul && (ping -n 2 127.0.0.1 >nul & goto attesa)
ping -n 2 127.0.0.1 >nul
cd /d "{app}" || goto fine
if exist "_internal_vecchio" rmdir /s /q "_internal_vecchio"
if exist "Turni_vecchio.exe" del /f /q "Turni_vecchio.exe"
ren "_internal" "_internal_vecchio" || (echo non riesco a spostare _internal >> "%LOG%" & goto riapri)
ren "Turni.exe" "Turni_vecchio.exe" || (echo non riesco a spostare Turni.exe >> "%LOG%" & goto ripristina)
xcopy /e /i /q /y "{nuovo}\_internal" "_internal" >> "%LOG%" || goto ripristina
copy /y "{nuovo}\Turni.exe" "Turni.exe" >> "%LOG%" || goto ripristina
if exist "{nuovo}\LEGGIMI.txt" copy /y "{nuovo}\LEGGIMI.txt" "LEGGIMI.txt" >nul
rmdir /s /q "_internal_vecchio"
del /f /q "Turni_vecchio.exe"
echo aggiornato >> "%LOG%"
goto riapri
:ripristina
echo errore: rimetto la versione di prima >> "%LOG%"
if exist "_internal_vecchio" if exist "_internal" rmdir /s /q "_internal"
if exist "_internal_vecchio" ren "_internal_vecchio" "_internal"
if exist "Turni_vecchio.exe" if exist "Turni.exe" del /f /q "Turni.exe"
if exist "Turni_vecchio.exe" ren "Turni_vecchio.exe" "Turni.exe"
:riapri
start "" "{app}\Turni.exe"
:fine
cd /d "%TEMP%"
rmdir /s /q "{lavoro}"
"""
