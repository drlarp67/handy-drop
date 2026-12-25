@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>nul || (echo FFmpeg is missing. Install it with: winget install Gyan.FFmpeg & pause & exit /b 1)
if exist ".venv\fertig" goto start
echo Setting up Handy-Drop for the first time, please keep this window open...
py -3 -m venv .venv || (echo Python 3.11 or newer is missing: winget install Python.Python.3.13 & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (rmdir /s /q .venv & echo Setup failed. & pause & exit /b 1)
echo ok> ".venv\fertig"
:start
start "" ".venv\Scripts\pythonw.exe" app.py
