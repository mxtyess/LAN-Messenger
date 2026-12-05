@echo off
cd /d "%~dp0"
set "MXT_DDNS_SHELL=%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe"
if not exist "%MXT_DDNS_SHELL%" set "MXT_DDNS_SHELL=%ProgramFiles%\PowerShell\7\pwsh.exe"
if not exist "%MXT_DDNS_SHELL%" set "MXT_DDNS_SHELL=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
"%MXT_DDNS_SHELL%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-ddns.ps1"
if errorlevel 1 pause
