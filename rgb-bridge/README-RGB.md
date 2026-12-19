# RGB keyboard and LED sync bridge

A small local program (`127.0.0.1:17420`) that sets the colors of your keyboard, mouse, RAM, fans and LED strips to
match Dojutsu ASCII Wallpaper Studio while it runs. It needs Python 3.8 or newer and no extra packages.

## What it does

- The LEDs take the colors of the current eye, including custom colors and album-art colors.
- In dual-eye mode the left half of the keyboard shows the left eye and the right half the right eye (for example
  Sasuke's Eternal Mangekyo in red and the Rinnegan in violet). With OpenRGB the split follows the keyboard's key
  matrix, and LED strips and fans are split along their LED order. With SteelSeries GG the split follows the 22 x 6
  key grid of GameSense on keyboards with per-key RGB.
- Jutsu, click flashes, audio bass and Amegakure lightning briefly switch the LEDs to the bright `hot` color, and sleep
  mode dims them.

## Security

The bridge only listens on `127.0.0.1` and only accepts colors from the wallpaper itself: `file://` pages (Wallpaper
Engine, standalone window), Lively's `https://<id>.localhost` pages, and `http://127.0.0.1` / `localhost` pages. It
refuses requests from other websites and requests whose `Host` header is not a loopback address (DNS rebinding). Web
pages can't read anything from the bridge; the status and the device names are only visible to local tools such as
`curl http://127.0.0.1:17420/health`.

Only `fetch()` requests are accepted, so form posts and page loads from other websites are refused even when the
browser sends them with the origin `null`. `file://` pages also use the origin `null`, and so can sandboxed iframes on
other websites; the most such a page could do is change your LED colors while the bridge runs. If you only use Lively
or a browser, turn this off with `--strict-origin`. To use RGB sync from a copy hosted on the web (for example your
GitHub Pages gallery), allow that site explicitly:

```bat
py -3 dojutsu_rgb_bridge.py --strict-origin --allow-origin https://<your-name>.github.io
```

The bridge also limits what devices and other local programs can do to it. It connects to OpenRGB, Razer Chroma,
SteelSeries GG and WLED without a proxy and doesn't follow redirects, limits the size and time of every reply, talks to
the devices on a separate thread so a slow device can't block it, closes connections that stall, and prints only plain
text from requests to the console. It reads the SteelSeries GameSense address from GG's `coreProps.json` and only uses
it if the host is `127.0.0.1`, `localhost` or `::1`.

## Supported hardware

1. OpenRGB (recommended; Razer, Corsair, Logitech, ASUS Aura, MSI, SteelSeries, HyperX, Gigabyte and more)
   - Open [OpenRGB](https://openrgb.org/), go to the *SDK Server* tab and click *Start Server* (`127.0.0.1:6742`).
   - Double-click `Start-RGB-Bridge.bat`.
   - Turn on *RGB keyboard / LED sync* in the Studio (*CONFIG* button, or C) or in Lively / Wallpaper Engine.
2. Razer Chroma (Synapse): with Chroma Connect enabled, run `py -3 dojutsu_rgb_bridge.py --backend razer` (or
   `--backend auto`). Chroma's REST API sets one color per device, so there is no left / right split.
3. SteelSeries GG (GameSense): keep SteelSeries GG open and double-click `Start-RGB-Bridge.bat`, or run
   `py -3 dojutsu_rgb_bridge.py --backend steelseries`. The bridge reads GG's address from
   `%PROGRAMDATA%\SteelSeries\SteelSeries Engine 3\coreProps.json` and registers in GG as
   "Dojutsu ASCII Wallpaper Studio".
   - Keyboards with per-key RGB (for example Apex Pro and Apex 7): the left half of the keys shows the left eye and
     the right half the right eye.
   - Mice, headsets, mousepads and keyboards with a few lighting zones instead of per-key RGB (for example Apex 3):
     every zone shows the main color (the left eye). There is no left / right split on these devices.
   - When the wallpaper stops sending colors (paused or closed), GG goes back to its own lighting after about 15
     seconds. When the bridge stops (Ctrl+C or closing its window), it removes itself from GG and GG's lighting comes
     back at once.
4. WLED (ESP8266 / ESP32 LED strips): `py -3 dojutsu_rgb_bridge.py --wled http://192.168.1.50`. The primary color is
   the left eye and the secondary color the right eye.
5. No hardware: `py -3 dojutsu_rgb_bridge.py --backend preview` shows the colors in the console.

`--backend auto` (the default, also used by `Start-RGB-Bridge.bat`) uses OpenRGB if its SDK server is running.
Otherwise it uses Razer Synapse and SteelSeries GG, both if both are running, because they control different devices.
If OpenRGB and SteelSeries GG both run and you want GG to set the SteelSeries colors, use `--backend steelseries`.

Other options: `--port 17420`, `--brightness 0.6`, `--quiet`. If you change the port, set
`"rgbBridgeUrl": "http://127.0.0.1:<port>/rgb"` in `config.json`.

## JavaScript events (`DOJUTSU.on`)

Your own scripts can listen to the same events:

```js
DOJUTSU.on('eyeChange', ({ id, name, theme }) => console.log('Eye:', id));
DOJUTSU.on('jutsuCast', ({ eye, type, label }) => console.log('Jutsu:', label));
DOJUTSU.on('rgbFrame', (pkt) => console.log(pkt.main, pkt.rightMain));
DOJUTSU.on('sleepChange', ({ asleep }) => console.log('sleep mode:', asleep));
```

See "Scripting API" in the main README for the other methods.
