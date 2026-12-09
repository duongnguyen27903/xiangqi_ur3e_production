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
echo 6. Actual offline planner + native + polling
echo 7. Persistent Receive + repeated Control sessions
echo 8. Test 6 + actual RealSense / ONNX / YOLO
echo 9. Runtime preflight worker + live scene + read-only gripper
choice /c 123456789 /n /m "Select 1-9: "
set "RC=%ERRORLEVEL%"
if "%RC%"=="255" exit /b 1
if "%RC%"=="0" exit /b 2
if "%RC%"=="9" set "MODE=runtime-preflight"
if "%RC%"=="8" set "MODE=vision"
if "%RC%"=="7" set "MODE=lifetime"
if "%RC%"=="6" set "MODE=planner"
if "%RC%"=="5" set "MODE=native-monitor"
if "%RC%"=="4" set "MODE=native"
if "%RC%"=="3" set "MODE=pair-monitor"
if "%RC%"=="2" set "MODE=pair"
if "%RC%"=="1" set "MODE=receive"
if not defined MODE exit /b 2
".venv\Scripts\python.exe" "diagnostics\rtde_session_probe_v2\probe.py" %MODE%
goto done
:args
".venv\Scripts\python.exe" "diagnostics\rtde_session_probe_v2\probe.py" %*
:done
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
