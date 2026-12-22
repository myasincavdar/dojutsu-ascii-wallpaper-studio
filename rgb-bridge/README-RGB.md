# RGB keyboard and LED sync bridge

A small local program (`127.0.0.1:17420`) that sets the colors of your keyboard, mouse, RAM, fans and LED strips to
match Dojutsu ASCII Wallpaper Studio while it runs.

## Start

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
| connected | A program for your devices takes the colors. |
| bridge not running | Start `Start-RGB-Bridge.bat`. |
| no RGB program found | The bridge runs, but none of the programs above answers. |
| set by another wallpaper | Two wallpapers use the sync, for example one on each screen. The one you clicked last sets the colors. |
| console preview only | The bridge was started with `--backend preview`. |

To start the bridge with Windows, without a window, double-click `Autostart-On.bat`. `Autostart-Off.bat` ends it and turns
this off again; do that before you move or delete the folder. Both only change an entry of your own user account
(`HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`).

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
  had before, and WLED to its preset or colors.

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
SteelSeries GG and WLED without a proxy and doesn't follow redirects, limits the size and time of every reply, talks to
every program on its own thread so a slow device can't block the others, closes connections that stall, and prints only plain
text from requests to the console. It reads the SteelSeries GameSense address from GG's `coreProps.json` and only uses
it if the host is `127.0.0.1`, `localhost` or `::1`.

## Supported hardware

1. OpenRGB (recommended; Razer, Corsair, Logitech, ASUS Aura, MSI, SteelSeries, HyperX, Gigabyte and more)
   Open [OpenRGB](https://openrgb.org/), go to the *SDK Server* tab and click *Start Server* (`127.0.0.1:6742`).
2. Razer Chroma (Synapse): turn on Chroma Connect in Synapse.
   - Keyboards: the left half shows the left eye and the right half the right eye.
   - Mice: the left side strip and the wheel show the left eye, the right side strip and the logo the right eye.
   - Headsets, mousepads, keypads and Chroma Link devices show the main color (the left eye).
3. SteelSeries GG (GameSense): keep SteelSeries GG open. The bridge reads GG's address from
   `%PROGRAMDATA%\SteelSeries\SteelSeries Engine 3\coreProps.json` and registers in GG as
   "Dojutsu ASCII Wallpaper Studio".
   - Keyboards with per-key RGB (for example Apex Pro and Apex 7): the left half of the keys shows the left eye and
     the right half the right eye.
   - Mice, headsets, mousepads and keyboards with a few lighting zones instead of per-key RGB (for example Apex 3):
     every zone shows the main color (the left eye). There is no left / right split on these devices.
   - When the bridge ends (Ctrl+C or closing its window), it removes itself from GG.
4. WLED (ESP8266 / ESP32 LED strips): `Start-RGB-Bridge.bat --wled http://192.168.1.50`. The primary color is the left
   eye and the secondary color the right eye.
5. No hardware: `Start-RGB-Bridge.bat --backend preview` shows the colors in the console.

By default the bridge uses OpenRGB if its SDK server is running. Otherwise it uses Razer Synapse and SteelSeries GG, both
if both are running, because they control different devices. If OpenRGB and SteelSeries GG both run and you want GG to
set the SteelSeries colors, use `--backend steelseries`; `--backend razer` does the same for Synapse.

## Options

Add options after the name of the file, for example `Start-RGB-Bridge.bat --brightness 0.6` or
`Autostart-On.bat --wled http://192.168.1.50`. With your own Python, `py -3 dojutsu_rgb_bridge.py` takes the same ones.

| Option | Meaning |
|---|---|
| `--backend auto`, `openrgb`, `razer`, `steelseries`, `preview` | Which program gets the colors |
| `--wled http://<address>` | Also send the colors to a WLED device |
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
