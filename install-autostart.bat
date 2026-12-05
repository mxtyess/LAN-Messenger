@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install-autostart.ps1" -Mode Boot
set "MXT_INSTALL_EXIT=%ERRORLEVEL%"
echo.
if "%MXT_INSTALL_EXIT%"=="0" (
  echo MXT NB! boot task installed. It runs without an interactive login.
) else (
  echo Registration failed. Right-click this BAT and run as administrator.
)
pause
exit /b %MXT_INSTALL_EXIT%
