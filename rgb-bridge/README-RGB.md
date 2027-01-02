# RGB keyboard and LED sync bridge

A small local program (`127.0.0.1:17420`) that sets the colors of your keyboard, mouse, RAM, fans and LED strips to
match Dojutsu ASCII Wallpaper Studio while it runs.

## Start

On Linux see [Linux and macOS](#linux-and-macos).

1. Download `DOJUTSU-STUDIO-RGB-Bridge.zip` from the release and extract it. It has its own copy of Python, so nothing
   needs to be installed. With Python 3.8 or newer you can also use the `rgb-bridge` folder of the repository or of
   `DOJUTSU-STUDIO-Windows.zip`; no extra packages are needed.
2. Open the program of your devices: OpenRGB, Razer Synapse or SteelSeries GG (see [Supported hardware](#supported-hardware)).
   You can also open it later; the bridge looks for it every few seconds.
3. Double-click `Start-RGB-Bridge.bat`.
4. Turn on *RGB keyboard / LED sync* in the Studio (*CONFIG* button, or C) or in Lively / Wallpaper Engine.

*RGB status* in the Studio shows whether it works:

| Status | Meaning |
|---|---|
| connected | A program for your devices takes the colors. If Razer devices still do not change, see [Supported hardware](#supported-hardware). |
| bridge not running | Start `Start-RGB-Bridge.bat` (Linux and macOS: `start-rgb-bridge.sh`). |
| no RGB program found | The bridge runs, but none of the programs above answers. The window of the bridge shows more about OpenRazer, Hyperion and Home Assistant. |
| set by another wallpaper | Two wallpapers use the sync, for example one on each screen. The one you clicked last sets the colors. |
| console preview only | The bridge was started with `--backend preview`. |

To start the bridge with Windows, without a window, double-click `Autostart-On.bat`. `Autostart-Off.bat` ends it and turns
this off again; do that before you move or delete the folder. Both only change an entry of your own user account
(`HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`).

### Linux and macOS

The bridge needs Python 3.8 or newer, which most Linux distributions include. Extract the release file or use the
`rgb-bridge` folder of the repository, open a terminal in it and run:

```sh
sh start-rgb-bridge.sh
```

Then open the Studio (`dojutsu-studio/index.html`) in a browser on the same computer and turn on *RGB keyboard / LED
sync*. Options work as on Windows: `sh start-rgb-bridge.sh --brightness 0.6`. Ctrl+C, closing the terminal or
`sh start-rgb-bridge.sh --stop` ends the bridge and hands the lights back.

For Razer devices on Linux you need OpenRGB or [OpenRazer](https://openrazer.github.io/#download):

1. Install OpenRazer as its page describes for your distribution. The bridge also needs its Python library, the package
   `python3-openrazer` (Arch Linux: `python-openrazer`).
2. Add yourself to the group `plugdev` if the page asks for it, then restart the computer:
   `sudo gpasswd -a $USER plugdev`
3. Start the bridge. It finds OpenRazer by itself. If you start the bridge with a Python of your own (venv, pyenv), that
   Python does not have the library; `start-rgb-bridge.sh` uses `/usr/bin/python3` first for this reason.

To start the bridge when you log in, save this as `~/.config/autostart/dojutsu-rgb-bridge.desktop` with your own path:

```ini
[Desktop Entry]
Type=Application
Name=Dojutsu RGB bridge
Exec=sh "/home/you/rgb-bridge/start-rgb-bridge.sh" --quiet
Terminal=false
```

Razer Synapse is a Windows program, and SteelSeries GG exists for Windows and macOS. The bridge was started on Ubuntu, but
not yet on a Mac. OpenRGB, WLED, OpenRazer, Hyperion, HyperHDR and Home Assistant were only tested with stand-in programs so
far, not with real devices. If you use one of them, please [report](https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio/issues) how it works.

## What it does

- The LEDs take the colors of the current eye, including custom colors and album-art colors.
- In dual-eye mode the left half of the keyboard shows the left eye and the right half the right eye (for example
  Sasuke's Eternal Mangekyo in red and the Rinnegan in violet). With OpenRGB the split follows the keyboard's key
  matrix, and LED strips and fans are split along their LED order. Razer Chroma and SteelSeries GG split keyboards
  along a 22 x 6 key grid.
- Jutsu, click flashes, audio bass and Amegakure lightning briefly switch the LEDs to the bright `hot` color, at most
  three times per second, and sleep mode dims them. With reduced motion in Windows the flashes are weaker.
- *RGB brightness* in the Studio, Lively and Wallpaper Engine sets the brightness of the LEDs (10 to 100 %).
- When the wallpaper pauses or closes, or you turn the sync off, the devices get their own lighting back. If the
  wallpaper ends without a message, this happens after 10 seconds. OpenRGB devices return to the mode and colors they
  had before, and WLED to its preset or colors. OpenRazer devices and Home Assistant lamps get back what they showed
  before, and Hyperion returns to its previous source. If the bridge is ended by force (Task Manager, `kill -9`), it can't
  do this: Hyperion then returns after 15 seconds, and the others keep the last color until you change it.

## Security

The bridge only listens on `127.0.0.1` and only accepts colors from the wallpaper itself: `file://` pages (Wallpaper
Engine, standalone window), Lively's `https://<id>.localhost` pages, and `http://127.0.0.1` / `localhost` pages. It
refuses requests from other websites and requests whose `Host` header is not a loopback address (DNS rebinding). Web
pages it accepts only learn whether a program takes the colors; the program and device names are only visible to local
tools such as `curl http://127.0.0.1:17420/health`. No web page can stop the bridge.

Only `fetch()` requests are accepted, so form posts and page loads from other websites are refused even when the
browser sends them with the origin `null`. `file://` pages also use the origin `null`, and so can sandboxed iframes on
other websites; the most such a page could do is change your LED colors while the bridge runs. If you only use Lively
or a browser, turn this off with `--strict-origin`. To use RGB sync from a copy hosted on the web (for example your
GitHub Pages gallery), allow that site explicitly:

```bat
Start-RGB-Bridge.bat --strict-origin --allow-origin https://<your-name>.github.io
```

The bridge also limits what devices and other local programs can do to it. It connects to OpenRGB, Razer Chroma,
SteelSeries GG, WLED, Hyperion and Home Assistant without a proxy and doesn't follow redirects, limits the size and time of every reply, talks to
every program on its own thread so a slow device can't block the others, closes connections that stall, and prints only plain
text from requests to the console. It reads the SteelSeries GameSense address from GG's `coreProps.json` and only uses
it if the host is `127.0.0.1`, `localhost` or `::1`.

The bridge never searches your network. WLED, Hyperion and Home Assistant are off until you give their address. Tokens are
read from a text file, not from an option, because other programs can see the options of a running program. The bridge
sends a token only to the address you gave and never shows it, neither in the console nor in `/health`. With an `http://`
address the token is not encrypted on the way, so use one only in a network you trust, or an `https://` address.

## Supported hardware

1. OpenRGB (recommended; Razer, Corsair, Logitech, ASUS Aura, MSI, SteelSeries, HyperX, Gigabyte and more)
   Open [OpenRGB](https://openrgb.org/), go to the *SDK Server* tab and click *Start Server* (`127.0.0.1:6742`).
2. Razer Chroma (Synapse): turn on Chroma Connect in Synapse.
   - Keyboards: the left half shows the left eye and the right half the right eye.
   - Mice: the left side strip and the wheel show the left eye, the right side strip and the logo the right eye.
   - Headsets, mousepads, keypads and Chroma Link devices show the main color (the left eye).
   - Nothing changes although the status is *connected*: the Windows service *Razer Chroma SDK Service* is probably not
     running. Synapse then takes the colors without showing them, and the window of the bridge says so. Open *Services*
     in the Start menu and start it. If the devices still do not change, restart it once. With the startup type
     *Automatic* it also runs after the next start of Windows.
3. SteelSeries GG (GameSense): keep SteelSeries GG open. The bridge reads GG's address from
   `%PROGRAMDATA%\SteelSeries\SteelSeries Engine 3\coreProps.json` and registers in GG as
   "Dojutsu ASCII Wallpaper Studio".
   - Keyboards with per-key RGB (for example Apex Pro and Apex 7): the left half of the keys shows the left eye and
     the right half the right eye.
   - Mice, headsets, mousepads and keyboards with a few lighting zones instead of per-key RGB (for example Apex 3):
     every zone shows the main color (the left eye). There is no left / right split on these devices.
   - When the bridge ends (Ctrl+C or closing its window), it removes itself from GG.
4. OpenRazer (Linux): see [Linux and macOS](#linux-and-macos).
   - Devices with an LED matrix, such as most keyboards and mice, are split into a left and a right half and show the flashes.
   - The others, such as headsets and simple mice, store every color they get. They only get the steady color of the eye,
     one second after it has stopped changing. A wheel shows the left eye and a logo the right eye.
   - *Effect sync* of OpenRazer is off while the bridge sets the colors, and on again afterwards.
5. WLED (ESP8266 / ESP32 LED strips): `Start-RGB-Bridge.bat --wled http://192.168.1.50`. The primary color is the left
   eye and the secondary color the right eye.
6. [Hyperion](https://hyperion-project.org/) and [HyperHDR](https://github.com/awawa-dev/HyperHDR), the light behind a TV or
   monitor: `Start-RGB-Bridge.bat --hyperion http://127.0.0.1:8090`, or the address of the device it runs on.
   - The left half of the LEDs shows the left eye and the right half the right eye. This follows the LED layout in Hyperion.
   - The colors have priority 60, so they replace the screen capture while the wallpaper runs. A color or effect that you
     start in a Hyperion app with a lower number stays on top.
   - A token is only needed if *Local API Authentication* is on in Hyperion: create one there, save it in a text file and
     add `--hyperion-token-file hyperion-token.txt`.
   - If Hyperion has several instances, the first one is used.
7. [Home Assistant](https://www.home-assistant.io/), for lamps such as Philips Hue, Nanoleaf, Govee, LIFX or Zigbee lamps that it controls:
   1. Create a *long-lived access token* on your profile page in Home Assistant and save it as `ha-token.txt` next to the
      bridge. The token allows everything your account may do, so create a separate user without administrator rights for it.
      On Linux run `chmod 600 ha-token.txt`.
   2. Start the bridge with the address, the token file and the names of the lamps (in one line):
      `Start-RGB-Bridge.bat --home-assistant http://192.168.1.60:8123 --ha-token-file ha-token.txt --ha-lights light.desk,light.shelf`

   The first half of the list shows the left eye and the second half the right eye; a single lamp shows the left eye. The
   lamps change at most once per second and don't show flashes. The bridge doesn't fight with other switches: a lamp you
   change yourself keeps that until the eye changes. When the colors end, every lamp gets back what it showed before,
   including off. Lamps that are out of reach when the colors start are left out.
8. No hardware: `Start-RGB-Bridge.bat --backend preview` shows the colors in the console.

By default the bridge uses OpenRGB if its SDK server is running. Otherwise it uses Razer Synapse, SteelSeries GG and
OpenRazer, all that are running, because they control different devices. WLED, Hyperion and Home Assistant are used in
addition. If OpenRGB and SteelSeries GG both run and you want GG to
set the SteelSeries colors, use `--backend steelseries`; `--backend razer` does the same for Synapse.

## Options

Add options after the name of the file, for example `Start-RGB-Bridge.bat --brightness 0.6` or
`Autostart-On.bat --wled http://192.168.1.50`. With your own Python, `py -3 dojutsu_rgb_bridge.py` takes the same ones.

| Option | Meaning |
|---|---|
| `--backend auto`, `openrgb`, `razer`, `steelseries`, `openrazer`, `preview` | Which program gets the colors |
| `--wled http://<address>` | Also send the colors to a WLED device |
| `--hyperion http://<address>:8090` | Also send the colors to Hyperion or HyperHDR |
| `--hyperion-token-file <file>` | Text file with a Hyperion token, if it needs one |
| `--home-assistant http://<address>:8123` | Also set lamps of Home Assistant; needs the next two options |
| `--ha-token-file <file>` | Text file with a long-lived access token |
| `--ha-lights light.desk,light.shelf` | The lamps, up to 32 |
| `--brightness 0.6` | Upper limit of the brightness, for every wallpaper |
| `--port 17420` | Another port, if a different program uses this one |
| `--stop` | Ends a bridge that runs without a window |
| `--quiet` | No color preview in the console |

If you change the port, also set `"rgbBridgeUrl": "http://127.0.0.1:<port>/rgb"` in the `config.json` of the wallpaper and
click *Reload config.json* in the Studio.

## JavaScript events (`DOJUTSU.on`)

Your own scripts can listen to the same events:

```js
DOJUTSU.on('eyeChange', ({ id, name, theme }) => console.log('Eye:', id));
DOJUTSU.on('jutsuCast', ({ eye, type, label }) => console.log('Jutsu:', label));
DOJUTSU.on('rgbFrame', (pkt) => console.log(pkt.main, pkt.rightMain));
DOJUTSU.on('sleepChange', ({ asleep }) => console.log('sleep mode:', asleep));
```

See "Scripting API" in the main README for the other methods.
