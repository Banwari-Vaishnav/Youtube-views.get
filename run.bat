@echo off
title YouTube Short Viewer & Engagement Hub
cd /d "%~dp0"

echo =======================================================
echo   Starting YouTube Viewer & Engagement Hub...
echo   URL: http://localhost:8000
echo =======================================================

:: Open browser immediately
start http://localhost:8000

:: Start the Python UI server if not already running
python ui.py

pause
