@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Telegram bot: monitoring demo

echo ============================================
echo   Telegram bot - RSS monitoring demo
echo   Keep this window open while bot is running.
echo   Stop with Ctrl+C.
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
echo.
echo Bot stopped. Exit code: %errorlevel%
pause