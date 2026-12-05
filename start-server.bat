@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
set "MXT_START_EXIT=%ERRORLEVEL%"
if not "%MXT_START_EXIT%"=="0" (
  echo.
  echo MXT NB! failed to start. Read the error above.
  if /i not "%MXT_NO_PAUSE%"=="1" pause
)
exit /b %MXT_START_EXIT%
