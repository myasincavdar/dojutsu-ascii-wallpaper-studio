<div align="center">

<img src="./.github/readme/logo.webp" alt="An ASCII Mangekyo Sharingan" width="220">

# Dojutsu ASCII Wallpaper Studio

**Anime eyes, drawn live in ASCII characters.**

A free, open-source live wallpaper for Lively Wallpaper and Wallpaper Engine, a Windows screen saver and a web page.<br>
Click to switch eyes. Hold the mouse button to cast a jutsu.

[![Latest release](https://img.shields.io/github/v/release/myasincavdar/dojutsu-ascii-wallpaper-studio?style=flat-square&label=release&color=c8102e)](https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/myasincavdar/dojutsu-ascii-wallpaper-studio/ci.yml?branch=main&style=flat-square&label=tests)](https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio/actions/workflows/ci.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue?style=flat-square)](./LICENSE)
[![Runs on Windows and in the browser](https://img.shields.io/badge/runs_on-Windows_%7C_browser-555?style=flat-square)](#quick-start)

<a href="https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio/releases/latest"><img alt="Download" src="https://img.shields.io/badge/Download-c8102e?style=for-the-badge" height="40"></a>
<a href="https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/"><img alt="Try in browser" src="https://img.shields.io/badge/Try_in_browser-24292f?style=for-the-badge" height="40"></a>
<a href="https://steamcommunity.com/sharedfiles/filedetails/?id=3859034786"><img alt="Steam Workshop" src="https://img.shields.io/badge/Steam_Workshop-1b2838?style=for-the-badge&logo=steam&logoColor=white" height="40"></a>

<img src="./.github/readme-preview.webp" alt="Eyes switching in the wallpaper" width="100%">

<sub>Recorded from the wallpaper. Everything you see is made of text characters.</sub>

[Quick start](#quick-start) · [Eyes and jutsu](#eyes-and-jutsu) · [Features](#features) · [Installation](#installation) · [Keyboard shortcuts](#keyboard-shortcuts) · [Questions](#questions-and-answers) · [Privacy](#privacy)

</div>

<br>

Animated anime eyes drawn live in ASCII characters with WebGL2: the Sharingan, Mangekyo, Rinnegan, Byakugan and other
dojutsu from Naruto and Boruto, plus eyes from Jujutsu Kaisen, Bleach, Code Geass, Hunter x Hunter, Tokyo Ghoul,
Chainsaw Man, Attack on Titan, Demon Slayer, Solo Leveling and Kara no Kyoukai. Each eye has its own pattern, colors
and movement: it follows the mouse, blinks, and its pattern turns. When the mouse rests, it looks around by itself. It runs as a live wallpaper in Lively Wallpaper and
Wallpaper Engine, as a Windows screen saver, and in the browser.

## Quick start

| Where | What to get | How |
|---|---|---|
| Wallpaper Engine | [Steam Workshop item](https://steamcommunity.com/sharedfiles/filedetails/?id=3859034786) | Subscribe. To install by hand instead, see [Wallpaper Engine](#wallpaper-engine-steam). |
| Lively Wallpaper | `DOJUTSU-STUDIO-Lively.zip` | Add the ZIP to Lively. See [Lively Wallpaper](#lively-wallpaper-windows-free). |
| Windows screen saver | `DOJUTSU-STUDIO-Windows.zip` | Extract it and run `Install-ScreenSaver.bat`. See [the screen saver](#windows-screen-saver-and-standalone-window). |
| macOS or Linux | a free program such as Plash or Hidamari | Show the Studio page as the wallpaper. See [macOS and Linux](#macos-and-linux). |
| Browser | nothing | Open the [web gallery](https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/). |
| Android phone or tablet | `DOJUTSU-STUDIO-Android.apk` | Install it, open it and tap *SET WALLPAPER*. See [Android live wallpaper](#android-live-wallpaper). |
| iPhone, iPad or a phone's browser | nothing | Open the [Studio page](https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/dojutsu-studio/index.html) and use *Add to Home Screen* in the browser's share or menu button. It then opens like an app; it does not become the wallpaper of the phone. |

Downloads are on the [Releases](../../releases) page:

- `DOJUTSU-STUDIO-Lively.zip`, or `DOJUTSU-STUDIO-Lively-Reactive.zip` if you want the audio and CPU effects (see below)
- `DOJUTSU-STUDIO-WallpaperEngine.zip`
- `DOJUTSU-STUDIO-Windows.zip`: screen saver and standalone window
- `DOJUTSU-STUDIO-Android.apk`: live wallpaper for Android 8 or newer
- `DOJUTSU-STUDIO-RGB-Bridge.zip`: bridge for the RGB keyboard and LED sync
- `DOJUTSU-STUDIO-Lively-Rename-Fix.zip`: only for Lively, if desktop icons cannot be renamed any more (see
  [Renaming desktop icons](#renaming-desktop-icons))
- a demo video and still images

## Eyes and jutsu

<table>
<tr>
<td width="25%" align="center"><img src="./.github/readme/eye-itachi-ms.webp" alt="Itachi's Mangekyo Sharingan" width="100%"><br><sub><b>Itachi</b> · Mangekyo Sharingan</sub></td>
<td width="25%" align="center"><img src="./.github/readme/eye-sasuke-rinnegan.webp" alt="Sasuke's Rinnegan" width="100%"><br><sub><b>Sasuke</b> · Rinnegan</sub></td>
<td width="25%" align="center"><img src="./.github/readme/eye-byakugan.webp" alt="Byakugan" width="100%"><br><sub><b>Hyuga</b> · Byakugan</sub></td>
<td width="25%" align="center"><img src="./.github/readme/eye-tenseigan.webp" alt="Tenseigan" width="100%"><br><sub><b>Tenseigan</b></sub></td>
</tr>
<tr>
<td width="25%" align="center"><img src="./.github/readme/eye-gojo-six-eyes.webp" alt="Gojo's Six Eyes" width="100%"><br><sub><b>Gojo</b> · Six Eyes</sub></td>
<td width="25%" align="center"><img src="./.github/readme/eye-makima.webp" alt="Makima's eye" width="100%"><br><sub><b>Makima</b></sub></td>
<td width="25%" align="center"><img src="./.github/readme/eye-geass.webp" alt="Lelouch's Geass" width="100%"><br><sub><b>Lelouch</b> · Geass</sub></td>
<td width="25%" align="center"><img src="./.github/readme/eye-almighty.webp" alt="Yhwach's eye" width="100%"><br><sub><b>Yhwach</b> · The Almighty</sub></td>
</tr>
</table>

Hold the left mouse button for half a second to cast the eye's jutsu. Each eye has its own, see [Jutsu](#jutsu).

Some jutsu and the *Amegakure* background contain flashing light. If you are sensitive to it, turn *Jutsu* off in the
Studio and choose another background.

<table>
<tr>
<td width="50%" align="center"><img src="./.github/readme/jutsu-amaterasu.webp" alt="Amaterasu, black flames around the eye" width="100%"><br><sub><b>Amaterasu</b> · Black Flames</sub></td>
<td width="50%" align="center"><img src="./.github/readme/jutsu-unlimited-void.webp" alt="Unlimited Void around Gojo's eye" width="100%"><br><sub><b>Unlimited Void</b> · Gojo</sub></td>
</tr>
</table>

Every eye is listed in [The eyes](#the-eyes). You can try all of them in the [web gallery](https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/).

## Features

- Click to switch to the next eye in your playlist, with a short morph between the two. If clicks, taps
  and long presses should do nothing, turn off *React to clicks and taps*.
- A short glitch disturbs the picture every few seconds and when the eye changes. *Glitch effect* turns it off.
- The name of the eye in Japanese (写輪眼, 輪廻眼, 六眼 and so on), above the title or upright at an edge of the
  screen: *Japanese name*, off by default. Each line of the title can be turned off or replaced
  by your own words, and both have their own size. The same goes for the clock: seconds, date, size.
- Hold the left mouse button for half a second (or press J) to cast the eye's jutsu: Amaterasu, Tsukuyomi, Susanoo,
  Kamui, Shinra Tensei, Unlimited Void, Malevolent Shrine and others. Each eye casts its own techniques in turn, or
  one chosen jutsu for every eye (see [Jutsu](#jutsu)).
- The Studio, a settings panel inside the wallpaper: playlists, presets, search, favorites, saved scenes, and import /
  export of `config.json`. The main options are also in the Lively and Wallpaper Engine panels.
- Each eye's own colors, a color theme, or two colors of your choice.
- Optional, all off by default:
  - two different eyes side by side (one above the other on a portrait screen), with combo presets and your own combos,
    clicks that change one eye or both, and jutsu cast by the eye you press
  - backgrounds (rain and dust, Amegakure lightning, Tsukuyomi moon, embers, black) and eye movement styles
  - a desktop clock (24-hour or 12-hour), the playing track and album-art colors (Lively), a day eye and a night eye,
    a sleep mode that drops to 12 FPS while the mouse is idle, and an OLED care mode that moves the picture a few
    pixels over time and dims the title and clock
  - reaction to system audio (Wallpaper Engine, the Lively Reactive edition or the browser microphone): bass drives the
    spin, the glow and shock waves, voices and melody the flames, at any volume and with a sensitivity setting
  - reaction to CPU / GPU load above the usual level (Lively Reactive edition), and synthesized sound effects
  - RGB keyboard and LED sync through a local bridge (OpenRGB, Razer Chroma, SteelSeries GG, OpenRazer, WLED,
    Hyperion, Home Assistant), with the left and right eye on the two halves of the keyboard; the devices get their own
    lighting back when the wallpaper stops
  - character sets (ASCII, katakana, Braille, binary, hand seals, hiragana, runes, blocks, manga dots) and a high-contrast
    manga filter
  - the whole picture written with your own text or with the Japanese name of the eye (character set *Own text*)
  - 4K PNG snapshots and 6-second WebM clips, in 16:9 or 9:16 (browser and standalone window)
  - a link to the current look, to share it or to keep it (browser and standalone window, see
    [Link to a look](#link-to-a-look))
  - the frame on screen as text: plain `.txt` (characters by brightness), colored `.html` or `.ans` with ANSI colors
    for a terminal, at the screen's size or smaller (160 to 40 characters wide), whole or cropped close on the eye as
    16:9, a 3:1 banner or a square (browser and standalone window)
- 60 FPS by default; it runs on integrated graphics, and the [performance settings](#performance) save power or keep heavy
  jutsu smooth. Nothing is sent over the network (see
  [Privacy](#privacy)).

## Installation

### Lively Wallpaper (Windows, free)

The wallpaper works in both current versions of Lively:

- The [Microsoft Store version](https://apps.microsoft.com/detail/9NTM2QC6QWS7) (tested with 2.8.1). It can show a
  subscription page at the start. This wallpaper does not need the subscription: close the page with its X.
- [Version 2.2.1 from GitHub](https://github.com/lively-community/lively/releases/tag/v2.2.1.0), which has no
  subscription page.

There are two Lively editions of the same wallpaper:

| ZIP | What Lively sends to the wallpaper | Extra CPU use |
|---|---|---|
| `DOJUTSU-STUDIO-Lively.zip` (recommended) | the playing track, pause and resume | none |
| `DOJUTSU-STUDIO-Lively-Reactive.zip` | the above, plus system audio and CPU / GPU load | about one CPU core on Lively 2.2.1 and 2.8.1, for as long as the wallpaper is shown |

Choose the Reactive edition only if you want the audio or CPU effects (both are off by default).

1. Add the ZIP to Lively:
   - Microsoft Store version: choose *+ Create → Upload your wallpaper → Browse files*, pick the ZIP and press
     *Continue*. Then click the wallpaper in *My Library*.
   - Version 2.2.1: drag the ZIP onto the Lively window, or use *+ → Choose a file*.
2. To keep changes you make in the Studio, turn on *Lively → Settings → Wallpaper → Web browser → Disk cache*. With
   Lively's default (off), every start uses a new browser profile, so Studio changes (scenes, playlist edits,
   settings) are lost when Lively restarts. The setting counts from the next start of the wallpaper. The Studio shows a
   note about it until it has seen that your changes survive a restart. Values from Lively's own *Customise* panel are
   always kept.
3. Lively's *Customise* panel has the main options and a *Reset Studio settings* button.
   Changes apply right away; Lively saves them when you press *OK*.
4. To open the Studio, click the desktop once (Lively only forwards clicks while the desktop has focus), move the mouse
   to the top-right corner and click *CONFIG*. To type in one of its text fields, double-click the field: after a single
   click the desktop can keep the keyboard.
5. Keyboard shortcuts only work if keyboard input is turned on in Lively:
   *Settings → Wallpaper → Wallpaper input → Keyboard*. Lively then also passes on what you type as the new name of a
   desktop icon, so a letter in the name can trigger a shortcut.

#### Renaming desktop icons

On recent versions of Windows 11, *Rename* on a desktop icon can close again at once while Lively shows a web wallpaper.
Lively passes the click to the wallpaper too, and the browser in the wallpaper then takes the keyboard focus away from
the name field. This happens with any web wallpaper (Lively issues
[#2947](https://github.com/lively-community/lively/issues/2947) and
[#3165](https://github.com/lively-community/lively/issues/3165)), and a page cannot prevent it. There are three ways
around it:

- Open the *Desktop* folder in File Explorer and rename the file there.
- Use the rename fix: extract `DOJUTSU-STUDIO-Lively-Rename-Fix.zip` to a folder that stays where it is, double-click
  `LivelyRenameFix.exe` and choose *Yes*. Clicks, jutsu and the Studio keep working, and one click is then
  enough to type in a text field of the Studio. It runs in the background, starts with Windows and changes only how
  Lively's wallpaper windows share the keyboard and the mouse with the desktop. It also ends the selection frame that the
  desktop draws while you drag something in the Studio. Open the file again to turn it off. It is not code-signed, so
  Windows may ask for confirmation, and *Smart App Control*, if it is on, can block it; the source code is in the ZIP.
  Tested with Lively 2.2.1 and its WebView2 player.
- Set *Lively → Settings → Wallpaper → Wallpaper input* to *Off*. The wallpaper then no longer reacts to the mouse, and the
  Studio cannot be opened.

### Wallpaper Engine (Steam)

- Workshop: subscribe to the [Steam Workshop item](https://steamcommunity.com/sharedfiles/filedetails/?id=3859034786).
- Manual install: extract `DOJUTSU-STUDIO-WallpaperEngine.zip` into
  `...\steamapps\common\wallpaper_engine\projects\myprojects\dojutsu-studio\`; it then appears under *Installed*. You
  can also open the editor, choose *Open wallpaper → Open from file* and pick `project.json`.
- All options are in Wallpaper Engine's properties panel. Audio reaction uses Wallpaper Engine's own audio feed.
- Wallpaper Engine's own FPS setting (*Settings → Performance*) is an upper limit for the wallpaper. Set it to 60 or
  more for smooth motion.
- Wallpaper Engine passes only mouse movement and the left button to wallpapers: no keyboard, right-click or mouse
  wheel. Open the Studio with the *CONFIG* button in the top-right corner (it shows on hover). Each tab at its top
  shows one section. A long section moves with the ▲ ▼ buttons next to ×, the playlist with its own ▲ ▼ rail, or by
  dragging. To cast a jutsu, hold the left button for half a second. Make sure mouse input for wallpapers is on in
  Wallpaper Engine's settings.

### Which settings win?

The host panel (Lively or Wallpaper Engine) and the Studio share the same settings. The most recent change wins and is
kept after a restart (in Lively only with *Disk cache* on, see above). *Reset Studio settings* clears what only the
Studio stores (playlist, favorites, scenes, your own combos and Studio changes); use the host's own reset for the values
in its panel.

### Which eye is shown?

With *Dual-eye mode* on, a *Dual-eye combo preset* sets both eyes. Otherwise *Lock single eye* sets the left eye and
*Right eye* the right one; when neither is set, the click playlist decides. This works the same way while the wallpaper
runs and after a restart.

In dual-eye mode a click normally changes the left eye. Two options change that:

- *Dual-eye independent click*: each half of the screen changes its own eye.
- *Dual-eye combo click*: both eyes change together, to the next combo. *Click mode* applies here too (in order, random
  or no change), and ← / → go through the combos. The list has the built-in combos and your own: choose two eyes in the
  Studio and press *Add this combo*.

When both are on, independent click is used.

On a portrait screen the left eye is the upper one and the right eye the lower one. Holding the left button on an eye
casts that eye's jutsu; J and *Cast Jutsu* in the Studio let the two eyes take turns.

### Windows screen saver and standalone window

1. Download `DOJUTSU-STUDIO-Windows.zip` and extract the whole ZIP to a folder that stays where it is; the screen saver
   runs from there. After moving the folder, run `Install-ScreenSaver.bat` again.
2. Standalone window: run `windows-standalone\Launch-Dojutsu-Studio.bat` (add `--fullscreen` for full screen, and
   `--gpu high` or `--gpu low` to choose the graphics card, see below).
3. Screen saver: run `windows-standalone\Install-ScreenSaver.bat`, then choose the wait time in the dialog that opens.
   *Settings* in that dialog opens a small window with the graphics card choice, *Show the eye on every monitor* and an
   *Open Studio* button; the screen saver uses the same Studio settings. Remove it with
   `Install-ScreenSaver.bat --uninstall`.
4. Google Chrome or Microsoft Edge is required. With several monitors the eye is on the main one and the others are
   black. *Show the eye on every monitor* (off by default) puts it on all of them; one browser then runs for each
   monitor, which needs more memory and graphics power.
5. Windows may ask for confirmation before it runs the downloaded `.bat` files, and SmartScreen before it runs the `.scr`
   file, because they are not code-signed. The `.bat` files are plain text. You can also build the `.scr` file yourself
   from `DojutsuStudio.cs` with `windows-standalone\build-scr.bat`, which uses the C# compiler included with Windows.

### Graphics card (computers with integrated and dedicated graphics)

<details>
<summary>How to use the dedicated card</summary>

On laptops with two graphics cards, Windows usually runs browsers, Lively and the Studio on the integrated card, and a
web page can't ask for another one (Chrome and Edge ignore WebGL's `powerPreference` on Windows). The integrated card is
enough: every jutsu was measured on Intel UHD Graphics. It also uses less power. To use the dedicated card:

- Screen saver and standalone window: choose *High performance* under *Graphics card* in the screen saver's *Settings*
  window (or double-click `DojutsuStudio.scr`). `Launch-Dojutsu-Studio.bat --gpu high` (`low`, `auto`) overrides it for
  the standalone window.
- Lively: run this once in a Command Prompt, then set the wallpaper again. It applies to all of Lively's web
  wallpapers and needs no administrator rights.

  ```
  reg add "HKCU\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments" /v Lively.Player.WebView2.exe /t REG_SZ /d --force_high_performance_gpu /f
  ```

  To undo it: `reg delete "HKCU\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments" /v Lively.Player.WebView2.exe /f`
- Browser and gallery: *Windows Settings → System → Display → Graphics*, add the browser and choose *High
  performance*. A choice made there for Chrome or Edge also takes priority over the screen saver's setting.
- Wallpaper Engine: web wallpapers run in `webwallpaper64.exe`. In *Windows Settings → System → Display → Graphics*,
  add `...\steamapps\common\wallpaper_engine\bin\webwallpaper64.exe`, choose *High performance*, then set the
  wallpaper again.

Tested on Windows 11 with Chrome, Lively 2.2.1, Wallpaper Engine 2.9.72 and an NVIDIA graphics card.

</details>

### Android live wallpaper

`DOJUTSU-STUDIO-Android.apk` shows the eye behind the home screen, with the same eyes, jutsu and Studio. It needs
Android 8 or newer. The app is not in the Play Store.

1. Download the APK from the [Releases](../../releases) page on the phone and open it. Android asks for permission to
   install apps from the browser or file manager, and Play Protect may ask too, because the app does not come from the
   Play Store.
   During 2027 Google introduces a check of the developer for apps from outside the Play Store, and this app is not
   registered for it. If your phone refuses to install it for that reason, unlock the developer options, turn on
   *Settings → System → Developer options → Allow apps from unverified developers* and follow the instructions. Android
   then waits 24 hours, once. After that, open the APK again and tap *Install anyway*
   ([Google's help page](https://support.google.com/android/answer/17588095?hl=en)).
2. Open *Dojutsu ASCII*, tap *SET WALLPAPER* and confirm in Android's preview.
3. A tap on an empty place of the home screen shows the next eye. Touching it with two fingers at the same time casts the
   jutsu. Holding one finger casts it too, but also opens the home screen's own menu. Until that jutsu is over, a tap does
   not change the eye.
   To turn this off, open the app and switch off *CONFIG → Playlist → React to clicks and taps*.
4. Changes you make in the app are on the home screen when you go back to it.
5. To update, install the newer APK over the old one. Your settings stay. Uninstalling the app deletes them.

The wallpaper draws only while the home screen is visible. It starts with 30 FPS and *Automatic resolution*; both can be
changed under *Perf*. Reaction to sound, RGB sync and the export of pictures and clips are not in the app.

It was tested on a phone and in emulators with Android 12, 14, 16 and 17. It needs an up-to-date *Android System
WebView*, which the Play Store installs: version 91 works, version 74 does not, and the app then says so. An [issue](../../issues) that says how it runs on your phone
helps.

### macOS and Linux

There is no package for macOS or Linux. A program that shows a web page as the wallpaper can open the Studio page instead:

```
https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/dojutsu-studio/
```

For a look of your own, set it up in the browser and use *Copy link to this look* (see [Link to a look](#link-to-a-look)).

| System | Free program | Steps |
|---|---|---|
| macOS | [Plash](https://sindresorhus.com/plash) | Add the address as a website. Clicks reach the page only in Plash's *Browsing Mode*, so turn it on to open the Studio. There are [older versions](https://sindresorhus.com/plash#older-versions) for macOS 15 and earlier. |
| Linux with GNOME | [Hidamari](https://flathub.org/apps/io.github.jeffshee.Hidamari) | Install it with `flatpak install flathub io.github.jeffshee.Hidamari` and enter the address as a web page. The eye follows the mouse, a click shows the next eye and *CONFIG* opens the Studio. |
| Linux with KDE Plasma 6, Hyprland or Sway | [wewa](https://github.com/ownself/wewa) | Run `wewa` followed by the address in a terminal. |

Only Hidamari was tested with this wallpaper so far, on a virtual screen in Ubuntu 24.04 and not on a real GNOME desktop.
Plash and wewa were not tested. An [issue](../../issues) that says what works on your computer helps.

Hidamari does not pause a web page behind full-screen programs. *Performance profile → Power saver* in the Studio lowers
the load.

### Web gallery

- Try every eye in your browser, cast jutsu and switch backgrounds:
  https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/
- The same gallery is `gallery.html` in the download; open it in a current browser.

## Keyboard shortcuts

These work in the browser, in the standalone window, and in Lively when keyboard input is on.

| Key | Action |
|---|---|
| Click / Space | Next eye in the playlist (each half separately with *Dual-eye independent click*, both eyes with *Dual-eye combo click*) |
| ← / → | Previous / next eye, or combo with *Dual-eye combo click* |
| 1 – 9 | Playlist slot 1–9 |
| C / Esc | Open / close the Studio |
| J | Cast the current eye's jutsu |
| Hold the left button / a finger for half a second | Cast the current eye's jutsu (*Jutsu on long press*, on by default) |
| Touch with two fingers at the same time | The same on touch screens; on Android's home screen it does not open the menu |
| Right-click | Cast the current eye's jutsu, when *Jutsu on right-click* is on (browser and standalone window) |
| P | Save a 4K desktop PNG (3840×2160) |
| T | Next color theme |
| G | Glitch effect, unless *Glitch effect* is turned off |
| H | Show / hide the title |
| R | Load `config.json` again |
| F | Full screen on / off (browser and standalone window) |

Shortcuts are ignored while you type in the Studio's text fields. They follow the letters printed on your keys; on
non-Latin layouts (Cyrillic, Greek, Arabic, Hebrew and others) they use the key positions of a US keyboard.

## The eyes

- Sharingan with one, two and three tomoe
- Mangekyo Sharingan of Itachi, Sasuke, Obito / Kakashi, Madara, Izuna, Shisui, Fugaku, Shin, Indra, Sarada, Naori,
  Naka, Baru, Rai and Hagoromo; Eternal Mangekyo of Sasuke and Madara
- Rinnegan, also of Sasuke, Momoshiki and Urashiki; Rinne-Sharingan
- Byakugan (Hyuga, Otsutsuki, golden), Tenseigan, Jougan, Kokugan, Senrigan
- Toad Sage, Snake Sage, Orochimaru, Nine-Tails, One-Tail (Shukaku), Six Paths
- Ketsuryugan, Ranmaru, Shion, Kogan
- Jujutsu Kaisen: Gojo, Sukuna. Bleach: Yhwach, Ichigo, Soul King, Ulquiorra, Rukia. Code Geass: Lelouch.
  Hunter x Hunter: Kurapika. Tokyo Ghoul: Kaneki. Chainsaw Man: Makima. Attack on Titan: Eren.
  Demon Slayer: Kokushibo. Solo Leveling: Sung Jinwoo. Kara no Kyoukai: Shiki Ryougi.

<details>
<summary>All eye IDs</summary>

| Group | IDs used in `config.json` |
|---|---|
| Sharingan | `one-tomoe`, `two-tomoe`, `three-tomoe` |
| Mangekyo Sharingan | `itachi-ms`, `sasuke-ms`, `obito-ms`, `madara-ms`, `izuna-ms`, `shisui-ms`, `fugaku-ms`, `shin-ms`, `indra-ms`, `sarada-ms`, `naori-ms`, `naka-ms`, `baru-ms`, `rai-ms`, `hagoromo-ms` |
| Eternal Mangekyo | `sasuke-ems`, `madara-ems` |
| Rinnegan | `rinnegan`, `sasuke-rinnegan`, `momoshiki-gold`, `momoshiki-red`, `urashiki-blue`, `rinne-sharingan` |
| Byakugan and Otsutsuki | `byakugan`, `otsutsuki-byakugan`, `golden-byakugan`, `tenseigan`, `jougan`, `kokugan`, `senrigan` |
| Sage, serpent and tailed beast | `sage-mode`, `snake-sage`, `orochimaru`, `kurama`, `shukaku`, `six-paths` |
| Movie and novel | `ketsuryugan`, `ranmaru`, `shion`, `kogan` |
| Other series | `gojo-six-eyes` (JJK), `sukuna` (JJK), `geass` (Code Geass), `kurapika` (H×H), `kaneki` (Tokyo Ghoul), `makima` (Chainsaw Man), `almighty` (Bleach), `eren-founding` (AoT), `ichigo-hollow` (Bleach), `soul-king` (Bleach), `ulquiorra` (Bleach), `rukia-bankai` (Bleach), `kokushibo` (Demon Slayer), `jinwoo` (Solo Leveling), `shiki` (Kara no Kyoukai) |

</details>

## Jutsu

Hold the left mouse button (or a finger) on the wallpaper for half a second, press J, or use *Cast Jutsu* in the
Studio. A short click still switches the eye. *Jutsu on long press* (on by default) and *Jutsu on right-click* (off by
default, because right-click also opens the desktop menu) are in the Studio; *Jutsu on long press* is also in Lively and
Wallpaper Engine. Neither of them passes right-clicks to the wallpaper (they open the desktop menu), so hold the left
button there. With *React to clicks and taps* off, neither of the two is used. Lively passes keys only when keyboard input is turned on in its settings; Wallpaper Engine passes none. Each eye casts its own techniques in turn: Itachi casts Tsukuyomi,
then Amaterasu, then Susanoo. *Signature Jutsu type* picks one jutsu for every eye instead. *Automatic jutsu* (off by
default) lets the eye cast by itself, every 30 seconds to every 10 minutes, without a click. Amaterasu, Kamui
and Object Manipulation happen where the mouse pointer is, or beside the eye when the mouse hasn't moved for a while. Susanoo and the
marks of the toad sage take the color of the eye's owner. Susanoo also carries its owner's weapons: a burning sword and a
round mirror (Itachi), a sword and black flames (Sasuke, Indra), two swords (Madara) or a lance (Shisui).

<details>
<summary>Which eye casts which jutsu</summary>

| Jutsu | Cast by |
|---|---|
| Amaterasu (Black Flames) | `itachi-ms`, `sasuke-ms`, `sasuke-ems` |
| Tsukuyomi (Red Sky Genjutsu) | `itachi-ms` |
| Kamui (Space-Time Vortex) | `obito-ms` |
| Shinra Tensei (Repulsion Wave) | `rinnegan` |
| Byakugan (360° Vision) | `byakugan`, `otsutsuki-byakugan`, `golden-byakugan` |
| Izanagi | `naka-ms`, `baru-ms`, `rai-ms` |
| Kotoamatsukami (Shisui Genjutsu) | `shisui-ms` |
| Izanami (Time Loop) | `naori-ms` |
| Daikokuten (Black Cubes) | `kokugan` |
| Omnipotence (Rewrite Wave) | `senrigan` |
| Tailed Beast Bomb (Kurama) | `kurama`, `six-paths` |
| Susanoo | `itachi-ms`, `sasuke-ms`, `madara-ms`, `shisui-ms`, `indra-ms`, `sasuke-ems`, `madara-ems`, `sasuke-rinnegan` |
| Chibaku Tensei (Gravity Sphere) | `rinnegan`, `sasuke-rinnegan` |
| Infinite Tsukuyomi (Rinne Moon) | `rinne-sharingan` |
| Eight Trigrams Palm Rotation (Kaiten) | `byakugan` |
| Truth-Seeking Balls | `hagoromo-ms`, `tenseigan`, `six-paths` |
| Unlimited Void (Gojo) | `gojo-six-eyes` |
| Malevolent Shrine (Sukuna) | `sukuna` |
| Geass (Lelouch) | `geass` |
| Getsuga Tensho (Ichigo) | `ichigo-hollow` |
| Cero Oscuras (Ulquiorra) | `ulquiorra` |
| Hakka no Togame (Rukia) | `rukia-bankai` |
| Kagune (Kaneki) | `kaneki` |
| Chain Jail (Kurapika) | `kurapika` |
| Domination (Makima) | `makima` |
| The Almighty (Yhwach) | `almighty`, `soul-king` |
| The Paths (Eren) | `eren-founding` |
| Sage Art: Rasenshuriken (Naruto) | `sage-mode` |
| Genjutsu (Sharingan) | `one-tomoe`, `two-tomoe`, `three-tomoe`, `izuna-ms`, `fugaku-ms` |
| Ohirume (Sarada) | `sarada-ms` |
| Object Manipulation (Shin) | `shin-ms` |
| Blood Dragon Ascension (Chinoike) | `ketsuryugan` |
| Genjutsu (Ketsuryugan) | `ketsuryugan` |
| Dimensional Path (Boruto) | `jougan` |
| Chakra Ghosts (Ranmaru) | `ranmaru` |
| Shrine Seal (Shion) | `shion` |
| Clairvoyance (Kogan) | `kogan` |
| Amenotejikara (Sasuke) | `sasuke-rinnegan` |
| Ninjutsu Absorption (Momoshiki) | `momoshiki-gold`, `momoshiki-red` |
| Chakra Fishing (Urashiki) | `urashiki-blue` |
| Eight Branches (Orochimaru) | `orochimaru` |
| Golden Wheel (Toneri) | `tenseigan` |
| Amenominaka (Kaguya) | `rinne-sharingan` |
| White Rage (Kabuto) | `snake-sage` |
| Moon Breathing (Kokushibo) | `kokushibo` |
| Sand Burial (Shukaku) | `shukaku` |
| Arise (Sung Jinwoo) | `jinwoo` |
| Lines of Death (Shiki) | `shiki` |

</details>

## Performance

The section *Performance* in the Studio, also in the Lively and Wallpaper Engine panels, decides how much work the
wallpaper gives the graphics card. Everything is off or at full quality by default.

| Setting | What it does |
|---|---|
| *Performance profile* | sets the four settings below together; *Own settings* uses your own values |
| *FPS limit* | 15 to 144 frames per second, never more than the monitor shows. With two monitors the main one can set the pace: a 144 Hz second monitor next to a 60 Hz main monitor got 60 |
| *Resolution* | 50 to 100 %; the layout stays the same and the characters get softer. 75 % needs about half the graphics power |
| *Automatic resolution* | lowers the resolution only while the graphics card cannot keep up, for example during a heavy jutsu on a large screen, and raises it again afterwards |
| *Calm FPS* | fewer frames while the mouse has not moved for 2 seconds and no jutsu runs; 0 turns it off |
| *Power saver on battery* | uses the profile *Power saver* while the PC runs on battery, if the browser or app reports it |

| Profile | FPS limit | Resolution | Automatic resolution | Calm FPS |
|---|---|---|---|---|
| Power saver | 30 | 75 % | on | 15 |
| Balanced | 60 | 100 % | on | 30 |
| Best quality | 144 | 100 % | off | off |

The line *Now* in the Studio shows the frames per second, the time the graphics card needs for a frame and the size at
which the picture is drawn. Snapshots, clips and text exports always have the full resolution.

## Link to a look

*Copy link to this look* in the Studio (section *Export*, in the browser and in the standalone window) copies a link that
opens the web page with the eye, colors, size, atmosphere, characters, title and clock you see. A look in dual-eye mode
keeps both eyes. The link does not contain your playlist, scenes, sound or RGB settings. Whoever opens it sees the look
without losing their own settings: nothing is saved until they change something in the Studio.

<details>
<summary>What is in the link</summary>

The link names only what differs from the default settings, for example `?eye=kurama&look=1&atmo=embers&glow=90`. With
`look=1` the page starts from the defaults; without it, the other settings are the visitor's own.

| Parameter | Setting |
|---|---|
| `eye`, `dual`, `second`, `gap` | eye ID, dual-eye mode (0 or 1), ID of the right eye, dual-eye spacing |
| `theme`, or `main` and `hot` | theme ID, or two colors as `rrggbb` |
| `density`, `glow`, `spin`, `charset`, `manga` | character size, glow and pattern speed in percent, character set, manga filter |
| `atmo`, `behavior`, `bg` | atmosphere, eye movement, background on or off |
| `escale`, `offx`, `offy` | eye size and position in percent |
| `hud`, `hudpos`, `tname`, `tsub`, `tcount`, `tsize` | title, its position, its three lines (0 or 1), its size in percent |
| `kanji`, `ksize` | Japanese name (`above`, `right` or `left`), its size in percent |
| `clock`, `clockpos`, `clock12`, `clocksec`, `clockdate`, `clocksize` | clock, its position, 12-hour clock, seconds, date, size in percent |
| `jtype` | jutsu ID for every eye |
| `jauto` | seconds between two automatic jutsu (10 to 3600), 0 = off |

</details>

## config.json

<details>
<summary>Details and an example</summary>

`dojutsu-studio/config.json` contains every option, and its `_help` block lists the valid values and all eye and
theme IDs. It is only used on the first run; after that, your Studio changes are saved and take priority. Press R (or
*Reload config.json* in the Studio) to apply an edited file; empty lists of favorites, combos or scenes in it leave yours
as they are. In a browser you can also drop a JSON file onto the page
or use *Import JSON*. Lively and Wallpaper Engine block downloads and the microphone, so snapshots, clips, the
config.json export and the microphone are only offered in the browser and the standalone window.

A playlist entry is either an eye ID or an object with overrides:

```json
{ "playlist": ["itachi-ms", { "eye": "sasuke-ems", "theme": "susanoo", "spinSpeed": 150, "aura": 1.2 }] }
```

</details>

## Scripting API

<details>
<summary>Methods and an example</summary>

The page exposes `window.DOJUTSU` for your own scripts (for example in a browser console or a custom host page).
Methods that change settings save them, like the Studio panel does.

| Member | What it does |
|---|---|
| `setEye(id, instant)` | Show an eye by its ID (see the table above) |
| `setPlaylist(ids)` | Replace the click playlist; unknown IDs are skipped |
| `applyConfig(obj)` | Apply settings in the `config.json` format; the eye on screen only changes with `playlist` or `startIndex` |
| `prop(name, value)` | Set one option the way Lively and Wallpaper Engine do (dropdowns take the option's index) |
| `setTheme(idOrIndex)` | Use one of the color themes |
| `applyScene(name)` | Load a built-in or saved scene |
| `castJutsu(side)` | Cast the current eye's jutsu once; in dual-eye mode `side` is `'left'` or `'right'`, and without it the eyes take turns |
| `capture4K(download, mobile)` | Render a 4K PNG; returns a data URL |
| `exportAscii(format, download, opts)` | The frame on screen as text: `'txt'`, `'html'` (colored) or `'ansi'` (24-bit color codes); returns the text and downloads it if `download` is `true`. `opts.cols` sets the characters per line (20 to 400); `opts.shape` is `'screen'` or, cropped close on the eye, `'16:9'`, `'3:1'` or `'1:1'` |
| `openConfig(open)` | Open or close the Studio panel |
| `resetDefaults()` | Same as *Reset Studio settings* |
| `on(event, fn)` / `off(event, fn)` | Listen to `eyeChange`, `jutsuCast`, `rgbFrame` and `sleepChange` |
| `dispose()` | Stop drawing and release the GPU, audio and timers |
| `eyes`, `themes`, `cfg`, `state` | The eye and theme tables, the current settings and the animation state (read only) |

```js
DOJUTSU.on('eyeChange', ({ id, name }) => console.log('now showing', name));
DOJUTSU.setPlaylist(['itachi-ms', 'sasuke-ems', 'rinnegan']);
```

</details>

## RGB keyboard and LED sync (optional)

Download `DOJUTSU-STUDIO-RGB-Bridge.zip`, extract it, double-click `Start-RGB-Bridge.bat` and turn on *RGB keyboard / LED
sync* in the wallpaper's settings. *RGB status* in the Studio shows whether it works. The package has its own copy of
Python. The bridge listens on `127.0.0.1:17420` and only accepts colors from the wallpaper itself. Devices, options and
starting it with Windows: [`rgb-bridge/README-RGB.md`](./rgb-bridge/README-RGB.md).

## Development

<details>
<summary>Build, test and folder layout</summary>

Everything is generated from `dojutsu-studio/index.html`, which is the single source:

```bash
python scripts/build.py                      # config.json, Lively and WE manifests, wallpaper-engine/, gallery data, the 3 ZIPs
python scripts/verify_all.py --static-only   # files, schemas, packages and security checks (pip install -r requirements-ci.txt)
python scripts/verify_all.py                 # the above plus tests in Chrome on Windows (pip install -r requirements-test.txt)
python scripts/verify_all.py --engines firefox,webkit   # only the page in other browsers, on any system (python -m playwright install firefox webkit)
python scripts/build_android.py --keystore KEY.jks --version 11.7   # the Android app (needs a JDK and the Android SDK)
python scripts/render_previews.py            # renders wallpaper-engine/preview.gif, the square Workshop preview
python scripts/render_previews.py --gallery  # draws the pictures of the eyes in gallery/ (add eye IDs to draw only those)
```

The build and the quick checks run on any OS; the full suite needs Windows and Chrome. GitHub Actions runs both on
every push and pull request, tests the page in other browsers on Linux and macOS, and builds a draft release when a
`v*` tag is pushed (see CONTRIBUTING.md).

```text
├── dojutsu-studio/        Studio (index.html is the source), config.json, Lively manifests, thumbnail, preview.gif;
│                          manifest.webmanifest, sw.js and icons for the page on a phone's home screen
├── wallpaper-engine/      Wallpaper Engine project: preview.gif (render_previews.py) and generated project.json and copies
├── windows-standalone/    screen saver source and build script, launcher, installer
├── android/               live wallpaper for Android: three Java files around the same page
├── lively-rename-fix/     small program for Lively users who cannot rename desktop icons: source and build script
├── rgb-bridge/            local RGB bridge to OpenRGB, Razer Chroma, SteelSeries GG, OpenRazer, WLED, Hyperion and Home Assistant
├── scripts/               build.py, build_android.py, verify_all.py, render_previews.py
├── gallery.html           gallery of all eyes (index.html redirects here on GitHub Pages)
├── sitemap.xml            the addresses of the web pages, for search engines
├── google*.html           proof for Google Search Console, must stay
├── gallery/               a small picture of each eye (render_previews.py --gallery), the picture for link previews
├── .github/               CI and release workflows, issue forms, pull request template, Dependabot, README images
├── CHANGELOG.md, NOTICE.md, LICENSE
└── CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md
```

</details>

## Questions and answers

**Is it free?** Yes, and the source code is open (GPL-3.0). Lively Wallpaper can be used for free
too; this wallpaper does not need the subscription that Lively's Microsoft Store version offers. Wallpaper Engine is a
paid program on Steam.

**Is it heavy on the PC?** It runs at 60 FPS by default, and every jutsu was measured on Intel UHD integrated graphics.
*Performance profile → Power saver* limits it to 30 FPS at 75 % resolution.

**Does it work on macOS, Linux or a phone?** In the browser, yes: the page needs only a current browser with WebGL2, and
every eye and jutsu is tested in the engines of Chrome, Firefox and Safari. On a phone, a tap shows the next eye and
holding casts the jutsu. Added to the home screen, the page opens without the browser's bars and also without a
connection. On Android an app makes it the wallpaper, see [Android live wallpaper](#android-live-wallpaper); iPhones do
not allow this. The other packages and the screen saver are for Windows. On macOS and Linux another program can show
the page as the wallpaper, see [macOS and Linux](#macos-and-linux).
The RGB bridge also runs on Linux.

**Why can I no longer rename desktop icons?** This is a problem of Lively with web wallpapers on recent versions of
Windows 11. See [Renaming desktop icons](#renaming-desktop-icons) for three ways around it.

**Is it official?** No, it is an unofficial fan project.

## Contributing and support

- Bugs and ideas: open an issue. The forms ask for what is needed to reproduce a problem.
- Code, new eyes and documentation: see [CONTRIBUTING.md](./CONTRIBUTING.md). Code, comments, issues and pull
  requests are in English so that everyone can follow them.
- Security problems: report them privately as described in [SECURITY.md](./SECURITY.md), not in a public issue.
- Please follow the [code of conduct](./CODE_OF_CONDUCT.md).

## Privacy

- Nothing is sent anywhere. A Content-Security-Policy blocks every external address; the only network access the page
  may use is the optional RGB bridge on `127.0.0.1` / `localhost`.
- Settings are stored in the `localStorage` of the browser or host on your device. *Reset Studio settings* clears them.
- The published web page keeps a copy of its own files (about 1 MB) in the browser, so that it also opens without a
  connection. Clearing the site's data in the browser removes it.
- The Android app asks for no permissions and has no internet access. Its settings are not copied to Android's cloud backup.
- Optional inputs are only used in memory and never stored or sent: the browser microphone (only after you click
  *Enable Browser Mic Input*), Lively's information about the playing track (and, in the Reactive edition, system
  audio levels and CPU / GPU load), and Wallpaper Engine's audio levels. The hosts send these while the wallpaper
  runs; the wallpaper ignores them unless the matching option is on.

## Disclaimer and license

This is an unofficial, non-commercial fan project. All eyes are drawn by shader code written for this project; no
footage, scans, sprites, audio or studio material is included. Names and characters belong to their rights holders;
see [NOTICE.md](./NOTICE.md). The source code is released under the [GNU General Public License v3.0](./LICENSE) or
any later version.
