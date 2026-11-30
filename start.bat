@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "ERRORLEVEL="
cd /d "%~dp0" || exit /b 1
rem A probe must not trigger an implicit install by either Windows py launcher.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "PROBE=import sys, tkinter, venv, ensurepip; sys.exit(sys.version_info[:2] < (3, 10))"
if exist ".venv\Scripts\pythonw.exe" (
  ".venv\Scripts\python.exe" -I -c "%PROBE%" >nul 2>nul
  if not errorlevel 1 goto dependencies
)
call :findpython
if not errorlevel 1 goto createenv
echo Kein nutzbares Python 3.10+ mit Tcl/Tk gefunden.
where.exe winget.exe >nul 2>nul || goto manual
choice /c JN /m "Python 3.13 per WinGet fuer dein Benutzerkonto installieren?"
if not "%errorlevel%"=="1" exit /b 0
winget.exe install --exact --id Python.Python.3.13 --source winget --scope user --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto manual
call :findpython
if errorlevel 1 goto manual
:createenv
"%PYEXE%" %PYARGS% -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -c "import tkinter, tkinterdnd2, ezdxf; from PIL.Image import Resampling" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install ezdxf tkinterdnd2 "Pillow>=9.1"
  if errorlevel 1 goto failed
)
rem Start the GUI independently so Explorer's temporary console can close.
if not exist ".venv\Scripts\pythonw.exe" goto failed
if not exist "x3p_gui.py" goto failed
start "" ".venv\Scripts\pythonw.exe" "x3p_gui.py"
if not errorlevel 1 exit /b 0
:failed
echo Start fehlgeschlagen. Bitte Python 3 mit Tcl/Tk installieren.
echo Zur ersten Installation der Bibliotheken wird Internet benoetigt.
pause
exit /b 1

:manual
echo Python konnte nicht bereitgestellt werden. Bitte Python 3 mit Tcl/Tk von
echo https://www.python.org/downloads/windows/ installieren und start.bat neu starten.
pause
exit /b 1

:findpython
set "PYARGS="
set "PYEXE=py.exe"
py.exe -3 -I -c "%PROBE%" >nul 2>nul
if not errorlevel 1 (
  set "PYARGS=-3"
  exit /b 0
)
rem WinGet's per-user install may not be on this cmd process's PATH yet.
set "PYEXE=%LocalAppData%\Programs\Python\Python313\python.exe"
if exist "%PYEXE%" (
  "%PYEXE%" -I -c "%PROBE%" >nul 2>nul
  if not errorlevel 1 exit /b 0
)
set "PYEXE=python.exe"
python.exe -I -c "%PROBE%" >nul 2>nul
exit /b %errorlevel%
