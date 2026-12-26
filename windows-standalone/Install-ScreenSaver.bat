@echo off
setlocal DisableDelayedExpansion
rem Registers (or with --uninstall removes) DojutsuStudio.scr as the current user's Windows screen saver.
set "SCR=%~dp0DojutsuStudio.scr"
set "STUDIO=%~dp0..\dojutsu-studio\index.html"
for %%I in ("%SCR%") do set "FULL_SCR=%%~fI"
for %%I in ("%SCR%") do set "SHORT_SCR=%%~sfI"
for %%I in ("%STUDIO%") do set "FULL_HTML=%%~fI"

if /I "%~1"=="--uninstall" goto :uninstall

if not exist "%FULL_SCR%" (
  echo ERROR: DojutsuStudio.scr not found next to this script.
  echo If you started this file from inside the ZIP, extract the whole ZIP first and start it from the extracted folder.
  echo To build DojutsuStudio.scr yourself, run build-scr.bat.
  pause
  exit /b 1
)
if not exist "%FULL_HTML%" (
  echo ERROR: dojutsu-studio\index.html not found. Keep the project folder structure intact.
  echo If you started this file from inside the ZIP, extract the whole ZIP first and start it from the extracted folder.
  pause
  exit /b 1
)

rem Remember where the studio lives (written by PowerShell so paths with ^& ^( ^) %% etc. stay intact)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Set-Content -LiteralPath ($env:FULL_SCR -replace '[^\\]+$','dojutsu-path.txt') -Value $env:FULL_HTML -Encoding UTF8" >nul 2>&1

rem Windows' screen saver loader is most reliable with an 8.3 path when the path contains spaces
set "REG_SCR=%SHORT_SCR%"
if not defined REG_SCR set "REG_SCR=%FULL_SCR%"

echo Registering Dojutsu ASCII Wallpaper Studio as your screen saver...
reg add "HKCU\Control Panel\Desktop" /v SCRNSAVE.EXE /t REG_SZ /d "%REG_SCR%" /f >nul || goto :fail
reg add "HKCU\Control Panel\Desktop" /v ScreenSaveActive /t REG_SZ /d "1" /f >nul || goto :fail

echo.
echo Installed. Opening Screen Saver Settings - choose the wait time there and press "Preview" to test.
start "" control desk.cpl,,@screensaver
exit /b 0

:uninstall
set "CUR="
for /f "tokens=2,*" %%A in ('reg query "HKCU\Control Panel\Desktop" /v SCRNSAVE.EXE 2^>nul ^| findstr /I "SCRNSAVE.EXE"') do set "CUR=%%B"
if not defined CUR goto :unreg_done
for %%I in ("%CUR%") do set "CUR_SHORT=%%~sfI"
set "OURS="
if /I "%CUR%"=="%FULL_SCR%" set "OURS=1"
if /I "%CUR_SHORT%"=="%SHORT_SCR%" set "OURS=1"
rem Also when the project folder was moved or renamed since the install (the old path no longer matches)
for %%I in ("%CUR%") do set "CUR_NAME=%%~nxI"
echo(%CUR_NAME%| findstr /I /R /C:"^DojutsuStudio\.scr$" /C:"^DOJUTS~[0-9]*\.SCR$" >nul && set "OURS=1"
if defined OURS (
  reg delete "HKCU\Control Panel\Desktop" /v SCRNSAVE.EXE /f >nul 2>&1
  reg add "HKCU\Control Panel\Desktop" /v ScreenSaveActive /t REG_SZ /d "0" /f >nul 2>&1
  echo Dojutsu Studio screen saver unregistered.
) else (
  echo The active screen saver is not Dojutsu Studio - registry left unchanged.
)
:unreg_done
if exist "%~dp0dojutsu-path.txt" del /f /q "%~dp0dojutsu-path.txt"
echo Done. ^(Optional^) delete the saved Studio settings folder: "%LOCALAPPDATA%\DojutsuStudio"
pause
exit /b 0

:fail
echo ERROR: could not write the screen saver registry values.
pause
exit /b 1
