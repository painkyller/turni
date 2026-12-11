"""Chiude in Excel i file che il programma deve scrivere (prima salva le modifiche fatte in Excel)."""
import os
import subprocess
import time

_PS = r"""
$ErrorActionPreference = 'Stop'
foreach ($f in $env:TURNI_FILE_EXCEL -split '\|') {
    try {
        $w = [Runtime.InteropServices.Marshal]::BindToMoniker($f)     # il file aperto in Excel
        $x = $w.Application
        if (-not $w.Saved) { $w.Save() }
        $w.Close($false)
        if ($x.Workbooks.Count -eq 0) { $x.Quit() }
    } catch { }
}
"""


def _bloccato(f):
    try:
        open(f, "r+b").close()
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def chiudi_in_excel(*files):
    """Se uno dei file è aperto in Excel lo salva e lo chiude (Excel si chiude se resta senza file).
    -> True se ora nessuno è più aperto"""
    aperti = [os.path.abspath(f) for f in files if f and os.path.exists(f) and _bloccato(f)]
    if not aperti:
        return True
    env = dict(os.environ, TURNI_FILE_EXCEL="|".join(aperti))
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS], env=env,
                       timeout=30, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    for _ in range(30):                 # Excel libera il file qualche istante dopo
        if not any(_bloccato(f) for f in aperti):
            return True
        time.sleep(0.1)
    return False
