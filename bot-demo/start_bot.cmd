@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Telegram bot: monitoring demo

echo ============================================
echo   Telegram bot - RSS monitoring demo
echo   Keep this window open while bot is running.
echo   Stop: Ctrl+C (closes the window in 5 sec)
echo ============================================
echo.

set PY=python
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] Python not found in PATH.
    echo Install it from python.org and tick "Add Python to PATH".
    echo.
    pause
    exit /b 1
  )
  set PY=py -3
)

%PY% bot.py --loop
set RC=%errorlevel%
echo.
if "%RC%"=="0" (
  echo Bot stopped. Closing window in 5 seconds...
  timeout /t 5 >nul
) else (
  echo Bot stopped with code %RC%.
  echo Read the message above, then press any key.
  pause
)