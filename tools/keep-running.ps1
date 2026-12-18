# Keeps the OpenHuffDuff server running: starts it, and starts it again a few seconds after it stops for
# any reason (a crash, a closed window). Output goes to data\server.log. Stop it with tools\stop-server.ps1.
param([int]$Port = 8090)
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = if (Test-Path "$root\.venv\Scripts\python.exe") { "$root\.venv\Scripts\python.exe" } else { (Get-Command python).Source }
New-Item -ItemType Directory -Force "$root\data" | Out-Null
$log = "$root\data\server.log"
$PID | Out-File -Encoding ascii "$root\data\keep-running.pid"
while ($true) {
  "$(Get-Date -Format s)  starting server on port $Port" | Out-File -Append -Encoding utf8 $log
  cmd /c "`"$py`" -u webui_server.py --port $Port >> `"$log`" 2>&1"
  "$(Get-Date -Format s)  server stopped (exit $LASTEXITCODE); restarting in 3 s" | Out-File -Append -Encoding utf8 $log
  Start-Sleep 3
}
