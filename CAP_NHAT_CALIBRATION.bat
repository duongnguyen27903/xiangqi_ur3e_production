@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
echo Calibration Split Stage 1 - candidate
echo Stop app.py, game server and all hardware/calibration tasks before updating.
if not exist "app.py" goto wrongroot
if not exist "_calibration_split_stage1\install.py" goto wrongroot
if not exist ".venv\Scripts\python.exe" goto novenv
".venv\Scripts\python.exe" "_calibration_split_stage1\install.py"
if errorlevel 1 goto fail
echo.
echo SUCCESS. Review the backup path above. You can now use your normal startup.
pause
exit /b 0
:wrongroot
echo ERROR: Extract ZIP contents directly into the project folder containing app.py.
goto fail
:novenv
echo ERROR: Existing project .venv\Scripts\python.exe was not found. No changes made.
:fail
echo.
echo UPDATE NOT COMPLETED. Do not ignore the error above.
pause
exit /b 1
