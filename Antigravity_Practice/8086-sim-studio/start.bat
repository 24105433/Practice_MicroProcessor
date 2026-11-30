@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment .venv not found!
    echo Please create it first: python -m venv .venv ^&^& .venv\Scripts\pip install fastapi uvicorn pytest httpx pywebview
    pause
    exit /b 1
)

call ".venv\Scripts\activate.bat"
echo Starting 8086 Live Hardware ^& Interfacing Studio...
python run.py %*
endlocal
