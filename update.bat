@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "MODE=--apply"
if /i "%~1"=="--check" set "MODE=--check"
if /i "%~1"=="--rollback" set "MODE=--rollback"
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--rollback" goto failed
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\offline_planner\apply.py" %MODE%
) else (
  where py >nul 2>nul
  if not errorlevel 1 (py -3 "_update\offline_planner\apply.py" %MODE%) else (python "_update\offline_planner\apply.py" %MODE%)
)
if errorlevel 1 goto failed
echo Done. No commit or push. Candidate only.
pause
exit /b 0
:failed
echo BLOCKED. No automatic reset. See error above.
pause
exit /b 1
