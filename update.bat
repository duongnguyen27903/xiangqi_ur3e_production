@echo off
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
echo T10.04 SUSGRIP initial auto-connect - stop the application first.
echo 1. Apply update
echo 2. Rollback T10.04
echo 3. Check only
choice /c 123 /n /m "Select: "
if errorlevel 3 (set "ACTION=check") else if errorlevel 2 (set "ACTION=rollback") else (set "ACTION=apply")
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\update.py" %ACTION%
) else (
  py -3 "_update\update.py" %ACTION%
)
set "RC=%errorlevel%"
pause
exit /b %RC%
