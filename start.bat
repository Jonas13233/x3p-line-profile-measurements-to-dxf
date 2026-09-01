@echo off
rem ============================================================
rem  x3p -> DXF Konverter - Ein-Klick fuer Windows
rem  Legt diese Datei (start.bat) + x3p_convert.py in EINEN
rem  Ordner neben test.x3p, dann einfach doppelklicken.
rem ============================================================
cd /d "%~dp0"
chcp 65001 >nul 2>nul
setlocal EnableDelayedExpansion

rem ---- Echtes Python finden ----
set "PY="
rem 1) py-Launcher (echtes Python bringt ihn mit, KEIN Store-Stub)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(0)" >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
rem 2) echtes python.exe suchen (Store-Stub in WindowsApps ausschliessen)
if not defined PY (
  for /f "usebackq delims=" %%p in (`where python 2^>nul`) do (
    echo %%p | findstr /i "WindowsApps" >nul 2>nul || set "PY=%%p"
  )
)
rem 3) Fallback: py falls kein Weg
if not defined PY where py >nul 2>nul && set "PY=py"

if not defined PY (
  echo.
  echo FEHLER: Kein echtes Python gefunden.
  echo.
  echo Das "test.x3p" ist da, aber Windows hat nur den leeren
  echo Microsoft-Store-Platzhalter fuer "python".
  echo.
  echo LOESUNG: Installiere echtes Python von
  echo   https://www.python.org/downloads/
  echo WICHTIG beim Setup: unten das Kaestchen
  echo   "Add Python to PATH"
  echo anhaaken, dann Install now.
  echo Danach dieses Skript erneut starten.
  echo.
  pause
  exit /b 1
)

echo Gefundene x3p-Dateien in diesem Ordner:
dir /b *.x3p 2>nul
echo.

rem ---- erste x3p-Datei nehmen ----
set "SRC="
for %%f in (*.x3p) do set SRC=%%f
if "%SRC%"=="" (
  echo FEHLER: Keine .x3p-Datei in diesem Ordner gefunden.
  pause
  exit /b 1
)

echo Konvertiere %SRC% ...
rem ezdxf sicherstellen (fuer valide, ODA-/Inventor-kompatibele DXF)
%PY% -m ezdxf 1>nul 2>nul
if errorlevel 1 (
  echo Installiere erforderliche Bibliothek "ezdxf" ...
  %PY% -m pip install --quiet ezdxf
  if errorlevel 1 (
    echo.
    echo FEHLER: ezdxf konnte nicht installiert werden. Bitte Internet pruefen.
    pause
    exit /b 1
  )
)
%PY% x3p_convert.py "%SRC%" --dxf --zh 1 --center --detrend
if errorlevel 1 (
  echo.
  echo Konvertierung fehlgeschlagen - siehe Meldung oben.
  pause
  exit /b 1
)

echo.
echo FERTIG! Ergebnis: %~nSRC.dxf  ^(gleicher Name wie die x3p-Datei^)
echo Oeffne die DXF z.B. in AutoCAD/Inventor/Fusion und speichere als .dwg.
echo.
pause