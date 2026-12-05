@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist "_update\apply.py" (
  echo Extract current update ZIP into project first.
  pause
  exit /b 1
)
echo Stop all running project processes before updating or rolling back.
echo 1. Apply current update
echo 2. Roll back current update
echo 3. Preflight check only
echo 4. Exit
choice /c 1234 /n /m "Choose 1, 2, 3 or 4: "
if errorlevel 4 exit /b 0
if errorlevel 3 (set "ARG=--check") else if errorlevel 2 (set "ARG=--rollback") else (set "ARG=")
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\apply.py" %ARG%
) else (
  py -3 "_update\apply.py" %ARG%
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Update failed. Do not launch until resolved.
pause
exit /b %RC%
