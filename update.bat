@echo off
setlocal
cd /d "%~dp0"
set "mode=%~1"
if "%mode%"=="" set "mode=check"
if "%mode%"=="--check" set "mode=check"
if "%mode%"=="--apply" set "mode=apply"
if "%mode%"=="--rollback" set "mode=rollback"
py -3 _update\update.py %mode%
exit /b %errorlevel%
