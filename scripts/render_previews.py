#!/usr/bin/env python3
"""
Dojutsu ASCII Wallpaper Studio: Wallpaper Engine Workshop preview

Records the square animated Workshop preview (wallpaper-engine/preview.gif) from the studio page in headless Chrome,
so the preview shows the real shader output.

Workshop rules (docs.wallpaperengine.io): GIF previews must be square, at most 256 x 256 px,
hard limit 1 MB (500 KB recommended). Wallpaper Engine itself shows previews at 128 x 128.
Smooth motion (25 fps) needs about 850 KB, so the size target is just under the hard limit.

The loop turns the pattern by a third and looks around once. The last half second is blended into the first frames,
so the GIF starts over without a visible jump (the ASCII grid and the time-based effects never repeat exactly).

Usage (needs: pip install playwright pillow, then python -m playwright install chromium):
    python scripts/render_previews.py
    python scripts/render_previews.py --eye itachi-ms --fps 25 --seconds 2.8
"""
from __future__ import annotations

import argparse
import functools
import http.server
import io
import math
import socketserver
import sys
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "wallpaper-engine" / "preview.gif"
SIZE = 256
TARGET_BYTES = 950_000
HARD_LIMIT = 1_000_000
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def handle_error(self, *args) -> None:  # browser aborting a request is not an error here
        pass


def render_frames(eye: str, n: int, extra: int, fps: float) -> list[Image.Image]:
    """n frames of one loop plus `extra` frames past its end (blended into the start by `crossfade`)."""
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    frames: list[Image.Image] = []
    try:
        with sync_playwright() as p:
            kw = {"headless": True, "args": ["--use-gl=angle", "--use-angle=d3d11", "--ignore-gpu-blocklist"]}
            if CHROME.exists():
                kw["executable_path"] = str(CHROME)
            browser = p.chromium.launch(**kw)
            page = browser.new_page(viewport={"width": SIZE * 2, "height": SIZE * 2}, device_scale_factor=1)
            page.goto(f"http://127.0.0.1:{port}/dojutsu-studio/index.html?freeze=0&eye={eye}&hud=0&bg=0&density=9",
                      wait_until="domcontentloaded")
            page.wait_for_function("() => window.__ready === true")
            for i in range(n + extra):
                u = i / n
                yaw = 0.18 * math.sin(u * math.tau)  # one look-around per loop
                page.evaluate(f"() => window.DOJUTSU.freezeAt({i / fps}, {yaw}, 0.0, {u * math.tau / 3})")
                shot = Image.open(io.BytesIO(page.screenshot(type="png"))).convert("RGB")
                frames.append(shot.resize((SIZE, SIZE), Image.LANCZOS))
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    return frames


def crossfade(frames: list[Image.Image], n: int) -> list[Image.Image]:
    """Blend the frames rendered past the loop end into the first ones: the last frame then leads into the first one
    like any two neighbouring frames."""
    m = len(frames) - n
    return [Image.blend(frames[n + k], frames[k], k / m) if k < m else frames[k] for k in range(n)]


def encode(frames: list[Image.Image], colors: int, step: int, frame_ms: int) -> bytes:
    sel = frames[::step]
    # One palette for every frame (taken from frames across the loop), so unchanged pixels stay identical between
    # frames and the GIF only stores what changed
    mosaic = Image.new("RGB", (SIZE * 4, SIZE * 2))
    for k in range(8):
        mosaic.paste(sel[k * len(sel) // 8], ((k % 4) * SIZE, (k // 4) * SIZE))
    palette = mosaic.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in sel]
    buf = io.BytesIO()
    q[0].save(buf, format="GIF", save_all=True, append_images=q[1:], duration=frame_ms * step, loop=0, optimize=True, disposal=1)
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eye", default="itachi-ms", help="eye ID to feature (default: itachi-ms)")
    ap.add_argument("--fps", type=float, default=25, help="frames per second (default: 25)")
    ap.add_argument("--seconds", type=float, default=2.8, help="loop length (default: 2.8)")
    args = ap.parse_args()

    n = max(8, round(args.fps * args.seconds))
    extra = max(2, round(args.fps * 0.5))  # half a second blended into the start
    frames = crossfade(render_frames(args.eye, n, extra, args.fps), n)
    frame_ms = round(1000 / args.fps)
    data = b""
    for colors, step in ((32, 1), (28, 1), (24, 1), (32, 2), (24, 2)):
        data = encode(frames, colors, step, frame_ms)
        if len(data) <= TARGET_BYTES:
            break
    if len(data) > HARD_LIMIT:
        print(f"[PREVIEW FAILED] {len(data):,} bytes exceeds the 1 MB Workshop limit", file=sys.stderr)
        return 1
    OUT.write_bytes(data)
    print(f"[PREVIEW OK] {OUT.relative_to(ROOT)} {SIZE}x{SIZE} ({len(data):,} bytes, eye={args.eye})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
