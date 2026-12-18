<#
.SYNOPSIS
  Installs everything OpenHuffDuff can use on Windows, skipping whatever is already there.

.DESCRIPTION
  - WSJT-X (free, GPL; its jt9 and wsprd decode FT8, FT4 and WSPR)      winget JoeTaylor.WSJT-X
  - FFmpeg (MP3 recording)                                                 winget Gyan.FFmpeg
  - Speech to text and translation (Whisper, faster-whisper; large)        pip, requirements-speech.txt
  - Local AI for the "What is it?" button (Ollama + a model)               tools\install-ai.ps1 -Yes
  The OpenHuffDuff.bat launcher runs this once, on first start. Run it again any time to add what is missing.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\install-deps.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\install-deps.ps1 -NoAI -NoSpeech
#>
param([switch]$NoAI, [switch]$NoSpeech)
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
$winget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

function Install-Winget($id, $what) {
  if (-not $winget) { Write-Host "  winget is not available: install $what yourself (see docs\DEPENDENCIES.md)" -ForegroundColor Yellow; return }
  Write-Host "  installing $what..."
  winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements | Out-Null
}

Write-Host "OpenHuffDuff: installing what's missing" -ForegroundColor Cyan

# WSJT-X: jt9.exe / wsprd.exe
$jt9 = @('C:\WSJT\wsjtx\bin\jt9.exe', "$env:ProgramFiles\wsjtx\bin\jt9.exe", "${env:ProgramFiles(x86)}\wsjtx\bin\jt9.exe",
         "$env:LOCALAPPDATA\Programs\wsjtx\bin\jt9.exe") | Where-Object { Test-Path $_ }
if ($jt9 -or (Get-Command jt9 -ErrorAction SilentlyContinue)) { Write-Host "  WSJT-X decoders: already installed" }
else { Install-Winget 'JoeTaylor.WSJT-X' 'WSJT-X (FT8, FT4 and WSPR decoders)' }

# FFmpeg
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Write-Host "  FFmpeg: already installed" }
else { Install-Winget 'Gyan.FFmpeg' 'FFmpeg (MP3 recording)' }

# Speech to text
if (-not $NoSpeech) {
  & $py -c "import whisper" 2>$null
  if ($LASTEXITCODE -eq 0) { Write-Host "  speech to text: already installed" }
  else {
    Write-Host "  installing speech to text (Whisper; a large download, a few minutes)..."
    & $py -m pip install -r (Join-Path $root 'requirements-speech.txt')
  }
  & $py -c "import resemblyzer" 2>$null
  if ($LASTEXITCODE -eq 0) { Write-Host "  speaker recognition: already installed" }
  else {
    Write-Host "  installing speaker recognition (Resemblyzer)..."
    & $py -m pip install webrtcvad-wheels librosa
    & $py -m pip install --no-deps resemblyzer
  }
}

# Local AI
if (-not $NoAI) {
  & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install-ai.ps1') -Yes
}
Write-Host "Done. Anything that failed can be added later by running this again." -ForegroundColor Cyan
