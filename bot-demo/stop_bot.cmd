@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"
set PIDFILE=data\bot.pid

if exist "%PIDFILE%" (
  set /p BOTPID=<"%PIDFILE%"
  echo Stopping bot with PID !BOTPID! ...
  taskkill /PID !BOTPID! /F >nul 2>nul
  if errorlevel 1 (
    echo Process !BOTPID! not found - maybe already stopped.
  ) else (
    echo Stopped.
    del "%PIDFILE%" >nul 2>nul
  )
  echo.
  pause
  exit /b 0
)

echo No data\bot.pid found. Listing python processes:
tasklist /FI "IMAGENAME eq python.exe" | findstr /I python
echo.
echo If you see your bot there, close its window with Ctrl+C,
echo or run: taskkill /IM python.exe /F
pause