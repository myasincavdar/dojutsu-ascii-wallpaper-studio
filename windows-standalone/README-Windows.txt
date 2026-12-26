Dojutsu ASCII Wallpaper Studio - Windows Standalone & Screen Saver
==================================================================

Requirements: Windows 10/11 with Google Chrome or Microsoft Edge.
Extract the whole ZIP to a folder that stays where it is: the launcher and the screen saver open ..\dojutsu-studio\ from
there. After moving the folder, run "Install-ScreenSaver.bat" again.
Windows may show a security warning before it runs a downloaded file. The .bat files are plain text you can read.

1. Standalone window (no wallpaper app needed)
   - Double-click "Launch-Dojutsu-Studio.bat" for a frameless window.
   - "Launch-Dojutsu-Studio.bat --fullscreen" opens it full-screen (press Alt+F4 to close).
   - "Launch-Dojutsu-Studio.bat --gpu high" uses the dedicated graphics card, "--gpu low" the integrated one and
     "--gpu auto" lets Windows choose. Without --gpu, the choice from the screen saver's Settings window is used.
   - Settings you change in the Studio ([C] CONFIG, top-right corner) are saved in
     %LOCALAPPDATA%\DojutsuStudio\BrowserProfile and are shared with the screen saver.

2. Windows screen saver (.scr)
   - Run "Install-ScreenSaver.bat", then choose the wait time in the Screen Saver Settings dialog.
   - "Settings..." in that dialog (or a double-click on DojutsuStudio.scr) opens a small window: choose the
     graphics card there, or click "Open Studio" to change how the screen saver looks.
   - With several monitors the eye is on the main one and the others are black. To have it on all of them, turn on
     "Show the eye on every monitor" in the same window. One browser then runs for each monitor, which needs more
     memory and graphics power.
   - Move the mouse, press a key or click to exit.
   - The small picture in the Screen Saver Settings dialog stays black (no thumbnail preview); use "Preview".
   - Remove it with "Install-ScreenSaver.bat --uninstall".
   - DojutsuStudio.scr is not code-signed, so SmartScreen may ask for confirmation. To build it yourself from
     DojutsuStudio.cs, run "build-scr.bat" (uses the C# compiler included with Windows' .NET Framework 4.x).

3. Web gallery
   - Open "..\gallery.html" in a current browser.

4. Graphics card (computers with integrated and dedicated graphics)
   - Windows usually gives browsers the integrated card, and the page cannot choose another one. The integrated
     card is enough and uses less power. To use the dedicated card, choose "High performance" in the screen
     saver's Settings window (screen saver and standalone window) or use "--gpu high" (standalone window).
   - If Chrome or Edge has its own choice under Windows Settings > System > Display > Graphics, Windows uses
     that one instead.
   - Lively: see "Graphics card" in the README at
     https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio

5. Lively Wallpaper / Wallpaper Engine (live desktop wallpaper)
   - Use DOJUTSU-STUDIO-Lively.zip (or DOJUTSU-STUDIO-Lively-Reactive.zip for audio / CPU reactivity) or
     DOJUTSU-STUDIO-WallpaperEngine.zip from the GitHub Releases page.
