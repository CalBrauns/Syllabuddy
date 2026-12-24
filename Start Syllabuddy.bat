@echo off
title Syllabuddy
cd /d "%~dp0"
where py >nul 2>nul && (py -3 dev.py) || (python dev.py)
echo.
pause
