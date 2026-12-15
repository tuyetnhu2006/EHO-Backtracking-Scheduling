@echo off
setlocal
set "CHECK=import sys; sys.exit(sys.version_info < (3, 11))"
set "APP=%~dp0gui\algorithm_view.py"

py -3 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 (
    py -3 "%APP%"
    exit /b
)
for %%P in ("%USERPROFILE%\AppData\Local\Python\bin\python.exe" "python" "python3") do (
    "%%~P" -c "%CHECK%" >nul 2>&1
    if not errorlevel 1 (
        "%%~P" "%APP%"
        exit /b
    )
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python*" "%LOCALAPPDATA%\Python\pythoncore-*") do (
    "%%~D\python.exe" -c "%CHECK%" >nul 2>&1
    if not errorlevel 1 (
        "%%~D\python.exe" "%APP%"
        exit /b
    )
)
echo Python 3.11+ is required. Install Python from https://www.python.org/downloads/
echo Then open run.cmd again.
pause
exit /b 1
