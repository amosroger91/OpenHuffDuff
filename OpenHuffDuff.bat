@echo off
rem OpenHuffDuff launcher for Windows: first run sets up a private Python environment (.venv),
rem every run starts the server and opens the page. Close this window to stop it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setting up OpenHuffDuff the first time, this takes a minute...
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
  if not exist ".venv\Scripts\python.exe" (
    echo Python 3 was not found. Install it from https://www.python.org/downloads/ and run this again.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (pause & exit /b 1)
  echo.
)
if not exist ".venv\deps-installed" (
  echo Installing the decoders, speech to text and local AI. This runs once and can take a while...
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\install-deps.ps1
  echo done> ".venv\deps-installed"
  echo.
)
".venv\Scripts\python.exe" webui_server.py --open
pause
