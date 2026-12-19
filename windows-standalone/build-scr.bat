@echo off
setlocal
rem Builds DojutsuStudio.scr from DojutsuStudio.cs with the C# compiler that ships with Windows (.NET Framework 4.x).
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo [!] .NET Framework 4.x C# compiler not found. Enable ".NET Framework 4.8" in Windows Features.
  exit /b 1
)
"%CSC%" /nologo /target:winexe /optimize+ /platform:anycpu /r:System.Management.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /out:DojutsuStudio.scr DojutsuStudio.cs
if errorlevel 1 (
  echo [!] Build failed.
  exit /b 1
)
echo Built "%~dp0DojutsuStudio.scr"
exit /b 0
