<#
.SYNOPSIS
  Sets up the optional local AI for OpenHuffDuff's "What is it?" button on Windows.

.DESCRIPTION
  1. Installs Ollama (https://ollama.com), the free local model runner, if it is missing:
     with winget when available, otherwise with Ollama's official installer.
  2. Makes sure Ollama is running.
  3. Downloads a model sized for this computer (or the one you name with -Model).
  Nothing about you or your radio is sent anywhere; the model runs on this computer.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\install-ai.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\install-ai.ps1 -Model qwen3.5:9b
#>
param(
  [string]$Model = '',      # leave empty to choose by graphics memory
  [switch]$Yes              # don't ask before installing Ollama
)
$ErrorActionPreference = 'Stop'

function Find-Ollama {
  $c = Get-Command ollama -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  foreach ($p in @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe", "$env:ProgramFiles\Ollama\ollama.exe")) {
    if (Test-Path $p) { return $p }
  }
  return $null
}
function Test-OllamaUp {
  try { Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

Write-Host "OpenHuffDuff local AI setup" -ForegroundColor Cyan

# --- 1. Ollama
$exe = Find-Ollama
if (-not $exe) {
  Write-Host "Ollama is not installed. It is a free, open-source program (about 1 GB) that runs AI models locally."
  if (-not $Yes) {
    $a = Read-Host "Install Ollama now? [Y/n]"
    if ($a -and $a -notmatch '^[Yy]') { Write-Host "Skipped. Get it later from https://ollama.com/download"; exit 1 }
  }
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
  } else {
    $setup = Join-Path $env:TEMP 'OllamaSetup.exe'
    Write-Host "Downloading the official installer from ollama.com..."
    Invoke-WebRequest -Uri 'https://ollama.com/download/OllamaSetup.exe' -OutFile $setup -UseBasicParsing
    Start-Process -FilePath $setup -Wait
  }
  $exe = Find-Ollama
  if (-not $exe) { Write-Host "Ollama didn't install. Install it from https://ollama.com/download and run this again." -ForegroundColor Red; exit 1 }
}
Write-Host "Ollama: $exe"

# --- 2. running?
if (-not (Test-OllamaUp)) {
  Write-Host "Starting Ollama..."
  Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden
  for ($i = 0; $i -lt 30 -and -not (Test-OllamaUp); $i++) { Start-Sleep -Seconds 1 }
  if (-not (Test-OllamaUp)) { Write-Host "Ollama didn't start. Open the Ollama app once, then run this again." -ForegroundColor Red; exit 1 }
}

# --- 3. model
if (-not $Model) {
  $vramGB = 0
  $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
  if ($smi) {
    try { $vramGB = [math]::Floor(([int](& nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | Select-Object -First 1)) / 1024) } catch { }
  }
  if ($vramGB -ge 4) { $Model = 'qwen3.5:4b' }          # ~3.4 GB, about 25 s per answer on a 6 GB card
  else { $Model = 'qwen3.5:2b' }                        # smaller: integrated graphics or CPU only
  Write-Host ("Graphics memory: {0} GB, so using {1}" -f $vramGB, $Model)
}
Write-Host "Downloading $Model (a few GB the first time)..."
& $exe pull $Model
if ($LASTEXITCODE -ne 0) { Write-Host "Download failed." -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "Done. Press '? What is it' in OpenHuffDuff (reload the page if it is open)." -ForegroundColor Green
if ($Model -notin @('qwen3.5:4b', 'qwen3.5:2b')) {
  Write-Host "To make OpenHuffDuff use $Model, set OHD_AI_MODEL=$Model before starting it."
}
