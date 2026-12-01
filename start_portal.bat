@echo off
cd /d "%~dp0"
.\venv\Scripts\python.exe scripts\run_detached.py
echo Open http://127.0.0.1:8000/ in your browser.
pause
