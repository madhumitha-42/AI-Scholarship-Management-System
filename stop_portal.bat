@echo off
cd /d "%~dp0"
if exist portal.pid (
    set /p PID=<portal.pid
    taskkill /PID %PID% /F >nul 2>&1
    del portal.pid >nul 2>&1
    echo Stopped portal server (PID %PID%).
) else (
    echo portal.pid not found. Checking port 8000...
    for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
        taskkill /PID %%a /F >nul 2>&1
        echo Stopped process %%a on port 8000.
    )
)
pause
