# Stops the server started by tools\keep-running.ps1 (the watchdog first, so it doesn't start it again).
$root = Split-Path -Parent $PSScriptRoot
$f = "$root\data\keep-running.pid"
if (-not (Test-Path $f)) { "no watchdog running"; exit }
$w = [int](Get-Content $f)
$kids = Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $w }
Stop-Process -Id $w -Force -ErrorAction SilentlyContinue
foreach ($k in $kids) {
  Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $k.ProcessId } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Stop-Process -Id $k.ProcessId -Force -ErrorAction SilentlyContinue
}
Remove-Item $f
"stopped"
