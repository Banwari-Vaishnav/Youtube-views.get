@echo off
title Mobile Data IP Rotator (Headless)
cd /d "%~dp0"
echo ==========================================================
echo Starting Fast Headless Mobile Data IP Rotator...
echo Rotates Mobile Data 4G/5G IP via USB ADB
echo ==========================================================
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" auto_mobile_rotator.py
) else (
    python auto_mobile_rotator.py
)
pause
