@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" -ConfigureOpenAI
if errorlevel 1 (
    pause
    exit /b 1
)
