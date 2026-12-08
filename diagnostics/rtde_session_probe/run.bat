@echo off
setlocal
cd /d "%~dp0\..\.."
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Missing project .venv. Use the existing project setup.
  pause
  exit /b 1
)
if not "%~1"=="" goto args
 echo 1. Receive only
 echo 2. Receive + Control
 echo 3. Receive + Control + status/telemetry
 echo 4. Native validation, replay failed route
 echo 5. Native validation + status/telemetry
choice /c 12345 /n /m "Select 1-5: "
if errorlevel 255 exit /b 1
if errorlevel 5 (set "MODE=native-monitor") else if errorlevel 4 (set "MODE=native") else if errorlevel 3 (set "MODE=pair-monitor") else if errorlevel 2 (set "MODE=pair") else (set "MODE=receive")
".venv\Scripts\python.exe" "diagnostics\rtde_session_probe\probe.py" %MODE%
goto done
:args
".venv\Scripts\python.exe" "diagnostics\rtde_session_probe\probe.py" %*
:done
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
