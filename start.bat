@echo off
setlocal
cd /d "%~dp0" || exit /b 1
rem Keep GUI dependencies local to this checkout.
if exist ".venv\Scripts\python.exe" goto dependencies
py -3 -m venv .venv 2>nul || python -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -c "import tkinter, tkinterdnd2, ezdxf; from PIL.Image import Resampling" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install ezdxf tkinterdnd2 "Pillow>=9.1"
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" x3p_gui.py
if not errorlevel 1 exit /b 0
:failed
echo Start fehlgeschlagen. Bitte Python 3 mit Tcl/Tk installieren.
echo Zur ersten Installation der Bibliotheken wird Internet benoetigt.
pause
exit /b 1
