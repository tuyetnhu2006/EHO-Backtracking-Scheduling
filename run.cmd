@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "CHECK=import sys; sys.exit(sys.version_info < (3, 11))"
set "MODE=--desktop"
if /i "%~1"=="--web" set "MODE="
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto ready

set "PY=py -3"
py -3 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto setup
for %%P in ("%LOCALAPPDATA%\Python\bin\python.exe" "python" "python3") do (
    "%%~P" -c "%CHECK%" >nul 2>&1
    if not errorlevel 1 (
        set PY="%%~P"
        goto setup
    )
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python*" "%LOCALAPPDATA%\Python\pythoncore-*") do (
    "%%~D\python.exe" -c "%CHECK%" >nul 2>&1
    if not errorlevel 1 (
        set PY="%%~D\python.exe"
        goto setup
    )
)
echo Install Python 3.11 or newer from https://www.python.org/downloads/ then reopen run.cmd.
goto failed

:setup
if not defined MODE goto launch
if exist ".venv" (
    echo Existing .venv is unavailable or too old. Check its Python version.
    goto failed
)
echo Preparing the desktop environment...
%PY% -m venv .venv || goto failed
set "PY=.venv\Scripts\python.exe"

:ready
if not defined MODE goto launch
if not defined QTWEBENGINE_CHROMIUM_FLAGS set "QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu"
%PY% -c "from PyQt6.QtWebEngineWidgets import QWebEngineView; import qtawesome" >nul 2>&1
if not errorlevel 1 goto launch
echo Installing desktop packages. Internet access is required for the first run.
%PY% -m pip install --disable-pip-version-check -r requirements-desktop.txt || goto failed

:launch
%PY% -B gui\algorithm_view.py %MODE%
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
