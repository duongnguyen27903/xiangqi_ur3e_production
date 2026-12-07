@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
echo STAGE1 ROOT HF02 - base 7b5536eab096
set "MODE=--apply"
if /i "%~1"=="--rollback" set "MODE=--rollback"
if /i "%~1"=="--check" set "MODE=--check"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\apply.py" --root . %MODE%
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 "_update\apply.py" --root . %MODE%
  ) else (
    python "_update\apply.py" --root . %MODE%
  )
)
if errorlevel 1 goto failed
echo Completed.
pause
exit /b 0
:failed
echo BLOCKED: update refused or failed. Do not reset Git.
pause
exit /b 1
