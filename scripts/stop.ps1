$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
$backgroundPython = Join-Path $project '.venv\Scripts\pythonw.exe'
$ownedPythons = @($python, $backgroundPython)
Set-Location -LiteralPath $project
$data = & $python -c 'from config.environment import APP_DATA_DIR; print(APP_DATA_DIR)'
if ($LASTEXITCODE -ne 0) { throw 'Invalid configuration.' }
$pidFile = Join-Path $data 'server.pid.json'
$serverScript = Join-Path $project 'server.py'
# Mark an intentional stop in Task Scheduler before terminating its process.
# Otherwise RestartOnFailure would undo a user's stop-server.bat action.
$task = Get-ScheduledTask -TaskName 'MXT-NB-Autostart' -TaskPath '\' -ErrorAction SilentlyContinue
if ($task -and ($task.Actions | Where-Object {$_.Execute -in $ownedPythons -and $_.Arguments -like "*$serverScript*--scheduled*"})) {
    Disable-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath | Out-Null
    Stop-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath
    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath).State -eq 'Running') {
        if ((Get-Date) -gt $deadline) { throw 'Scheduled server did not stop; refusing to race its recovery.' }
        Start-Sleep -Milliseconds 250
    }
}
if (!(Test-Path -LiteralPath $pidFile)) { Write-Host 'No managed server PID found.'; exit 0 }
$record = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
$process = Get-CimInstance Win32_Process -Filter "ProcessId = $($record.pid)"
if ($process) {
    $serverScript = Join-Path $project 'server.py'
    if ($record.python -notin $ownedPythons -or $process.ExecutablePath -ne $record.base_python -or $process.CommandLine -notlike "*$serverScript*" -or $record.script -ne $serverScript) {
        throw 'PID identity mismatch; refusing to stop another process.'
    }
    Stop-Process -Id $record.pid -ErrorAction Stop
    Wait-Process -Id $record.pid -Timeout 15 -ErrorAction SilentlyContinue
}
Remove-Item -LiteralPath $pidFile -ErrorAction SilentlyContinue
Write-Host 'LAN Messenger stopped. No other Python processes were stopped.'
