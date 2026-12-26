# Notice

## Fan project and trademarks

Dojutsu ASCII Wallpaper Studio is an unofficial, non-commercial, open-source fan project. All eyes are drawn by
WebGL2 shader code written for this project. It contains no anime footage, manga scans, sprites, audio or other
material from the original works.

Character names, eye designs and series names belong to their creators, publishers, studios and other rights
holders. They are used only to say which character or series an eye is inspired by. This project is not affiliated
with, endorsed by or sponsored by any of them.

## Privacy and permissions

- No analytics, tracking, web fonts, CDN scripts or requests to remote servers. A `Content-Security-Policy` blocks
  every external address; the only network target the page may use is the optional RGB bridge on `127.0.0.1` /
  `localhost`.
- `localStorage` on your PC keeps your playlist, favorites, scenes and Studio settings. *Reset Studio settings*
  deletes them.
- The microphone (`getUserMedia`) is only requested when you click *Enable Browser Mic Input*. Its levels are analysed
  in memory with the Web Audio API, never recorded or sent, and the microphone is released when you turn the option
  off.
- While the wallpaper runs, Lively sends it the playing track (title, artist and cover image) and, in the Reactive
  edition only, system audio levels and CPU / GPU load. Wallpaper Engine sends audio levels. This data stays in
  memory, is ignored unless the matching option is on, and never leaves your PC.
- The RGB bridge listens on `127.0.0.1` only, refuses requests from other websites and from non-loopback host names,
  and sends colors only to the devices you set up (OpenRGB, Razer Chroma, SteelSeries GG or OpenRazer on this PC, or a
  WLED, Hyperion or Home Assistant address you enter).

## Third-party software

`DOJUTSU-STUDIO-RGB-Bridge.zip` contains an unmodified copy of the
[Windows embeddable package](https://www.python.org/downloads/windows/) of Python in its `python` folder. Python is
copyright of the Python Software Foundation and has its own license, `python/LICENSE.txt`. No other package contains
third-party software.

## License

Copyright (C) 2026 myasincavdar and Dojutsu ASCII Wallpaper Studio contributors

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
The full text is in [LICENSE](./LICENSE).

## Third-party code

These parts of the code are taken from "Hash without Sine" (https://www.shadertoy.com/view/4djSRW) by David Hoskins
(https://www.shadertoy.com/user/Dave_Hoskins):

- `hash`, `h12`, `voiHash2`, `bykH4` and `kaiH4` in `dojutsu-studio/index.html`: short hash functions that the shaders
  use as a source of random numbers.

They are released under the MIT License:

> Copyright (c) 2014 David Hoskins
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
> documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
> rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
> permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
> Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
> WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
> COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
> OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
