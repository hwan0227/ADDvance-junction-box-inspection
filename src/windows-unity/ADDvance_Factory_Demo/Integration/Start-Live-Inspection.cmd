@echo off
setlocal
cd /d "%~dp0"
py -3 -u live_inspection.py "%~1"
exit /b %ERRORLEVEL%
