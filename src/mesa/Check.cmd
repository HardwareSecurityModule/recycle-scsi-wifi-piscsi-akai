@echo off
cd /d "%~dp0"
Check.exe
if errorlevel 1 echo Check failed. See mesa-aspi.log
pause
