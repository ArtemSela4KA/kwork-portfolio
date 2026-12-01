@echo off
rem Local preview of the demo site.
rem Double click: opens http://localhost:8080 and serves the folder.
chcp 65001 >nul
cd /d "%~dp0"
start "" http://localhost:8080/
python -m http.server 8080
