@echo off
setlocal
rem Builds LivelyRenameFix.exe from LivelyRenameFix.cs with the C# compiler that ships with Windows (.NET Framework 4.x).
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo [!] .NET Framework 4.x C# compiler not found. Enable ".NET Framework 4.8" in Windows Features.
  exit /b 1
)
"%CSC%" /nologo /target:winexe /optimize+ /platform:anycpu /win32manifest:LivelyRenameFix.manifest /r:System.Windows.Forms.dll /out:LivelyRenameFix.exe LivelyRenameFix.cs
if errorlevel 1 (
  echo [!] Build failed.
  exit /b 1
)
echo Built "%~dp0LivelyRenameFix.exe"
exit /b 0
