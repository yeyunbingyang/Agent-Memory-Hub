@echo off
chcp 65001 >nul
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0runner.ps1" -Action start-webui %*
exit /b %ERRORLEVEL%
