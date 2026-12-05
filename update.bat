@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "_update\apply.py" %*
) else (
  python "_update\apply.py" %*
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Update stopped. Read the error above.
exit /b %RC%
