@echo off
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
echo Xiangqi UR3e V8 - start application
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "node_modules\express\package.json" goto missing
if not exist "node_modules\ws\package.json" goto missing
if not exist "node_modules\dotenv\package.json" goto missing
if not exist ".env" goto missing
if not exist "robot_controller\.env.robot" goto missing
rem Starting services is not authorization to move hardware.
start "V8 Game Server" "%~dp0start_server.bat"
timeout /t 2 /nobreak >nul
if /i "%~1"=="--headless" (
  start "V8 Core Runtime" "%~dp0start_vision.bat" --headless
) else (
  start "V8 Core + Workbench" "%~dp0start_vision.bat"
  start "" "http://localhost:7860"
)
start "" "http://localhost:3000"
echo Game and manual motion still require their existing safety guards.
echo Close server and vision consoles to stop.
pause
exit /b 0
:missing
echo Required environment or assets missing. Run setup_once.bat first.
pause
exit /b 1
