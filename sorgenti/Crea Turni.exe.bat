@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Turni (grafica Qt / PySide6). Ricrea Turni.exe (e la cartella _internal) nella cartella sopra, dal codice di questa cartella.
rem Serve Python 3.15 con:  pip install --pre ortools openpyxl pyinstaller PySide6-Essentials
rem Versione leggera: di OR-Tools entra solo il risolutore usato, pandas e sostituito da
rem finto_pandas.py, e si tolgono le parti di Python, Tcl e numpy che il programma non usa
rem (anche Pillow: openpyxl lo usa solo per le immagini, che il programma non scrive).
rem Delle DLL di OR-Tools entrano solo quelle che servono al risolutore CP-SAT.
set PY=C:\Claude\tools\python\python.exe
if not exist "%PY%" set PY=python
tasklist /fi "imagename eq Turni.exe" | find /i "Turni.exe" >nul
if not errorlevel 1 (
  echo ERRORE: Turni.exe e aperto. Chiudi il programma e riprova.
  if not "%1"=="nopause" pause
  exit /b 1
)
set TMPB=%TEMP%\turni_build
if not exist "%TMPB%" mkdir "%TMPB%"
"%PY%" -c "import ortools,os;print(os.path.dirname(ortools.__file__))" > "%TMPB%\ortools.txt"
set /p ORT=<"%TMPB%\ortools.txt"
echo Creo Turni.exe ...
"%PY%" -m PyInstaller --noconfirm --clean --onedir --windowed --name Turni ^
  --exclude-module tkinter --exclude-module _tkinter --exclude-module PySide6.QtTest ^
  --runtime-hook finto_pandas.py --exclude-module finto_pandas --exclude-module pandas ^
  --exclude-module sqlite3 --exclude-module ssl --exclude-module _ssl --exclude-module _hashlib ^
  --exclude-module unittest --exclude-module pydoc ^
  --exclude-module numpy.random --exclude-module numpy.fft --exclude-module numpy.polynomial ^
  --exclude-module numpy.f2py --exclude-module numpy.testing --exclude-module numpy.ma ^
  --exclude-module PIL --exclude-module asyncio --exclude-module multiprocessing ^
  --exclude-module concurrent --exclude-module email --exclude-module http --exclude-module urllib ^
  --exclude-module tarfile --exclude-module _pydecimal ^
  --exclude-module ipaddress --exclude-module statistics ^
  --exclude-module unicodedata ^
  --exclude-module bz2 --exclude-module _bz2 --exclude-module lzma --exclude-module _lzma ^
  --exclude-module compression.zstd --exclude-module _zstd ^
  --add-binary "%ORT%\.libs\ortools_core.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\abseil_dll.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\libprotobuf.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\libutf8_validity.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\highs.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\libscip.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\re2.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\bz2.dll;ortools\.libs" ^
  --add-binary "%ORT%\.libs\z.dll;ortools\.libs" ^
  --distpath "%TMPB%\dist" --workpath "%TMPB%\work" --specpath "%TMPB%" turni.py
if errorlevel 1 (
  echo ERRORE: Turni.exe non creato.
  if not "%1"=="nopause" pause
  exit /b 1
)
rem fusi orari e traduzioni di Tcl: la finestra non li usa (con Tcl 9 sono dentro le DLL e non ci sono)
if exist "%TMPB%\dist\Turni\_internal\_tcl_data\tzdata" rmdir /s /q "%TMPB%\dist\Turni\_internal\_tcl_data\tzdata"
if exist "%TMPB%\dist\Turni\_internal\_tcl_data\msgs" rmdir /s /q "%TMPB%\dist\Turni\_internal\_tcl_data\msgs"
rem Qt: OpenGL software e traduzioni di Qt non servono alla finestra
if exist "%TMPB%\dist\Turni\_internal\PySide6\opengl32sw.dll" del /q "%TMPB%\dist\Turni\_internal\PySide6\opengl32sw.dll"
if exist "%TMPB%\dist\Turni\_internal\PySide6\translations" rmdir /s /q "%TMPB%\dist\Turni\_internal\PySide6\translations"
rem niente compressione UPX: occupa di piu ma il programma e il calcolo partono prima
if exist "..\_internal" rmdir /s /q "..\_internal"
copy /y "%TMPB%\dist\Turni\Turni.exe" "..\Turni.exe" >nul
if exist "..\Turni2.exe" del /q "..\Turni2.exe"
xcopy /e /i /q /y "%TMPB%\dist\Turni\_internal" "..\_internal" >nul
rmdir /s /q "%TMPB%"
echo Fatto: Turni.exe aggiornato nella cartella sopra (%~dp0..).
if not "%1"=="nopause" pause
