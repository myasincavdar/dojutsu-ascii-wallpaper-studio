@echo off
setlocal
title Dojutsu ASCII Wallpaper Studio - Local RGB Bridge
cd /d "%~dp0"

rem Prefer the official "py" launcher; plain "python" may be the Microsoft Store stub that only opens the Store.
set "PYCMD="
where py >nul 2>&1 && set "PYCMD=py -3"
if not defined PYCMD (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD (
  echo [!] Python 3.8+ is required: https://www.python.org/downloads/
  echo     Tick "Add python.exe to PATH" during setup, then run this file again.
  pause
  exit /b 1
)

%PYCMD% dojutsu_rgb_bridge.py --backend auto --preview %*
if errorlevel 1 pause
