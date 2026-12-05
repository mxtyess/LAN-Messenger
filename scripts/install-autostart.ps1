param(
    [ValidateSet('Boot','Logon')][string]$Mode = 'Boot',
    [string]$UserId = [Security.Principal.WindowsIdentity]::GetCurrent().Name
)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
$backgroundPython = Join-Path $project '.venv\Scripts\pythonw.exe'
if (!(Test-Path -LiteralPath $backgroundPython)) { throw 'Windowless project Python is missing.' }
$server = Join-Path $project 'server.py'
$runtimeJson = & $python (Join-Path $PSScriptRoot 'runtime_info.py')
if ($LASTEXITCODE -ne 0) { throw 'Cannot read project configuration.' }
$runtime = $runtimeJson | ConvertFrom-Json
$taskName = 'MXT-NB-Autostart'
$existing = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
if ($existing) {
    if (!(($existing.Actions | Where-Object { $_.Arguments -like "*$project*" }).Count -gt 0)) {
        throw 'An unrelated task uses this name. It was not changed.'
    }
    $backup = Join-Path $runtime.data_dir ('backups\autostart-task-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.xml')
    Export-ScheduledTask -TaskName $taskName -TaskPath '\' | Set-Content -LiteralPath $backup -Encoding Unicode
}
if ($Mode -eq 'Boot') {
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $trigger.Delay = 'PT45S'
    $principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType S4U -RunLevel Limited
    $action = New-ScheduledTaskAction -Execute $backgroundPython -Argument ('-u "' + $server + '" --scheduled --wait-network') -WorkingDirectory $project
} else {
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $UserId
    $trigger.Delay = 'PT20S'
    $principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited
    $action = New-ScheduledTaskAction -Execute $backgroundPython -Argument ('-u "' + $server + '" --scheduled') -WorkingDirectory $project
}
# A repeating native trigger also covers abrupt exits that RestartOnFailure may
# not reschedule. IgnoreNew leaves a healthy running process untouched.
$recoveryTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Action $action -Trigger @($trigger,$recoveryTrigger) -Settings $settings -Principal $principal -Description 'MXT NB! owned Waitress process; repeating trigger recovers an exited process. No network or SMB changes.' -Force | Out-Null
$task = Get-ScheduledTask -TaskName $taskName -TaskPath '\'
$info = Get-ScheduledTaskInfo -TaskName $taskName -TaskPath '\'
[PSCustomObject]@{ TaskName=$task.TaskName; Mode=$Mode; State=[string]$task.State; User=$task.Principal.UserId; LogonType=[string]$task.Principal.LogonType; RunLevel=[string]$task.Principal.RunLevel; Execute=$task.Actions.Execute; Arguments=$task.Actions.Arguments; Delay=$task.Triggers.Delay; LastResult=$info.LastTaskResult } | ConvertTo-Json
