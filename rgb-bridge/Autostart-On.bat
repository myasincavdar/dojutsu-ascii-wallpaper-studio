@echo off
rem The bridge then starts with Windows, without a window. Options such as --wled are kept: Autostart-On.bat --wled http://192.168.1.50
cd /d "%~dp0"
call Start-RGB-Bridge.bat --autostart on %*
if not errorlevel 1 pause
