@echo off
cd /d "%~dp0"

set "PY_BIN=%LOCALAPPDATA%\Python\bin\python.exe"
if not exist "%PY_BIN%" set "PY_BIN=python"

echo [1/2] Building MooWave.exe ...
"%PY_BIN%" -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name "MooWave" --icon "assets\moowave.ico" --add-data "ocr_timer.ps1;." --add-data "assets\moowave.ico;assets" --add-data "assets\moowave_22.png;assets" --add-data "assets\templates;assets\templates" farm_bot.py
if errorlevel 1 goto :fail

echo [2/2] Building MooWave_Setup.exe ...
"%PY_BIN%" -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name "MooWave_Setup" --icon "assets\moowave.ico" --add-data "dist\MooWave.exe;." --add-data "assets\moowave.ico;assets" --add-data "assets\moowave_96.png;assets" installer.py
if errorlevel 1 goto :fail

echo.
echo Build complete! Output files are in dist\
pause
exit /b 0

:fail
echo.
echo Build failed! Make sure pyinstaller is installed (pip install -r requirements.txt)
pause
exit /b 1
