@echo off
setlocal
cd /d "%~dp0\..\.."
if not exist ".venv\Scripts\python.exe" exit /b 1
if not "%~1"=="" goto args
echo 1. Recovery with injected read fault, no vision
echo 2. Real vision + planning + native (no motion)
echo 3. Real vision + injected read fault
echo 4. Live scene recheck + native (no motion)
choice /c 1234 /n /m "Select 1-4: "
if errorlevel 4 goto live
if errorlevel 3 goto visioninject
if errorlevel 2 goto vision
goto inject
:inject
".venv\Scripts\python.exe" diagnostics\rtde_recovery\probe.py --no-vision --inject-once
goto end
:vision
".venv\Scripts\python.exe" diagnostics\rtde_recovery\probe.py
goto end
:visioninject
".venv\Scripts\python.exe" diagnostics\rtde_recovery\probe.py --inject-once
goto end
:live
".venv\Scripts\python.exe" diagnostics\rtde_recovery\probe.py --live-scene
goto end
:args
".venv\Scripts\python.exe" diagnostics\rtde_recovery\probe.py %*
:end
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
