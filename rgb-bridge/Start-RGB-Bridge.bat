@echo off
setlocal
title Dojutsu ASCII Wallpaper Studio - Local RGB Bridge
cd /d "%~dp0"

rem DOJUTSU-STUDIO-RGB-Bridge.zip brings its own Python in the "python" folder. Otherwise prefer the official "py"
rem launcher; plain "python" may be the Microsoft Store stub that only opens the Store.
set "PYCMD="
if exist "python\python.exe" set PYCMD="python\python.exe"
if not defined PYCMD where py >nul 2>&1 && set "PYCMD=py -3"
if not defined PYCMD (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD (
  echo [!] Python 3.8 or newer is required: https://www.python.org/downloads/
  echo     DOJUTSU-STUDIO-RGB-Bridge.zip needs no Python: extract the whole ZIP first, then start this file from the
  echo     extracted folder.
  pause
  exit /b 1
)

%PYCMD% dojutsu_rgb_bridge.py --backend auto --preview %*
if errorlevel 1 (
  pause
  exit /b 1
)
