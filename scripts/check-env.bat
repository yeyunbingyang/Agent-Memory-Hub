@echo off
chcp 65001 >nul
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0runner.ps1" -Action check-env %*
exit /b %ERRORLEVEL%
