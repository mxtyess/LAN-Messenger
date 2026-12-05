param([switch]$Foreground)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
$backgroundPython = Join-Path $project '.venv\Scripts\pythonw.exe'
$ownedPythons = @($python, $backgroundPython)
Set-Location -LiteralPath $project
if (!(Test-Path -LiteralPath $python)) { throw 'Project Python is missing. Restore .venv and .python first.' }
$runtimeScript = Join-Path $PSScriptRoot 'runtime_info.py'
$runtimeJson = & $python $runtimeScript
if ($LASTEXITCODE -ne 0) { throw 'Cannot load private configuration. See the error above.' }
$runtime = $runtimeJson | ConvertFrom-Json
$data = $runtime.data_dir
$serverScript = Join-Path $project 'server.py'
$pidFile = Join-Path $data 'server.pid.json'
function Show-AccessUrls {
    Write-Host "Listening on $($runtime.host):$($runtime.port)"
    foreach ($address in $runtime.urls) { Write-Host "Open $address" }
}
if (Test-Path -LiteralPath $pidFile) {
    try { $record = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json } catch { throw 'Invalid server PID file. Check server status before removing it.' }
    $existing = Get-CimInstance Win32_Process -Filter "ProcessId = $($record.pid)"
    if ($existing -and $existing.CommandLine -like "*$serverScript*" -and $record.python -in $ownedPythons -and $existing.ExecutablePath -eq $record.base_python) {
        Write-Host "MXT NB! is already running. PID: $($record.pid)"
        & $python $runtimeScript --ready
        if ($LASTEXITCODE -eq 0) { Show-AccessUrls; exit 0 }
        throw 'The managed process exists but the configured URL is not ready. Stop it before changing the address or port.'
    }
}
& $python $runtimeScript --validate-bind
if ($LASTEXITCODE -ne 0) { throw 'Configured listen address is unavailable. Update the private .env; no network settings were changed.' }
& $python manage.py check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python manage.py migrate --check
if ($LASTEXITCODE -ne 0) { throw 'Run init-db.bat first.' }
if ($Foreground) { & $python -u $serverScript; exit $LASTEXITCODE }
$task = Get-ScheduledTask -TaskName 'MXT-NB-Autostart' -TaskPath '\' -ErrorAction SilentlyContinue
if ($task -and ($task.Actions | Where-Object {$_.Execute -in $ownedPythons -and $_.Arguments -like "*$serverScript*--scheduled*"})) {
    Enable-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath | Out-Null
    Start-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath
    $deadline = (Get-Date).AddSeconds(20)
    do {
        & $python $runtimeScript --ready
        if ($LASTEXITCODE -eq 0) {
            Write-Host 'MXT NB! started through the managed scheduled task.'
            Show-AccessUrls
            exit 0
        }
        Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)
    throw 'Scheduled server did not become ready. Inspect private logs/server.err.log.'
}
if (!(Test-Path -LiteralPath $backgroundPython)) { throw 'Windowless project Python is missing.' }
# --scheduled redirects diagnostics itself, including for pythonw without a console.
$process = Start-Process -FilePath $backgroundPython -ArgumentList @('-u', ('"'+$serverScript+'"'), '--scheduled') -WorkingDirectory $project -WindowStyle Hidden -PassThru
$deadline = (Get-Date).AddSeconds(20)
do {
    $process.Refresh()
    if ($process.HasExited) {
        Get-Content -LiteralPath (Join-Path $data 'logs\server.err.log') -Tail 12 -ErrorAction SilentlyContinue
        throw 'Server exited during startup. See the error above and private logs\server.err.log.'
    }
    if (Test-Path -LiteralPath $pidFile) {
        & $python $runtimeScript --ready
        if ($LASTEXITCODE -eq 0) {
            $record = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
            Write-Host "MXT NB! started. PID: $($record.pid)"
            Show-AccessUrls
            exit 0
        }
    }
    Start-Sleep -Milliseconds 250
} while ((Get-Date) -lt $deadline)
throw 'Startup timed out. Check private logs\server.err.log and the configured address; do not launch another copy.'
