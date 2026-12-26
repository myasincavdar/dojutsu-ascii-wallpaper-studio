@echo off
setlocal DisableDelayedExpansion
rem Opens the Studio in a frameless Chrome/Edge app window (or full-screen with --fullscreen).
rem Uses the same dedicated browser profile as the screen saver, so Studio settings are shared by both.
rem --gpu auto, low or high picks the graphics card (low: integrated, high: dedicated). Without it the choice made in
rem the screen saver's settings window is used (HKCU\Software\DojutsuStudio, GpuPreference).
set "MODE=app"
set "GPU="
for /f "tokens=3" %%G in ('reg query "HKCU\Software\DojutsuStudio" /v GpuPreference 2^>nul ^| find "GpuPreference"') do set "GPU=%%G"
:args
if "%~1"=="" goto argsdone
if /I "%~1"=="--fullscreen" set "MODE=kiosk"
rem "--gpu=high" arrives as two arguments: cmd splits arguments at "="
if /I "%~1"=="--gpu" (
  set "GPU=%~2"
  shift /1
)
rem shift /1 keeps %0, which %~dp0 below needs
shift /1
goto args
:argsdone
set "GPUFLAG="
if /I "%GPU%"=="high" set "GPUFLAG=--force_high_performance_gpu"
if /I "%GPU%"=="low" set "GPUFLAG=--force_low_power_gpu"
set "STUDIO=%~dp0..\dojutsu-studio\index.html"
if not exist "%STUDIO%" set "STUDIO=%~dp0index.html"
if not exist "%STUDIO%" (
  echo Could not find dojutsu-studio\index.html - keep the project folder structure intact.
  echo If you started this file from inside the ZIP, extract the whole ZIP first and start it from the extracted folder.
  pause
  exit /b 1
)
for %%I in ("%STUDIO%") do set "FULL=%%~fI"

rem Proper file:// URL (spaces, #, %%, non-ASCII characters are escaped)
set "URL="
for /f "usebackq delims=" %%U in (`powershell -NoProfile -Command "([Uri]$env:FULL).AbsoluteUri"`) do set "URL=%%U"
if not defined URL set "URL=file:///%FULL:\=/%"

rem Same search order as DojutsuStudio.scr: Chrome, Chrome registered elsewhere (Beta, Dev, Canary), Edge
set "BROWSER="
for %%B in (
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%LocalAppData%\Google\Chrome\Application\chrome.exe"
) do if not defined BROWSER if exist "%%~B" set "BROWSER=%%~B"
if not defined BROWSER call :apppath chrome.exe
for %%B in (
  "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
) do if not defined BROWSER if exist "%%~B" set "BROWSER=%%~B"
if not defined BROWSER call :apppath msedge.exe

if not defined BROWSER (
  start "" "%URL%"
  exit /b 0
)

set "PROFILE=%LocalAppData%\DojutsuStudio\BrowserProfile"
if not exist "%PROFILE%" mkdir "%PROFILE%" >nul 2>&1
set "COMMON=--no-first-run --no-default-browser-check --hide-crash-restore-bubble --disable-session-crashed-bubble --noerrdialogs --disable-features=Translate --autoplay-policy=no-user-gesture-required --allow-file-access-from-files"

if "%MODE%"=="kiosk" (
  start "" "%BROWSER%" --kiosk "%URL%" --user-data-dir="%PROFILE%" %COMMON% %GPUFLAG%
) else (
  start "" "%BROWSER%" --app="%URL%" --window-size=1280,720 --user-data-dir="%PROFILE%" %COMMON% %GPUFLAG%
)
exit /b 0

rem The path Windows registers for an executable ("App Paths"), current user first
:apppath
set "APP=%~1"
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "foreach($r in 'HKCU','HKLM'){$p=(Get-ItemProperty -LiteralPath ($r+':\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\'+$env:APP) -ErrorAction SilentlyContinue).'(default)'; if($p){$p=$p.Trim([char]34); if(Test-Path -LiteralPath $p){$p; break}}}"`) do if not defined BROWSER set "BROWSER=%%P"
exit /b 0
