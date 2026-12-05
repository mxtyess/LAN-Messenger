@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" manage.py backup_data
if errorlevel 1 pause
