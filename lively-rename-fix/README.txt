Rename fix for Lively Wallpaper
===============================

On recent versions of Windows 11, "Rename" on a desktop icon closes again at once while Lively shows a web wallpaper. This
small program lets you rename icons again. Clicks on the wallpaper keep working.

Turn it on
  1. Extract the ZIP to a folder that stays where it is.
  2. Double-click LivelyRenameFix.exe and choose Yes.
  It runs in the background, without a window, and starts with Windows. No administrator rights are needed. It sleeps
  until another window comes to the front, looks every two seconds, and uses about 10 to 16 MB of memory.

Turn it off
  Double-click LivelyRenameFix.exe again and choose Yes. Do this before you move, replace or delete the folder.

Good to know
  - LivelyRenameFix.exe is not code-signed, so Windows may ask for confirmation, and Smart App Control, if it is on, can
    block it. To build it yourself from LivelyRenameFix.cs, run build.bat (uses the C# compiler included with Windows'
    .NET Framework 4.x).
  - If keyboard input is on in Lively's settings, Lively also passes the letters of a new icon name to the wallpaper, and
    they can trigger its shortcuts.
  - The first click on the desktop after Lively has shown a new wallpaper can still lose the focus. Click once more.
  - Text fields in a wallpaper get no keys while the fix is on. The Studio of this wallpaper is an exception from version
    11.10 on: its text fields work, and icons can be renamed while it is open.
  - If you start Lively as administrator, the fix needs administrator rights too.
  - Tested with Lively 2.2.1 from GitHub and its WebView2 player (Lively.Player.WebView2.exe).

What it does
  Lively passes every click on the desktop to the wallpaper as well, also the click on "Rename". The browser in the
  wallpaper then takes the keyboard focus, and the name field closes. That is possible because Windows joins the input
  of the desktop and the wallpaper. The program separates the two again; Lively's clicks still arrive. When you click a
  text field of the Studio, the program hands the keyboard to it, and the two are joined until you leave the field. They
  are also joined again when the fix ends. While you drag something in the Studio, for example a slider, the program
  ends the selection frame that the desktop would draw. It changes nothing else and uses no network.
  The only thing it stores is its entry for the start with Windows, in
  HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run.

https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio
License: GPL-3.0-or-later, see LICENSE.
