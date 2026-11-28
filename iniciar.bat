@echo off
title RADAR-93 Launcher
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
    echo [RADAR-93] Entorno no instalado. Ejecutando setup inicial...
    powershell -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1"
)
powershell -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
pause
