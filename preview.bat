@echo off
rem Starts SortSense on localhost and opens it in the browser (trial looks: /mix/ and /next/).
rem Works on your real Downloads folder, like the app. Close this window to stop it.
cd /d "%~dp0"
title SortSense preview
if exist ".venv\Scripts\python.exe" goto ready
python --version >nul 2>&1
if errorlevel 1 (
    echo Python is missing. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)
echo Setting up. This happens only once and takes a few minutes...
python -m venv .venv
:ready
.venv\Scripts\python.exe -c "import fastapi, uvicorn, watchdog, pypdfium2, PIL, tesserocr" >nul 2>&1
if errorlevel 1 .venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo The setup did not finish. The lines above say why.
    pause
    exit /b 1
)
start "" /b .venv\Scripts\python.exe -c "import time,socket,webbrowser as w;[time.sleep(.5) for _ in range(60) if socket.socket().connect_ex(('127.0.0.1',8765))];w.open('http://127.0.0.1:8765/')"
.venv\Scripts\python.exe -m app.main --serve
pause
