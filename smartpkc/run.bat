@echo off
setlocal
if not defined YOLO_CONFIG_DIR set "YOLO_CONFIG_DIR=%~dp0data"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
exit /b %ERRORLEVEL%
