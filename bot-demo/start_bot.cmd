@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Telegram-бот мониторинга

echo ============================================
echo   Telegram-бот мониторинга RSS
echo   Окно закрывать не нужно: бот работает,
echo   пока оно открыто. Остановка - Ctrl+C.
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [ОШИБКА] Python не найден в PATH.
  echo Установите Python с python.org и отметьте "Add to PATH".
  echo.
  pause
  exit /b 1
)

python bot.py --loop
echo.
echo Бот остановлен. Код выхода: %errorlevel%
pause
