@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv" (
    echo Setting up for the first time - this can take a few minutes...
    py -3 -m venv .venv
)

call ".venv\Scripts\activate.bat"

python -m pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
python -m playwright install chromium

echo Starting Restock Watcher - your browser will open in a few seconds...
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:8000'"

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

echo.
echo Restock Watcher has stopped.
pause
