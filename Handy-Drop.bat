@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>nul || (echo FFmpeg fehlt. Installieren mit: winget install Gyan.FFmpeg & pause & exit /b 1)
if exist ".venv\fertig" goto start
echo Handy-Drop wird einmalig eingerichtet, bitte offen lassen...
py -3 -m venv .venv || (echo Python 3.11 oder neuer fehlt: winget install Python.Python.3.13 & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (rmdir /s /q .venv & echo Einrichtung fehlgeschlagen. & pause & exit /b 1)
echo ok> ".venv\fertig"
:start
start "" ".venv\Scripts\pythonw.exe" app.py
