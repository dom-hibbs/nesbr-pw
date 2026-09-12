@echo off
setlocal

cd /d "%~dp0"
if not exist "data\logs" mkdir "data\logs"
set LOGFILE=data\logs\setup.log

echo ==== %date% %time% ==== > "%LOGFILE%"

py -3.12 --version >nul 2>&1
if errorlevel 1 (
    echo Could not find Python 3.12. Install it from python.org
    echo Check "Add python.exe to PATH" during setup, then run this again.
    echo Other Python versions installed alongside it are fine.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo Setting up for the first time - this can take a few minutes...
    py -3.12 -m venv .venv >> "%LOGFILE%" 2>&1
    if errorlevel 1 (
        echo.
        echo FAILED to create the Python environment. Details were saved to %LOGFILE%
        type "%LOGFILE%"
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo Installing required packages - this can take a few minutes the first time...
python -m pip install --upgrade pip >> "%LOGFILE%" 2>&1
pip install -r requirements.txt >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo.
    echo FAILED to install required packages. Full details were saved to %LOGFILE%
    echo Showing the last 40 lines below:
    echo.
    powershell -NoProfile -Command "Get-Content '%LOGFILE%' -Tail 40"
    pause
    exit /b 1
)

echo Downloading the browser Never Ending Stuff Buying Robot uses (first run only)...
python -m playwright install firefox >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo.
    echo FAILED to download the browser component. Full details were saved to %LOGFILE%
    echo Showing the last 40 lines below:
    echo.
    powershell -NoProfile -Command "Get-Content '%LOGFILE%' -Tail 40"
    pause
    exit /b 1
)

echo Starting Never Ending Stuff Buying Robot - your browser will open in a few seconds...
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:8000'"

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

echo.
echo Never Ending Stuff Buying Robot has stopped.
pause
