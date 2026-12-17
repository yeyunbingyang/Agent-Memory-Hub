@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
set "PYTHONPATH=%~dp0app\backend;%PYTHONPATH%"
set "TEMP=%~dp0runtime"
set "TMP=%TEMP%"
if not exist "%TEMP%\" mkdir "%TEMP%"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Python environment missing. See README.md for setup.
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -B "%~dp0app\backend\amh\hub_cli.py" %*
exit /b %errorlevel%
