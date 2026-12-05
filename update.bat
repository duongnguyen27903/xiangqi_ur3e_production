@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (python "_update\apply.py" %*) else (py -3 "_update\apply.py" %*)
if errorlevel 1 echo STOP - update not completed. Read the error above.
pause
