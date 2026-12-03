@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Ricrea Turni.exe (e la cartella _internal) nella cartella sopra, dal codice di questa cartella.
rem Serve Python 3.15 con:  pip install --pre ortools openpyxl pyinstaller
rem Versione leggera: di OR-Tools entra solo il risolutore usato, pandas e sostituito da
rem finto_pandas.py, e si tolgono le parti di Python, Tcl e numpy che il programma non usa.
rem Delle DLL di OR-Tools entrano solo quelle che servono al risolutore CP-SAT.
rem Se c'e sorgenti\upx\upx.exe le DLL vengono compresse (circa 56 MB invece di 107).
set PY=%LOCALAPPDATA%\Programs\Python\Python315\python.exe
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
  --runtime-hook finto_pandas.py --exclude-module finto_pandas --exclude-module pandas ^
  --exclude-module sqlite3 --exclude-module ssl --exclude-module _ssl --exclude-module _hashlib ^
  --exclude-module unittest --exclude-module pydoc ^
  --exclude-module numpy.random --exclude-module numpy.fft --exclude-module numpy.polynomial ^
  --exclude-module numpy.f2py --exclude-module numpy.testing --exclude-module numpy.ma ^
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
rem compressione UPX (facoltativa); vcruntime e msvcp non si toccano
if exist "upx\upx.exe" (
  echo Comprimo le DLL con UPX ...
  for /r "%TMPB%\dist\Turni\_internal" %%F in (*.dll *.pyd) do (
    echo %%~nxF | findstr /i "vcruntime msvcp" >nul || "upx\upx.exe" -q --best "%%F" >nul 2>&1
  )
)
if exist "..\_internal" rmdir /s /q "..\_internal"
copy /y "%TMPB%\dist\Turni\Turni.exe" "..\Turni.exe" >nul
xcopy /e /i /q /y "%TMPB%\dist\Turni\_internal" "..\_internal" >nul
rmdir /s /q "%TMPB%"
echo Fatto: Turni.exe aggiornato nella cartella sopra (%~dp0..).
if not "%1"=="nopause" pause
