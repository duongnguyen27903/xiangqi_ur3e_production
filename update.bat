@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist "_update\apply.py" (
  echo No update package. Extract the current update ZIP here first.
  pause
  exit /b 1
)
echo 1. Apply current update
echo 2. Roll back current update
echo 3. Exit
choice /c 123 /n /m "Choose 1, 2 or 3: "
if errorlevel 3 exit /b 0
if errorlevel 2 (set "ARG=--rollback") else (set "ARG=")
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\apply.py" %ARG%
) else (
  py -3.12 "_update\apply.py" %ARG%
)
if errorlevel 1 echo FAILED - do not launch candidate. Read the error above.
pause
