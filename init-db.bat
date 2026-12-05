@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" bootstrap.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" manage.py migrate
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" manage.py check
