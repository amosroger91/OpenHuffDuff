# Puts an "OpenHuffDuff" shortcut on your desktop that runs OpenHuffDuff.bat, with the Tesla logo as its icon
# where Windows can use it. Run:  powershell -ExecutionPolicy Bypass -File tools\make-shortcut.ps1
$root = Split-Path -Parent $PSScriptRoot
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'OpenHuffDuff.lnk'
$sh = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$sh.TargetPath = Join-Path $root 'OpenHuffDuff.bat'
$sh.WorkingDirectory = $root
$sh.Description = 'OpenHuffDuff: listen to and locate HF transmitters'
$ico = Join-Path $root 'webui\icon.ico'
if (Test-Path $ico) { $sh.IconLocation = $ico }
$sh.Save()
Write-Output "Shortcut created: $lnk"
