$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'ddns-common.ps1')
Test-DdnsBinary
if (!(Test-Path -LiteralPath $ddnsConfig)) { throw 'DDNS is not authorized yet. Run configure-ddns.bat and enter the scoped Cloudflare token locally.' }
$config = Get-Content -LiteralPath $ddnsConfig -Raw | ConvertFrom-Json
Assert-DdnsScope $config
$config = $null
# Avoid duplicate updaters without terminating unrelated applications.
$existing = @(Get-CimInstance Win32_Process -Filter "Name = 'ddns-go.exe'" | Where-Object {$_.ExecutablePath -eq $ddnsExe -and $_.CommandLine -like "*$ddnsConfig*"})
if ($existing.Count -gt 0) { Write-Host "MXT DDNS is already running. PID: $($existing[0].ProcessId)"; exit 0 }
$arguments = @('-noweb','-l','127.0.0.1:9876','-c',('"'+$ddnsConfig+'"'),'-f',[string]$ddnsMetadata.interval_seconds,'-cacheTimes','1')
$process = Start-Process -FilePath $ddnsExe -ArgumentList $arguments -WorkingDirectory $ddnsProject -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $ddnsDirectory 'ddns.out.log') -RedirectStandardError (Join-Path $ddnsDirectory 'ddns.err.log')
Start-Sleep -Seconds 2
$process.Refresh()
if ($process.HasExited) { throw 'DDNS process exited; inspect private ddns.err.log.' }
Write-Host "MXT DDNS started. PID: $($process.Id). Checks every $($ddnsMetadata.interval_seconds) seconds."
