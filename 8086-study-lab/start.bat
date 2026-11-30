@echo off
setlocal
cd /d "%~dp0"
title 8086 Microprocessor ^& Interfacing Lab

if not exist ".venv\Scripts\activate.bat" (
    echo [setup] Creating virtual environment...
    python -m venv .venv || goto :fail
    call ".venv\Scripts\activate.bat"
    python -m pip install --quiet fastapi uvicorn pytest httpx pywebview || goto :fail
) else (
    call ".venv\Scripts\activate.bat"
)

python run.py %*
if errorlevel 1 goto :fail
exit /b 0

:fail
echo.
echo Something went wrong. Try:  start.bat --browser
pause
exit /b 1
