@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\start_terminal.py %*
) else (
  python scripts\start_terminal.py %*
)
if errorlevel 1 pause
