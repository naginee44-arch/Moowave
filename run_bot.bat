@echo off
cd /d "%~dp0"
set "PY_BIN=%LOCALAPPDATA%\Python\bin\python.exe"
if exist "%PY_BIN%" (
    "%PY_BIN%" "%~dp0farm_bot.py"
) else (
    python "%~dp0farm_bot.py"
)
if errorlevel 1 (
    echo.
    echo Error running farm_bot.py
    pause
)
