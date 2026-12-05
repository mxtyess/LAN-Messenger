$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
Set-Location -LiteralPath $project
$runtimeScript = Join-Path $PSScriptRoot 'runtime_info.py'
$runtimeJson = & $python $runtimeScript
if ($LASTEXITCODE -ne 0) { exit 1 }
$runtime = $runtimeJson | ConvertFrom-Json
$logFile = Join-Path $runtime.data_dir 'logs\autostart.log'
try {
    Start-Transcript -Path $logFile -Append | Out-Null
    # A wildcard listener can start before DHCP or name resolution is ready.
    # The explicitly allowed pan hostname works once networking recovers; do not
    # leave the web server stopped merely because LAN discovery is unavailable.
    if ($runtime.host -eq '0.0.0.0' -and !($runtime.urls | Where-Object {$_ -notlike 'http://127.0.0.1:*'})) {
        Write-Output 'LAN address discovery is not ready. Starting the wildcard listener; use the configured domain after networking recovers.'
    }
    # A separate child PowerShell exits after launching the hidden server.
    # No extra PowerShell process remains resident.
    & (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'start.ps1')
    $result = $LASTEXITCODE
} catch {
    Write-Output $_
    $result = 1
} finally {
    Stop-Transcript -ErrorAction SilentlyContinue | Out-Null
}
exit $result
