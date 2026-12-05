@echo off
setlocal
cd /d "%~dp0"
title MXT DDNS - local Cloudflare authorization
set "MXT_DDNS_SHELL=%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe"
if not exist "%MXT_DDNS_SHELL%" set "MXT_DDNS_SHELL=%ProgramFiles%\PowerShell\7\pwsh.exe"
if not exist "%MXT_DDNS_SHELL%" set "MXT_DDNS_SHELL=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
"%MXT_DDNS_SHELL%" -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0scripts\configure-ddns-gui.ps1"
set "MXT_DDNS_EXIT=%ERRORLEVEL%"
echo.
if not "%MXT_DDNS_EXIT%"=="0" echo DDNS setup did not complete. Read the error above. No secrets should be sent in chat.
pause
exit /b %MXT_DDNS_EXIT%
