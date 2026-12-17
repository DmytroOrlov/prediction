@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python weekly.py) else (py -3 weekly.py)
if errorlevel 1 pause
