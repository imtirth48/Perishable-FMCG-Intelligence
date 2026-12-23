@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
py -3.12 --version >nul 2>nul
if not errorlevel 1 set "PY_CMD=py -3.12"

if not defined PY_CMD (
    py -3.13 --version >nul 2>nul
    if not errorlevel 1 set "PY_CMD=py -3.13"
)

if not defined PY_CMD (
    py -3.11 --version >nul 2>nul
    if not errorlevel 1 set "PY_CMD=py -3.11"
)

if not defined PY_CMD (
    python --version >nul 2>nul
    if not errorlevel 1 set "PY_CMD=python"
)

if not defined PY_CMD goto no_python

%PY_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 goto old_python

if not exist ".venv\Scripts\python.exe" (
    echo Creating the project environment using %PY_CMD% ...
    %PY_CMD% -m venv .venv
    if errorlevel 1 goto failed
)

echo Installing or checking the required libraries...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo Starting FreshPulse - Perishable FMCG Intelligence...
echo Close this window to stop the app.
".venv\Scripts\python.exe" -m streamlit run app.py
goto end

:no_python
echo No suitable Python runtime was found.
echo Detected Python installations:
py --list
echo Install Python 3.12 from https://www.python.org/downloads/ and run this file again.
pause
goto end

:old_python
echo Python 3.11 or newer is required.
pause
goto end

:failed
echo Setup failed. Check your internet connection and try again.
pause

:end
endlocal
