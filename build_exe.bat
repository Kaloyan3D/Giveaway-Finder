@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest
if errorlevel 1 exit /b 1
python -m PyInstaller --noconfirm --clean --windowed --onedir --name GiveawayFinder --paths src --add-data "config;config" --add-data "fixtures;fixtures" launcher.py
if errorlevel 1 exit /b 1
echo.
echo Built: %CD%\dist\GiveawayFinder\GiveawayFinder.exe
endlocal
