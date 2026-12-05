@echo off
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
echo Xiangqi UR3e V8 - environment and configuration only
where node >nul 2>&1 || goto fail
where npm >nul 2>&1 || goto fail
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || goto fail
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys,struct; sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)" || goto fail
"%PY%" -m pip install --upgrade pip || goto fail
"%PY%" -m pip install -r requirements-v7.txt || goto fail
"%PY%" -m pip install -r requirements-planner.txt || goto fail
call npm ci --no-audit --no-fund || goto fail
"%PY%" prepare_models.py || goto fail
if not exist ".env" (
  copy ".env.example" ".env" >nul || goto fail
)
if not exist "robot_controller\.env.robot" (
  copy "robot_controller\.env.robot.example" "robot_controller\.env.robot" >nul || goto fail
)
echo Setup complete. No tests or physical validation performed.
echo Start run_all.bat to open the application.
pause
exit /b 0
:fail
echo Setup failed. Check the errors above; Python 3.12 x64 and Node.js LTS required.
pause
exit /b 1
