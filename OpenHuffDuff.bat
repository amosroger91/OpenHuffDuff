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
  echo Optional: speech to text needs a large extra download. To add it later run:
  echo   .venv\Scripts\python.exe -m pip install -r requirements-speech.txt
  echo Optional: the local AI behind the "What is it" button:
  echo   powershell -ExecutionPolicy Bypass -File tools\install-ai.ps1
  echo See docs\DEPENDENCIES.md for everything optional.
  echo.
)
".venv\Scripts\python.exe" webui_server.py --open
pause
