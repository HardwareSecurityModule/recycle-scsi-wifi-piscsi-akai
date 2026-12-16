@echo off
cd /d "%~dp0"
runtime\python.exe -I -B host.py
pause
