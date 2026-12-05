$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'ddns-common.ps1')
$processes = @(Get-CimInstance Win32_Process -Filter "Name = 'ddns-go.exe'" | Where-Object {$_.ExecutablePath -eq $ddnsExe -and $_.CommandLine -like "*$ddnsConfig*"})
foreach ($process in $processes) { Stop-Process -Id $process.ProcessId -ErrorAction Stop }
Write-Host "Stopped $($processes.Count) project DDNS process(es). Web server was not stopped."
