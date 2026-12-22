@echo off
rem Ends the bridge and no longer starts it with Windows.
call "%~dp0Start-RGB-Bridge.bat" --autostart off %*
if not errorlevel 1 pause
