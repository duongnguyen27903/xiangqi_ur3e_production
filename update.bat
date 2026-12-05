@echo off
setlocal
cd /d "%~dp0"
echo T09.02 HF01 update - stop the application first.
echo 1. Apply update
echo 2. Rollback
echo 3. Check only
choice /c 123 /n /m "Select: "
if errorlevel 3 (set "ACTION=check") else if errorlevel 2 (set "ACTION=rollback") else (set "ACTION=apply")
where py >nul 2>nul
if errorlevel 1 (python "_update\update.py" %ACTION%) else (py -3 "_update\update.py" %ACTION%)
set "RC=%errorlevel%"
pause
exit /b %RC%
