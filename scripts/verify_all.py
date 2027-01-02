#!/usr/bin/env python3
"""
Dojutsu ASCII Wallpaper Studio: test suite

  1. Static checks: required files, images, the generated files and the three ZIPs are in sync with the source.
  2. Schema checks: every eye in every manifest and in gallery.html, the bonus preset last, a handler for every
     Lively / Wallpaper Engine property, optional features off by default, no missing DOM IDs, CSP, no innerHTML.
  3. Security checks without a browser: RGB bridge guards, screen saver input shield, prototype-free lookup tables,
     pinned GitHub Actions and hash-checked pip installs.
  4. Tests in real Chrome on Windows (ANGLE / D3D11): load time and click latency, every eye compiles and renders,
     corrupt configs, the glyph atlas cache, Izanagi, all host properties and hooks, 4K and ASCII text export, resource cleanup,
     host hydration order, keyboard layouts, the screen saver page mode and the gallery.

Usage:
    python scripts/verify_all.py
    python scripts/verify_all.py --static-only
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import contextlib
import functools
import hashlib
import http.server
import importlib.util
import io
import json
import math
import os
import re
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parent.parent
STUDIO_DIR = ROOT / "dojutsu-studio"
WE_DIR = ROOT / "wallpaper-engine"
WIN_DIR = ROOT / "windows-standalone"
RGB_DIR = ROOT / "rgb-bridge"
FIX_DIR = ROOT / "lively-rename-fix"
# Constants shared with the build script (version, package names and contents)
_build_spec = importlib.util.spec_from_file_location("dojutsu_build", ROOT / "scripts" / "build.py")
BUILD = importlib.util.module_from_spec(_build_spec)
_build_spec.loader.exec_module(BUILD)
# Number of eyes in the EYES table of dojutsu-studio/index.html; every generated file must list all of them
EXPECTED_EYES = len(BUILD.parse_index_html()["eyes"])
# Browser backend and timing for the runtime tests. Defaults suit a PC with a GPU; CI without a GPU can use
# DOJUTSU_ANGLE=d3d11-warp (Windows software rendering) or swiftshader, and DOJUTSU_TEST_SLOWDOWN=2 for longer waits.
ANGLE = os.environ.get("DOJUTSU_ANGLE", "d3d11")
SLOW = max(1.0, float(os.environ.get("DOJUTSU_TEST_SLOWDOWN", "1")))
# DOJUTSU_TEST_SCALE=0.5 renders at half the device pixel ratio (a quarter of the pixels). CI runners have no GPU, and
# software WebGL in the shared GPU process otherwise holds up page loads and CSS transitions for tens of seconds.
TEST_SCALE = min(1.0, max(0.25, float(os.environ.get("DOJUTSU_TEST_SCALE", "1"))))
PAGES_URL = "https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/"   # GitHub Pages

# Timers and animation frames on a virtual clock while window.__fake is true
FAKE_CLOCK = """
window.__fake = false; window.__q = []; window.__timers = []; window.__now = 0;
const rRaf = window.requestAnimationFrame.bind(window), rCaf = window.cancelAnimationFrame.bind(window);
const rST = window.setTimeout.bind(window), rCT = window.clearTimeout.bind(window); let nid = 1e6;
window.requestAnimationFrame = (cb) => { if(!window.__fake) return rRaf(cb); const id = ++nid; window.__q.push([id, cb]); return id; };
window.cancelAnimationFrame = (id) => { if(!window.__fake) return rCaf(id); window.__q = window.__q.filter(x => x[0] !== id); };
window.setTimeout = (cb, ms, ...a) => { if(!window.__fake || typeof cb !== 'function') return rST(cb, ms, ...a); const id = ++nid; window.__timers.push([id, window.__now + Math.max(0, +ms || 0), () => cb(...a)]); return id; };
window.clearTimeout = (id) => { window.__timers = window.__timers.filter(x => x[0] !== id); rCT(id); };
"""

OPTIONAL_BOOLS = [
    "customColorEnabled",
    "autoEvolve",
    "dualEye",
    "dualClickSplit",
    "dualClickPairs",
    "jutsuEnabled",
    "oledCare",
    "audioReactive",
    "mangaFilter",
    "showClock",
    "showMedia",
    "mediaTheme",
    "dayNightMode",
    "sleepMode",
    "systemStress",
    "soundFx",
    "rgbSync",
    "autoScale",
    "batterySaver",
]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


class SilentHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass


class QuietTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    request_queue_size = 128   # with the usual 5, a busy computer refuses connections when a page asks for many files

    def handle_error(self, request, client_address) -> None:
        # Chrome aborting a request it no longer needs (navigation, cancelled fetch) is not a test failure
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def start_http_server(root: Path):
    handler = functools.partial(SilentHandler, directory=str(root))
    httpd = QuietTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def builtin_combos() -> list[str]:
    """The built-in dual-eye combos in index.html, each as 'left,right'."""
    html = (ROOT / "dojutsu-studio" / "index.html").read_text(encoding="utf-8")
    src = re.search(r"const LIVELY_DUAL_PRESETS\s*=\s*\[(.*?)\];", html, re.S)
    assert src, "LIVELY_DUAL_PRESETS not found"
    return [f"{a},{b}" for a, b in re.findall(r"\['([\w-]+)',\s*'([\w-]+)'\]", src.group(1))]


def run_static_checks() -> list[str]:
    notes: list[str] = []

    # 1. Required files exist & non-empty
    required = [
        STUDIO_DIR / "index.html",
        STUDIO_DIR / "config.json",
        STUDIO_DIR / "LivelyInfo.json",
        STUDIO_DIR / "LivelyProperties.json",
        STUDIO_DIR / "thumbnail.jpg",
        STUDIO_DIR / "preview.gif",
        WE_DIR / "project.json",
        WE_DIR / "index.html",
        WE_DIR / "config.json",
        WE_DIR / "preview.gif",
        WE_DIR / "LICENSE",
        WE_DIR / "NOTICE.md",
        WIN_DIR / "DojutsuStudio.cs",
        WIN_DIR / "build-scr.bat",
        WIN_DIR / "Launch-Dojutsu-Studio.bat",
        WIN_DIR / "Install-ScreenSaver.bat",
        FIX_DIR / "LivelyRenameFix.cs",
        FIX_DIR / "LivelyRenameFix.manifest",
        FIX_DIR / "build.bat",
        FIX_DIR / "README.txt",
        RGB_DIR / "dojutsu_rgb_bridge.py",
        RGB_DIR / "Start-RGB-Bridge.bat",
        RGB_DIR / "start-rgb-bridge.sh",
        RGB_DIR / "Autostart-On.bat",
        RGB_DIR / "Autostart-Off.bat",
        RGB_DIR / "README-RGB.md",
        ROOT / "gallery.html",
        ROOT / "index.html",
        ROOT / "sitemap.xml",
        ROOT / "google372968af96d618a9.html",   # Search Console checks again and again that this file is on the web page
        ROOT / ".nojekyll",
        ROOT / "README.md",
        ROOT / "LICENSE",
        ROOT / "NOTICE.md",
        ROOT / "CHANGELOG.md",
        ROOT / ".gitignore",
        ROOT / ".gitattributes",
        ROOT / "CONTRIBUTING.md",
        ROOT / "CODE_OF_CONDUCT.md",
        ROOT / "SECURITY.md",
        ROOT / ".github" / "workflows" / "ci.yml",
        ROOT / ".github" / "workflows" / "release.yml",
        ROOT / ".github" / "ISSUE_TEMPLATE" / "bug_report.yml",
        ROOT / ".github" / "ISSUE_TEMPLATE" / "feature_request.yml",
        ROOT / ".github" / "pull_request_template.md",
        ROOT / ".github" / "dependabot.yml",
        ROOT / ".github" / "readme-preview.webp",
        ROOT / "requirements-ci.txt",
        ROOT / "requirements-test.txt",
        ROOT / "DOJUTSU-STUDIO-Lively.zip",
        ROOT / "DOJUTSU-STUDIO-Lively-Reactive.zip",
        ROOT / "DOJUTSU-STUDIO-WallpaperEngine.zip",
        ROOT / "scripts" / "build.py",
        ROOT / "scripts" / "verify_all.py",
        ROOT / "scripts" / "render_previews.py",
    ]
    for p in required:
        assert p.exists() and (p.stat().st_size > 0 or p.name == ".nojekyll"), f"Missing or empty required file: {p}"
    # Batch files keep CRLF line endings (cmd.exe mis-parses labels and blocks in LF-only files)
    for bat in sorted(WIN_DIR.glob("*.bat")) + sorted(RGB_DIR.glob("*.bat")) + sorted(FIX_DIR.glob("*.bat")):
        raw = bat.read_bytes()
        assert raw.count(b"\n") == raw.count(b"\r\n"), f"{bat.name} must use CRLF line endings"
    # The .scr finds Chrome / Edge after they restart themselves without elevation through WMI (System.Management)
    assert "/r:System.Management.dll" in (WIN_DIR / "build-scr.bat").read_text(encoding="utf-8"), "build-scr.bat must reference System.Management"
    # GitHub rejects files > 100 MB: large media must be git-ignored and published as GitHub Release assets
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for p in ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.stat().st_size >= 100 * 1024 * 1024:
            assert p.parent == ROOT and p.name in ignored, f"{p.name} is > 100 MB: add it to .gitignore and attach it to a GitHub Release"

    # 3. Validate images
    readme_preview = ROOT / ".github" / "readme-preview.webp"
    for img_path in [STUDIO_DIR / "thumbnail.jpg", STUDIO_DIR / "preview.gif", WE_DIR / "preview.gif", readme_preview]:
        with Image.open(img_path) as im:
            im.verify()
    # README preview (shown on the repository page, not packaged): animated WebP, under 10 MB so the page loads quickly
    with Image.open(readme_preview) as im:
        assert im.format == "WEBP" and getattr(im, "n_frames", 1) > 1, f"README preview must be an animated WebP, got {im.format}"
    assert readme_preview.stat().st_size <= 10_000_000, "README preview exceeds 10 MB"
    # Wallpaper Engine Workshop: GIF previews must be square, <= 256x256, <= 1 MB
    with Image.open(WE_DIR / "preview.gif") as im:
        assert im.format == "GIF" and im.size[0] == im.size[1] <= 256, f"WE preview must be a square GIF <= 256px, got {im.format} {im.size}"
    assert (WE_DIR / "preview.gif").stat().st_size <= 1_000_000, "WE preview.gif exceeds the 1 MB Workshop limit"
    assert not (WE_DIR / "preview.jpg").exists(), "Stale wallpaper-engine/preview.jpg left behind"

    # 4. SHA-256 sync checks across studio, WE, and both ZIPs
    lively_zip = ROOT / "DOJUTSU-STUDIO-Lively.zip"
    we_zip = ROOT / "DOJUTSU-STUDIO-WallpaperEngine.zip"

    expected_lively = {"index.html", "config.json", "LivelyInfo.json", "LivelyProperties.json", "thumbnail.jpg", "preview.gif", "LICENSE", "NOTICE.md"}
    with zipfile.ZipFile(lively_zip) as zf:
        names = set(zf.namelist())
        assert names == expected_lively, f"Lively ZIP mismatch: {names} != {expected_lively}"
        for n in expected_lively:
            assert "/" not in n and "\\" not in n, f"Non-flat ZIP entry: {n}"
            src = (ROOT / n) if n in ("LICENSE", "NOTICE.md") else (STUDIO_DIR / n)
            assert sha256_bytes(zf.read(n)) == sha256_file(src), f"Lively ZIP out of sync for {n}"
    # Reactive edition: same page & assets, its own manifests (system audio + CPU/GPU feeds and their two controls)
    with zipfile.ZipFile(ROOT / "DOJUTSU-STUDIO-Lively-Reactive.zip") as zf:
        names = set(zf.namelist())
        assert names == expected_lively, f"Lively Reactive ZIP mismatch: {names} != {expected_lively}"
        for n in expected_lively - {"LivelyInfo.json", "LivelyProperties.json"}:
            src = (ROOT / n) if n in ("LICENSE", "NOTICE.md") else (STUDIO_DIR / n)
            assert sha256_bytes(zf.read(n)) == sha256_file(src), f"Lively Reactive ZIP out of sync for {n}"
        r_info = json.loads(zf.read("LivelyInfo.json"))
        r_props = json.loads(zf.read("LivelyProperties.json"))

    with zipfile.ZipFile(we_zip) as zf:
        names = set(zf.namelist())
        expected_we = {"project.json", "index.html", "config.json", "preview.gif", "LICENSE", "NOTICE.md"}
        assert names == expected_we, f"WE ZIP mismatch: {names} != {expected_we}"
        for n in expected_we:
            assert "/" not in n and "\\" not in n, f"Non-flat ZIP entry: {n}"
            assert sha256_bytes(zf.read(n)) == sha256_file(WE_DIR / n), f"WE ZIP out of sync for {n}"

    assert sha256_file(STUDIO_DIR / "index.html") == sha256_file(WE_DIR / "index.html"), "WE index.html out of sync"
    assert sha256_file(STUDIO_DIR / "config.json") == sha256_file(WE_DIR / "config.json"), "WE config.json out of sync"
    assert sha256_file(ROOT / "LICENSE") == sha256_file(WE_DIR / "LICENSE"), "WE LICENSE out of sync"
    assert sha256_file(ROOT / "NOTICE.md") == sha256_file(WE_DIR / "NOTICE.md"), "WE NOTICE.md out of sync"

    # 5. Parse JSON manifests & HTML canonical consistency
    html = (STUDIO_DIR / "index.html").read_text(encoding="utf-8")
    gallery_html = (ROOT / "gallery.html").read_text(encoding="utf-8")
    cfg = json.loads((STUDIO_DIR / "config.json").read_text(encoding="utf-8"))
    info = json.loads((STUDIO_DIR / "LivelyInfo.json").read_text(encoding="utf-8"))
    lprops = json.loads((STUDIO_DIR / "LivelyProperties.json").read_text(encoding="utf-8"))
    we_proj = json.loads((WE_DIR / "project.json").read_text(encoding="utf-8"))
    we_props = we_proj["general"]["properties"]

    assert info["Version"] == BUILD.VERSION and we_proj["version"] == BUILD.VERSION, f"Version mismatch: Lively={info['Version']} WE={we_proj['version']}"
    cs_src = (WIN_DIR / "DojutsuStudio.cs").read_text(encoding="utf-8")
    assert f'AssemblyVersion("{BUILD.VERSION}.0.0.0")' in cs_src and f'AssemblyFileVersion("{BUILD.VERSION}.0.0.0")' in cs_src, (
        "DojutsuStudio.cs AssemblyVersion must match VERSION in scripts/build.py")
    fix_src = (FIX_DIR / "LivelyRenameFix.cs").read_text(encoding="utf-8")
    assert f'AssemblyVersion("{BUILD.VERSION}.0.0.0")' in fix_src and f'AssemblyFileVersion("{BUILD.VERSION}.0.0.0")' in fix_src, (
        "LivelyRenameFix.cs AssemblyVersion must match VERSION in scripts/build.py")
    hold_ms = [re.search(r"LONG_PRESS_MS = (\d+);", text)[1] for text in (
        (STUDIO_DIR / "index.html").read_text(encoding="utf-8"),
        (ROOT / "android" / "src" / "io" / "github" / "myasincavdar" / "dojutsu" / "EyeWallpaper.java").read_text(encoding="utf-8"))]
    assert hold_ms[0] == hold_ms[1], f"LONG_PRESS_MS of the page and of the Android app differ: {hold_ms}"
    assert f"placeholder: v{BUILD.VERSION}" in (ROOT / ".github" / "ISSUE_TEMPLATE" / "bug_report.yml").read_text(encoding="utf-8")
    assert info.get("License") == "GPL-3.0-or-later", f"LivelyInfo.json License must be 'GPL-3.0-or-later', got {info.get('License')}"
    # Lively only streams audio / CPU-GPU / Now-Playing / pause events when LivelyInfo asks for them, and it keeps the
    # audio & hardware monitors running for as long as such a wallpaper is shown (~1 CPU core on Lively 2.2.1):
    # the standard edition asks for Now-Playing + pause only, the Reactive edition for everything.
    assert info.get("Type") == 1, "Standard LivelyInfo.json must be Type 1 (web): no always-on system audio capture"
    assert "--system-information" not in (info.get("Arguments") or ""), "Standard Lively edition must not start Lively's hardware monitor"
    assert r_info.get("Type") == 2, "Reactive LivelyInfo.json must be Type 2 (webaudio) so livelyAudioListener receives system audio"
    assert "Reactive" in r_info["Title"] and r_info["Version"] == info["Version"] and r_info["License"] == "GPL-3.0-or-later"
    for flag in ("--system-nowplaying", "--pause-event true"):
        assert flag in (info.get("Arguments") or ""), f"LivelyInfo.json Arguments missing {flag}"
    for flag in ("--system-information", "--system-nowplaying", "--pause-event true"):
        assert flag in (r_info.get("Arguments") or ""), f"Reactive LivelyInfo.json Arguments missing {flag}"
    # The "Right eye" list offers the mirror and every eye
    second_eyes = BUILD.parse_index_html()["lively_second_eyes"]
    assert second_eyes[0] == "mirror" and len(second_eyes) == len(set(second_eyes)) == EXPECTED_EYES + 1, \
        "LIVELY_SECOND_EYES must list 'mirror' and every eye once"
    assert set(r_props) - set(lprops) == {"audioReactive", "audioSens", "systemStress"} and set(lprops) <= set(r_props), \
        "Reactive edition must offer exactly the standard controls + audioReactive + audioSens + systemStress"
    assert list(r_props)[-1] == list(lprops)[-1] == "resetDefaults", "Lively Reset button must stay last"
    assert we_proj["preview"] == "preview.gif" and we_proj["general"].get("supportsaudioprocessing") is True
    for k, spec in we_props.items():
        cond = spec.get("condition")
        if cond:
            master = cond.split(".", 1)[0]
            kind = "combo" if re.search(r"[!=]= \d+$", cond) else "bool"
            assert master in we_props and we_props[master]["type"] == kind, f"WE condition on '{k}': '{master}' is unknown or not a {kind}"
        if spec["type"] == "slider":
            assert spec.get("fraction") is False, f"WE slider '{k}' must declare fraction:false (integer values)"
    assert 'http-equiv="Content-Security-Policy"' in html, "Missing CSP meta tag in dojutsu-studio/index.html"
    assert 'http-equiv="Content-Security-Policy"' in gallery_html, "Missing CSP meta tag in gallery.html"
    assert "innerHTML" not in html, "Unexpected innerHTML usage in dojutsu-studio/index.html"
    # Home-screen app: manifest, icons (with the sizes they state) and the files of the offline copy exist
    app = json.loads((STUDIO_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
    for icon in app["icons"]:
        with Image.open(STUDIO_DIR / icon["src"]) as im:
            assert f"{im.width}x{im.height}" == icon["sizes"] and im.format == "PNG", f"Icon {icon['src']}: {im.size}"
    kept = json.loads(re.search(r"const FILES = (\[.*?\]);", (STUDIO_DIR / "sw.js").read_text(encoding="utf-8")).group(1).replace("'", '"'))
    assert all((STUDIO_DIR / name).is_file() for name in kept) and {i["src"] for i in app["icons"]} <= set(kept), f"Offline copy: {kept}"
    assert (STUDIO_DIR / app["start_url"]).is_file() and '<link rel="apple-touch-icon" href="icon-180.png">' in html
    assert "innerHTML" not in gallery_html, "Unexpected innerHTML usage in gallery.html"
    assert len(cfg["playlist"]) == EXPECTED_EYES, f"Expected {EXPECTED_EYES} eyes in config.json playlist, got {len(cfg['playlist'])}"
    assert len(cfg["_help"]["availableEyes"]) == EXPECTED_EYES
    assert len(lprops) == 69 and len(r_props) == 72, f"Expected 69 (+3 Reactive) Lively props, got {len(lprops)} / {len(r_props)}"
    assert len(we_props) == 69, f"Expected 69 WE props, got {len(we_props)}"
    assert len(lprops["singleEye"]["items"]) == EXPECTED_EYES + 1, "singleEye must have Auto + every eye"
    assert len(we_props["singleEye"]["options"]) == EXPECTED_EYES + 1

    # The bonus preset must be last everywhere
    assert list(cfg["presets"].keys())[-1] == "bonus", "config.json presets: bonus not last"
    assert "Bonus Anime" in lprops["preset"]["items"][-1], "LivelyProperties preset: bonus not last"
    assert "Bonus Anime" in we_props["preset"]["options"][-1]["label"], "WE preset: bonus not last"

    assert cfg["clickOn"] is True and r_props["clickOn"]["value"] is True and we_props["clickOn"]["value"] is True, "clickOn must default to on"
    assert cfg["glitchOn"] is True and r_props["glitchOn"]["value"] is True and we_props["glitchOn"]["value"] is True, "glitchOn must default to on"
    assert cfg["titleKanji"] == "off" and r_props["titleKanji"]["value"] == 0 and str(we_props["titleKanji"]["value"]) == "0", "titleKanji must default to off"
    kanji = dict(re.findall(r"'([^']+)': '([^']+)'", html[html.index("const KANJI = dict({"):html.index("const hk = ")]))
    titles = set(re.findall(r"\{id:'[^']+',\s*shader:\d+,\s*cat:'[^']+',\s*title:'([^']+)'", html))
    assert titles - set(kanji) == {"KOGAN"} and not set(kanji) - titles, f"Japanese names: missing {titles - set(kanji)}, unused {set(kanji) - titles}"
    # Long-press jutsu is the one mouse feature that is on by default
    assert cfg["jutsuHold"] is True and r_props["jutsuHold"]["value"] is True and we_props["jutsuHold"]["value"] is True, "jutsuHold must default to on"
    assert cfg["jutsuOn"] is True and r_props["jutsuOn"]["value"] is True and we_props["jutsuOn"]["value"] is True, "jutsuOn must default to on"
    assert cfg["jutsuAutoSeconds"] == 0 and r_props["jutsuAuto"]["value"] == 0 and str(we_props["jutsuAuto"]["value"]) == "0", "Automatic jutsu must default to off"
    # Optional features are off by default
    buttons = [p for p in re.findall(r'data-pair="([^"]+)"', html) if p != "mirror"]
    assert buttons == builtin_combos(), "The combo buttons in the Studio differ from LIVELY_DUAL_PRESETS"
    for k in OPTIONAL_BOOLS:
        assert cfg[k] is False, f"config.json optional '{k}' must be False"
        if k in r_props:
            assert r_props[k]["value"] is False, f"LivelyProperties optional '{k}' must be False"
        if k in we_props:
            assert we_props[k]["value"] is False, f"WE project.json optional '{k}' must be False"

    # Jutsu: every catalog entry except Izanagi (6, an eye state) has shader code, every eye's list names known jutsu,
    # and the host dropdown offers each jutsu once, with the old entries (ids 0-11) kept at their stored positions
    catalog_src = re.search(r"const JUTSU = dict\(\{(.*?)\n\}\);", html, re.S)
    assert catalog_src, "JUTSU catalog not found"
    catalog = {int(k) for k in re.findall(r"^\s*(\d+):\s*\{label:", catalog_src.group(1), re.M)}
    glsl_ids = set()
    for ids in re.findall(r'<script id="fsj-[a-z0-9_-]+" type="x-shader/x-jutsu"(?: data-noise-table)?(?: data-sprite="[a-z-]+")? data-jutsu="([0-9,]+)">', html):
        for j in ids.split(","):
            assert int(j) not in glsl_ids, f"Jutsu {j} has more than one shader block"
            glsl_ids.add(int(j))
    assert glsl_ids == catalog - {6}, f"Jutsu shader blocks {sorted(glsl_ids)} do not match the catalog {sorted(catalog - {6})}"
    # A jutsu that reads a picture: the picture is in the page and the shader uses it
    for sprite, code in re.findall(r'data-sprite="([a-z-]+)" data-jutsu="[0-9,]+">(.*?)</script>', html, re.S):
        data = re.search(rf'<script id="{sprite}" type="text/plain">([A-Za-z0-9+/=]+)</script>', html)
        assert data and base64.b64decode(data.group(1))[8:12] == b"WEBP" and "uniform sampler2D uSprite;" in code, f"Picture {sprite} of a jutsu"
    # The two options that make a jutsu faster (see CONTRIBUTING.md) are complete where they are used
    for name, mark, code in re.findall(r'<script id="fsj-([a-z0-9_-]+)" type="x-shader/x-jutsu"( data-noise-table)?(?: data-sprite="[a-z-]+")? data-jutsu="[0-9,]+">(.*?)</script>', html, re.S):
        assert not mark or re.search(r"\bn2\(", code), f"{name}: data-noise-table without a call of n2()"
        assert "gl_FragCoord" not in code, f"{name}: use px (screen pixels at every resolution) instead of gl_FragCoord"
        cells = ["#define JUTSU_CELLS" in code, "void jutsuCells(" in code, " jCells(" in code]
        assert all(cells) or not any(cells), f"{name}: JUTSU_CELLS, jutsuCells() and jCells() belong together: {cells}"
    eye_lists = re.search(r"const EYE_JUTSUS = dict\(\{(.*?)\}\);", html, re.S).group(1)
    eye_ids_html = set(re.findall(r"\bid:\s*'([^']+)'", re.search(r"const EYES\s*=\s*\[(.*?)\];", html, re.S).group(1)))
    for eid, lst in re.findall(r"'([a-z0-9-]+)':\s*\[([0-9, ]+)\]", eye_lists):
        assert eid in eye_ids_html, f"EYE_JUTSUS names an unknown eye: {eid}"
        assert all(int(j) in catalog for j in lst.split(",")), f"EYE_JUTSUS[{eid}] names an unknown jutsu: {lst}"
    overrides = BUILD.parse_js_array(html, "LIVELY_JUTSU_OVERRIDES", numeric=True)
    assert overrides[:11] == [0, 3, 2, 1, 4, 5, 7, 8, 9, 10, 11], "Stored host jutsu positions 0-10 must not move"
    assert sorted(overrides) == sorted(catalog - {6} | {0}), f"Host jutsu dropdown must list every jutsu once: {overrides}"

    # The Studio panel's dropdowns offer the same options, in the same order and with the same names, as the hosts
    import html as html_mod
    for sel_id, prop, table, numeric in (("sel-mode", "clickMode", "LIVELY_CLICK_MODES", False),
                                         ("sel-behavior", "behavior", "LIVELY_BEHAVIORS", False),
                                         ("sel-atmo", "atmosphere", "LIVELY_ATMOS", False),
                                         ("sel-hudpos", "hudPos", "LIVELY_POSITIONS", False),
                                         ("sel-kanji", "titleKanji", "KANJI_MODES", False),
                                         ("sel-perf", "perfProfile", "LIVELY_PERF_PROFILES", False),
                                         ("sel-clockpos", "clockPos", "LIVELY_POSITIONS", False),
                                         ("sel-charset", "charset", "LIVELY_CHARSETS", False),
                                         ("sel-jutsu-type", "jutsuOverride", "LIVELY_JUTSU_OVERRIDES", True)):
        block = re.search(rf'<select id="{sel_id}">(.*?)</select>', html, re.S)
        assert block, f"Panel select #{sel_id} not found"
        opts = [(v, html_mod.unescape(lbl).strip()) for v, lbl in re.findall(r'<option value="([^"]*)">(.*?)</option>', block.group(1))]
        assert [lbl for _, lbl in opts] == r_props[prop]["items"], f"Panel #{sel_id} labels differ from the host dropdown: {opts}"
        assert [v for v, _ in opts] == [str(x) for x in BUILD.parse_js_array(html, table, numeric=numeric)], f"Panel #{sel_id} values differ from {table}"

    # Every Lively & WE prop key must have a `case '<key>':` handler in index.html
    for k in (set(r_props.keys()) | set(we_props.keys())) - {"schemecolor"}:   # schemecolor is for Wallpaper Engine itself
        assert re.search(rf"case\s*'{re.escape(k)}'\s*:", html), f"Property '{k}' missing handler in index.html"

    # gallery.html lists every eye
    gal_block = re.search(r"/\*\s*EYES_DATA_START\s*\*/(.*?)/\*\s*EYES_DATA_END\s*\*/", gallery_html, re.S)
    assert gal_block, "Missing EYES_DATA markers in gallery.html"
    gal_ids = re.findall(r'\[\s*["\']([a-z0-9-]+)["\']\s*,', gal_block.group(1))
    assert len(gal_ids) == EXPECTED_EYES and set(gal_ids) == set(cfg["_help"]["availableEyes"]), (
        f"gallery.html eye mismatch: {len(gal_ids)}"
    )

    # One picture per eye in the gallery, and nothing else but the link preview image
    pics = {p.name for p in (ROOT / "gallery").iterdir()}
    assert pics == {f"{e}.webp" for e in gal_ids} | {"social-preview.jpg"}, (
        f"gallery/ pictures (python scripts/render_previews.py --gallery): {sorted(pics ^ ({f'{e}.webp' for e in gal_ids} | {'social-preview.jpg'}))}")
    for e in gal_ids:
        raw = (ROOT / "gallery" / f"{e}.webp").read_bytes()
        assert raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" and 1500 < len(raw) < 40_000, f"gallery/{e}.webp: {len(raw):,} bytes"
    # Link previews: each page names itself and a picture that is in the repository (link previews need full addresses)
    for page_path, page_html in (("", (ROOT / "index.html").read_text(encoding="utf-8")), ("gallery.html", gallery_html), ("dojutsu-studio/index.html", html)):
        og = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[\w:]+|description)" content="([^"]*)">', page_html))
        assert og.get("og:url") == PAGES_URL + page_path, f"/{page_path}: og:url is {og.get('og:url')}"
        assert og.get("og:image", "").startswith(PAGES_URL) and (ROOT / og["og:image"][len(PAGES_URL):]).stat().st_size < 300_000, f"/{page_path}: og:image"
        assert og.get("og:title") and og.get("twitter:card") == "summary_large_image", f"/{page_path}: link preview tags"
        assert og.get("description") and og["description"] == og.get("og:description"), f"/{page_path}: description"
    assert f'<link rel="canonical" href="{PAGES_URL}dojutsu-studio/index.html">' in html, "The link to the look needs the canonical address"
    # Search engines: the addresses in the sitemap exist and are the canonical ones; the gallery names every eye as text
    for url in re.findall(r"<loc>([^<]+)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8")):
        assert url.startswith(PAGES_URL) and f'<link rel="canonical" href="{url}">' in (ROOT / url[len(PAGES_URL):]).read_text(encoding="utf-8"), f"Sitemap: {url}"
    eye_text = html_mod.unescape(re.search(r"<!-- EYES_LIST_START -->(.*?)<!-- EYES_LIST_END -->", gallery_html, re.S).group(1))
    unnamed = [e["id"] for e in BUILD.parse_index_html()["eyes"] if e["name"] not in eye_text]
    assert not unnamed, f"Eyes missing in the text of gallery.html: {unnamed}"

    # All getElementById(...) targets exist in index.html
    dom_ids = set(re.findall(r'\bid="([^"]+)"', html))
    for ref_id in set(re.findall(r"document\.getElementById\(\s*'([^']+)'\s*\)", html)):
        assert ref_id in dom_ids, f"Dangling getElementById('{ref_id}') in index.html"

    # LID_CURVES in JS repeats the constants of lidShapeU / lidShapeL (almighty, soul king, Kokushibo, Jinwoo, Bleach lids, all others)
    num = r"(-?[\d.]+)"
    curves = [tuple(float(x) for x in re.findall(num, row)) for row in re.findall(r"(?:4\d|5\d|LID_CURVES\[53\] =|LID_DEFAULT =):? ?\[([^\]]+)\]", html)]
    shapes = []
    for up, low in re.findall(r"float lidShapeU\(float x\)\{(.*?)\n?\}\nfloat lidShapeL\(float x\)\{(.*?)\n?\}\n", html, re.S):
        u, l = (re.search(r"uOpen[UL] \* ([\d.]+) \* pow\(.*?, ([\d.]+)\) \* \(1\.0 ([+-]) ([\d.]+) \* t\)", part) for part in (up, low))
        slant = re.search(r"slant = ([\d.]+) \* t", up)
        shapes.append(tuple(float(x) for x in (u[1], u[2], u[3] + u[4], l[1], l[2], l[3] + l[4], slant[1] if slant else 0)))
    assert len(shapes) == 6 and sorted(curves) == sorted(shapes), f"LID_CURVES differs from the lid curves of the eye shaders: {curves} / {shapes}"

    # Shader portability: no pow(x, 2.0) (undefined for x < 0) and no smoothstep with edge0 >= edge1 (undefined)
    shader_src = html[html.index('<script id="fs-scene"'):html.index("<script>", html.index('<script id="fs-comp"'))]
    assert not re.search(r"\bpow\([^;]*,\s*2\.0\s*\)", re.sub(r"//[^\n]*", "", shader_src)), "pow(x, 2.0) found in GLSL (undefined for negative x)"
    for m in re.finditer(r"\bsmoothstep\(\s*(-?[0-9.]+)\s*,\s*(-?[0-9.]+)\s*,", shader_src):
        assert float(m.group(1)) < float(m.group(2)), f"smoothstep with edge0 >= edge1 in GLSL: {m.group(0)}"
    js_code = re.sub(r"//[^\n]*", "", html)
    assert not re.search(r"\b(prompt|alert|confirm)\s*\(", js_code), "Native JS dialogs are invisible/blocked inside wallpaper hosts"

    notes.append(f"STATIC OK: {len(required)} required files | SHA-256 synced (studio <-> WE <-> 3 ZIPs) | no file > 100 MB")
    notes.append("COMPLIANCE OK: CSP active | 0 innerHTML | 0 prompt() | LICENSE+NOTICE shipped in every package")
    notes.append(f"SCHEMA OK: v{BUILD.VERSION} | {EXPECTED_EYES} eyes | BONUS last | 69 (+3 Reactive) Lively & 69 WE props wired | {len(OPTIONAL_BOOLS)} optionals OFF, long-press jutsu ON | Lively standard Type 1 nowplaying/pause, Reactive Type 2 + system info | WE square GIF preview + display conditions | portable GLSL")
    return notes


def run_security_checks() -> list[str]:
    """Browser-free security regression checks (they also run in CI with --static-only)."""
    notes: list[str] = []
    spec = importlib.util.spec_from_file_location("dojutsu_rgb_bridge_sec", RGB_DIR / "dojutsu_rgb_bridge.py")
    assert spec is not None and spec.loader is not None
    br = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(br)

    # RGB bridge: console text, Host / Origin / fetch-only guards, outbound HTTP, hostile OpenRGB data
    shown = br.printable("\x1b]52;c;QQ==\x07\x1b[2J\u009b31m\u202eitachi-ms" * 3)
    assert len(shown) <= 48 and all(ch.isprintable() for ch in shown), "Bridge console text must be printable only"
    assert br.printable({"eye": 1}) == ""
    for h in ("127.0.0.1", "localhost:17420", "[::1]:17420", "LOCALHOST"):
        assert br.is_loopback_host_header(h), h
    for h in ("[::1].evil.com", "localhost.", "evil.com", "127.0.0.1:1:2", "localhost@evil.com", "", None):
        assert not br.is_loopback_host_header(h), h
    for o in ("null", "file://", "https://abc.localhost", "http://127.0.0.1:8080"):
        assert br.is_allowed_origin(o), o
    for o in ("https://evil.example", "http://localhost.evil.com", "http://x\r\n .localhost", "chrome-extension://abc"):
        assert not br.is_allowed_origin(o), o
    assert not br.is_allowed_origin("null", frozenset(), allow_null=False)
    assert br.is_fetch_request({}) and br.is_fetch_request({"Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"})
    for hdrs in ({"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}, {"Sec-Fetch-Mode": "no-cors"},
                 {"Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "iframe"}):
        assert not br.is_fetch_request(hdrs), hdrs
    assert br.is_local_http_url("http://localhost:54236/chromasdk")
    for u in ("file:////host/share", "http://evil.com:80/x", "http://localhost/x", "http://u@localhost:1/", "https://localhost:1/", None):
        assert not br.is_local_http_url(u), u
    handlers = br._HTTP.handlers
    assert not any(isinstance(h, (urllib.request.HTTPRedirectHandler, urllib.request.FileHandler,
                                  urllib.request.FTPHandler, urllib.request.DataHandler)) for h in handlers)
    assert not any(isinstance(h, urllib.request.ProxyHandler) for h in handlers), "Outbound HTTP must ignore proxies"
    t0 = time.perf_counter()
    sides = br.OpenRGBBackend._led_sides(8, [(0xFFFFFFFF, None)])
    assert len(sides) == 8 and time.perf_counter() - t0 < 0.5, "A huge zone LED count must not stall the bridge"
    assert br.OpenRGBBackend.MAX_PKT_BYTES <= 64 * 1024 * 1024 and br.OpenRGBBackend.MAX_DEVICES <= 4096

    # SteelSeries GameSense: only a loopback address from GG's coreProps.json is used; 22 x 6 split; removed on exit
    import tempfile
    assert br.gamesense_base_url("127.0.0.1:19856") == "http://127.0.0.1:19856"
    assert br.gamesense_base_url("localhost:5000") == "http://127.0.0.1:5000"
    for addr in ("192.168.1.5:19856", "evil.example:80", "127.0.0.1:80@evil.com", "127.0.0.1.evil.com:1", "127.0.0.1",
                 "127.0.0.1:0", "127.0.0.1:1/x", "u@127.0.0.1:1", "", None):
        assert br.gamesense_base_url(addr) is None, addr
    gs_calls: list = []

    class MockGameSense(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a) -> None:
            pass

        def do_POST(self) -> None:
            gs_calls.append((self.path, json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0") or 0)))))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

    gg = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockGameSense)
    threading.Thread(target=gg.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as td:
            props = Path(td) / "coreProps.json"
            props.write_text(json.dumps({"address": "203.0.113.9:19856"}), encoding="utf-8")
            assert not br.SteelSeriesBackend(str(props)).connect() and not gs_calls, "Non-loopback GameSense address used"
            props.write_text("[" * 70000, encoding="utf-8")
            assert br.gamesense_url(str(props)) is None, "A huge or deeply nested coreProps.json must be refused"
            props.write_text(json.dumps({"address": f"127.0.0.1:{gg.server_address[1]}"}), encoding="utf-8")
            ss = br.SteelSeriesBackend(str(props))
            assert ss.connect() and ss.send((255, 0, 0), (0, 0, 255), {})
            bitmap = [body for path, body in gs_calls if path == "/game_event"][-1]["data"]["frame"]["bitmap"]
            assert len(bitmap) == 132 and bitmap[10] == [255, 0, 0] and bitmap[11] == [0, 0, 255], "SteelSeries left/right split"
            ss.close()
            assert [path for path, _ in gs_calls][-1] == "/remove_game", "The bridge must remove its GameSense game on exit"
    finally:
        gg.shutdown()
        gg.server_close()

    # Addresses, tokens and lamps from the command line
    for u in ("http://192.168.1.50", "http://wled.local/", "https://ha.example:8123", "http://127.0.0.1:8090", "http://[fe80::1]:8123"):
        assert br.device_url(u) == u.rstrip("/"), u
    for u in ("", "192.168.1.50", "file:///etc/passwd", "ftp://x/", "http://", "http://user:secret@host", "http://host:99999",
              "http://host/?a=b", "http://host/#x", "http://ho st", "http://host\r\nX: y", "http://host\x1b[2J"):
        assert br.device_url(u) is None, u
    assert br.HomeAssistantBackend.light_list(" light.desk, light.shelf_2 ,light.desk") == ["light.desk", "light.shelf_2"]
    for names in ("", ",", "switch.heater", "light.desk,lock.front_door", "light.a/../b", "light.A", "light.", ",".join(f"light.l{i}" for i in range(33))):
        assert br.HomeAssistantBackend.light_list(names) is None, names
    secret = "secret-Token.0123456789"
    with tempfile.TemporaryDirectory() as td:
        token_file = Path(td) / "ha-token.txt"
        for raw, want in ((f"\ufeff{secret}\r\n", secret), (secret, secret), ("", None), ("two words here", None), ("short", None),
                          (f"{secret}\r\nX-Header: 1", None), ("\u00fc" * 12, None), ("a" * 9000, None)):
            token_file.write_bytes(raw.encode("utf-8"))
            assert br.read_token(str(token_file)) == want, raw[:40]
        token_file.write_bytes(f"{secret}\r\n".encode("utf-16"))   # > in Windows PowerShell 5.1
        assert br.read_token(str(token_file)) == secret
        assert br.read_token(str(Path(td) / "none.txt")) is None and br.read_token(td) is None
        # Mistakes in the options end the program with a message that does not contain the token
        run = lambda *a: subprocess.run([sys.executable, str(RGB_DIR / "dojutsu_rgb_bridge.py"), "--port", "1", "--quiet", *a], capture_output=True, text=True, timeout=20)
        token_file.write_text(f"{secret} {secret}", encoding="utf-8")
        ha = ("--home-assistant", "http://127.0.0.1:1")
        for args, text in (((*ha,), "--ha-lights"), ((*ha, "--ha-lights", "light.a"), "--ha-token-file"),
                           ((*ha, "--ha-lights", "light.a", "--ha-token-file", str(token_file)), "contains only"),
                           (("--hyperion", "http://127.0.0.1:1", "--hyperion-token-file", str(token_file)), "contains only"),
                           (("--hyperion", "127.0.0.1:8090"), "--hyperion must be")):
            done = run(*args)
            assert done.returncode == 2 and text in done.stderr and secret not in done.stderr + done.stdout, (args, done.stderr)

    # The token goes to the given address only: a redirect is an error, and neither the status page nor a web page sees it
    reached: list = []

    class Redirect(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a) -> None:
            pass

        def _any(self) -> None:
            reached.append((self.server.role, self.headers.get("Authorization")))
            self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
            self.send_response(302 if self.server.role == "first" else 200)
            self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}{self.path}")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        do_GET = do_POST = _any

    first, other = (http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirect) for _ in range(2))
    first.role, other.role = "first", "other"
    for server in (first, other):
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    base = f"http://127.0.0.1:{first.server_address[1]}"
    ns = argparse.Namespace(port=0, backend="preview", openrgb_host="127.0.0.1", openrgb_port=1, wled="", hyperion=base, hyperion_token=secret,
                            home_assistant=base, ha_token=secret, ha_lights=["light.a"], brightness=1.0, preview=True, quiet=False)
    shown = io.StringIO()
    with contextlib.redirect_stdout(shown):
        st = br.RGBBridgeState(ns)
        try:
            for _ in range(3):
                answer = st.handle_packet({"id": "a", "main": [200, 0, 0], "ts": time.time() * 1000})
                time.sleep(0.1)
            told = json.dumps([answer, st.health()])
        finally:
            st.close()
            for server in (first, other):
                server.shutdown()
                server.server_close()
    assert {a for r, a in reached if r == "first"} == {f"token {secret}", f"Bearer {secret}"}, reached
    assert not [r for r, _ in reached if r == "other"], "A redirect must not be followed"
    assert "HTTP status 302" in shown.getvalue() and "302" in told, "The console and /health must say why it does not work"
    assert secret not in shown.getvalue() + told, "A token must never be printed or be part of an answer"
    source = (RGB_DIR / "dojutsu_rgb_bridge.py").read_text(encoding="utf-8")
    assert not re.search(r"SO_BROADCAST|IP_ADD_MEMBERSHIP|SOCK_DGRAM|239\.255|zeroconf|mdns", source, re.I), "The bridge must not search the network"

    ns = argparse.Namespace(port=0, backend="preview", openrgb_host="127.0.0.1", openrgb_port=1, wled="", hyperion="", home_assistant="",
                            brightness=1.0, preview=False, quiet=True)
    st = br.RGBBridgeState(ns)
    srv = br.ReusableTCPServer(("127.0.0.1", 0), br.make_handler(st))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post(payload: dict, headers: dict) -> int:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/rgb", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "text/plain", **headers}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=3) as res:
                return res.status
        except urllib.error.HTTPError as exc:
            return exc.code

    try:
        form = {"Origin": "null", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
        assert post({"main": [1, 2, 3]}, form) == 403 and st.packets == 0, "A cross-site form post must be refused"
        page = {"Origin": "null", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}
        assert post({"eye": "\x1b]0;x\x07one-tomoe", "main": [1, 2, 3]}, page) == 200 and st.last_eye == "]0;xone-tomoe"
        now_ms = time.time() * 1000
        assert post({"main": [9, 9, 9], "ts": 1e300}, page) == 200
        assert post({"eye": "real", "main": [200, 0, 0], "ts": now_ms}, page) == 200 and st.last_eye == "real", (
            "A bogus timestamp must not freeze the bridge")
        assert post({"eye": "late", "main": [1, 1, 1], "ts": now_ms - 100}, page) == 200 and st.last_eye == "real", (
            "Out-of-order frames must still be dropped")
    finally:
        srv.shutdown()
        srv.server_close()
        st.close()
    notes.append("SECURITY OK (RGB bridge): printable console | loopback Host | origin & fetch-only | no proxy/redirect/file | Razer URI | GameSense loopback-only + removed on exit | bounded OpenRGB | timestamp resync | device addresses | tokens from files, never printed or redirected | no network search")

    # Screen saver: the browser never gets input (input shield, foreground lock, immediate termination)
    cs = (WIN_DIR / "DojutsuStudio.cs").read_text(encoding="utf-8")
    for needle in ("sealed class InputShield", "LockSetForegroundWindow(LSFW_LOCK)", "static void KillBrowser", "ProcessCmdKey"):
        assert needle in cs, f"Screen saver input shield missing: {needle}"
    assert "CloseMainWindow" not in cs, "The screen saver must terminate the browser at once, not close it gracefully"
    assert "/r:System.Windows.Forms.dll" in (WIN_DIR / "build-scr.bat").read_text(encoding="utf-8")
    html = (STUDIO_DIR / "index.html").read_text(encoding="utf-8")
    scr_block = html[html.index("if(isScreensaver){"):html.index("let press = null;")]
    assert "preventDefault" in scr_block and "passive: false" in scr_block and "'contextmenu'" in scr_block
    # Lookup tables keyed by names from URLs / config files have no prototype ("constructor" is never an eye)
    for table in ("EYE_MAP", "DEFAULT_PRESETS", "CHARSETS", "BUILTIN_SCENES", "ATMO_IDX"):
        assert re.search(rf"const {table} = dict\(", html), f"{table} must be a prototype-free dict()"
    notes.append("SECURITY OK (screen saver & page): input shield + foreground lock + instant browser kill | prototype-free lookup tables")

    # GitHub Actions: actions pinned to commit SHAs, no persisted job token, hash-checked pip installs
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        text = wf.read_text(encoding="utf-8")
        for ref in re.findall(r"uses:\s*(\S+)", text):
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), f"{wf.name}: action not pinned to a commit SHA: {ref}"
        assert text.count("persist-credentials: false") == text.count("actions/checkout@"), f"{wf.name}: checkout must not persist the token"
        for line in re.findall(r"pip install[^\n]*", text):
            assert "--require-hashes" in line, f"{wf.name}: unpinned pip install: {line}"
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    for needle in ("SHA256SUMS.txt", "actions/attest-build-provenance@", "--verify-tag"):
        assert needle in release, f"release.yml: missing {needle}"
    for wf_name in ("ci.yml", "release.yml"):
        assert "git status --porcelain" in (ROOT / ".github" / "workflows" / wf_name).read_text(encoding="utf-8"), (
            f"{wf_name}: generated files must be checked with git status (git diff misses new files)")
    win_zip = ROOT / BUILD.WINDOWS_ZIP
    if win_zip.exists():   # only present after `build.py --windows-zip` (release builds)
        with zipfile.ZipFile(win_zip) as zf:
            assert zf.namelist() == [arc for _, arc in BUILD.WINDOWS_ZIP_FILES], f"{win_zip.name} contents: {zf.namelist()}"
            for src, arc in BUILD.WINDOWS_ZIP_FILES:
                if not src.endswith(".scr"):
                    assert zf.read(arc) == (ROOT / src).read_bytes(), f"{win_zip.name}: {arc} is out of date"
    # The rename fix changes nothing but the windows of Lively's web player and its own autostart entry
    fix = (FIX_DIR / "LivelyRenameFix.cs").read_text(encoding="utf-8")
    assert 'const string Player = "Lively.Player.WebView2.exe"' in fix and "Registry.CurrentUser" in fix
    assert fix.count("OpenProcess(") == 2 and "OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid)" in fix, "Only the name of a process may be read"
    for needle in ("LocalMachine", "ProcessMemory", "CreateRemoteThread", "SetWindowsHookEx", "SendInput", "GetAsyncKeyState", "System.Net", "cmd.exe"):
        assert needle not in fix, f"LivelyRenameFix.cs must not use {needle}"
    # It sleeps until Windows reports an event, or for two seconds: a missed report must not leave the desktop broken for long
    assert "DllImportSearchPath.System32" in fix and "Timer" not in fix and "const uint LookMs = 2000;" in fix and "const uint SettleMs = 100;" in fix
    assert "again ? 0 : settle && !inFront ? SettleMs : LookMs, QS_ALLINPUT)" in fix
    # Separating and joining the input: joined only after it was separated, and joined again when the program ends
    assert "EnableWindow" not in fix and fix.count("AttachThreadInput(") == 5 and fix.count("SetFocus(") == 2
    assert "        AttachThreadInput(w.Thread, desktopThread, false);\n        w.ApartFrom = desktopThread;\n" in fix
    assert "if (w.ApartFrom != 0 && AttachThreadInput(w.Thread, w.ApartFrom, true)) w.ApartFrom = 0;" in fix
    assert "if (IsSame(hwnd, known[hwnd])) Join(known[hwnd]);" in fix and "if (!IsSame(w.Key, w.Value)) gone.Add(w.Key);" in fix
    assert "if (!AttachThreadInput(own, thread, true)) return;" in fix and "try { SetFocus(browser); } finally { AttachThreadInput(own, thread, false); }" in fix
    assert "if (!Answers(desktop) || !Answers(browser)) return;" in fix, "SetFocus waits for both windows: both must answer first"
    assert "                GiveKeys(desktop, desktopThread, h);\n" in fix and 'if (drag != "" && drag != w.Drag && inFront) EndFrame(desktop, desktopThread);' in fix
    # The selection frame is ended only while the icon list holds the mouse: otherwise the user drags an icon
    assert "|| input.capture != list) return;" in fix and fix.count("WM_CANCELMODE") == 2
    # Without the versions of Windows in its manifest, Windows asks after a run whether the program worked
    manifest = ET.fromstring((FIX_DIR / "LivelyRenameFix.manifest").read_text(encoding="utf-8").split("?>", 1)[1])
    ids = [el.get("Id") for el in manifest.iter("{urn:schemas-microsoft-com:compatibility.v1}supportedOS")]
    level = [el.get("level") for el in manifest.iter("{urn:schemas-microsoft-com:asm.v3}requestedExecutionLevel")]
    assert ids == ["{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"] and level == ["asInvoker"], f"LivelyRenameFix.manifest: {ids} {level}"
    assert manifest.find("{urn:schemas-microsoft-com:asm.v1}assemblyIdentity").get("version") == f"{BUILD.VERSION}.0.0.0"
    assert "/win32manifest:LivelyRenameFix.manifest" in (FIX_DIR / "build.bat").read_text(encoding="utf-8")
    fix_zip = ROOT / BUILD.RENAME_FIX_ZIP
    if fix_zip.exists():   # only present after `build.py --rename-fix-zip` (release builds)
        with zipfile.ZipFile(fix_zip) as zf:
            assert zf.namelist() == [arc for _, arc in BUILD.RENAME_FIX_ZIP_FILES], f"{fix_zip.name} contents: {zf.namelist()}"
            for src, arc in BUILD.RENAME_FIX_ZIP_FILES:
                if not src.endswith(".exe"):
                    assert zf.read(arc) == (ROOT / src).read_bytes(), f"{fix_zip.name}: {arc} is out of date"
    for package in (BUILD.LIVELY_ZIP, BUILD.LIVELY_REACTIVE_ZIP, BUILD.WE_ZIP, BUILD.WINDOWS_ZIP, BUILD.RGB_ZIP, BUILD.RENAME_FIX_ZIP):
        assert release.count(package) == 3, f"release.yml must name {package} in the checksums, the provenance and the release files"
    # The bridge package with its own Python: only the file of python.org with the checksum in build.py is accepted
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("python.exe", b"x")
    try:
        BUILD.python_embed_files(buf.getvalue())
        raise AssertionError("build.py accepts a Python package with another checksum")
    except SystemExit:
        pass
    assert re.fullmatch(r"https://www\.python\.org/ftp/python/(3\.\d+\.\d+)/python-\1-embed-amd64\.zip", BUILD.PYTHON_EMBED_URL), BUILD.PYTHON_EMBED_URL
    assert re.fullmatch(r"[0-9a-f]{64}", BUILD.PYTHON_EMBED_SHA256)
    assert "scripts/build.py --windows-zip --rgb-zip" in release and release.count(BUILD.RGB_ZIP) == 3, "release.yml: checksums, provenance and upload must name the bridge package"
    rgb_zip = ROOT / BUILD.RGB_ZIP
    if rgb_zip.exists():   # only present after `build.py --rgb-zip` (release builds)
        with zipfile.ZipFile(rgb_zip) as zf:
            names = zf.namelist()
            own = [arc for _, arc in BUILD.RGB_ZIP_FILES]
            assert names[:len(own)] == own and all(re.fullmatch(r"python/[\w.-]+", n) for n in names[len(own):]), f"{rgb_zip.name} contents: {names}"
            assert {"python/python.exe", "python/pythonw.exe", "python/LICENSE.txt"} <= set(names), f"{rgb_zip.name}: Python is incomplete"
            for src, arc in BUILD.RGB_ZIP_FILES:
                assert zf.read(arc) == (ROOT / src).read_bytes(), f"{rgb_zip.name}: {arc} is out of date"
    reqs = (ROOT / "requirements-ci.txt").read_text(encoding="utf-8")
    assert re.search(r"^pillow==\d", reqs, re.M) and "--hash=sha256:" in reqs
    groups = re.search(r"parts: (\[.*\])", (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert groups and sorted(",".join(json.loads(groups.group(1))).split(",")) == sorted(RUNTIME_PARTS) == sorted(",".join(SIDE_BY_SIDE + ALONE).split(",")), \
        "ci.yml and verify_all.py must run every one of RUNTIME_PARTS exactly once"
    notes.append("SECURITY OK (CI): actions pinned to SHAs | no persisted token | hash-checked pip | release checksums + provenance | every part of the tests runs")
    return notes


class OpenRazerMock:
    """Stand-in for the openrazer-daemon and its Python library: DeviceManager, devices, fx, fx.misc and fx.advanced behave as
    in openrazer 3.12 (pylib/openrazer/client). A connection stops working when the daemon ends, as on the session bus."""

    KEYBOARD, MOUSE, HEADSET, ESSENTIAL = "Mock Keyboard", "Mock Mouse", "Mock Headset", "Mock Essential"

    def __init__(self) -> None:
        self.up = False
        self.run = 0                   # counts restarts
        self.opened = 0
        self.sync = True
        self.lock = threading.RLock()
        self.asleep: set = set()       # names of devices that answer with an error
        self.log: list = []            # (device, what, value)
        # name -> matrix size; the effect of each LED zone. The daemon keeps these effects in a file.
        self.devices: dict = {
            self.KEYBOARD: ((6, 22), {"fx": ["ripple", [1, 2, 3, 0, 0, 0, 0, 0, 0], 1, 1]}),
            self.MOUSE: ((1, 3), {"logo": ["spectrum", [0] * 9, 1, 1]}),
            self.HEADSET: (None, {"fx": ["breathDual", [9, 8, 7, 6, 5, 4, 0, 0, 0], 1, 1]}),
            self.ESSENTIAL: (None, {"scroll": ["wave", [0] * 9, 1, 2], "logo": ["reactive", [5, 6, 7, 0, 0, 0, 0, 0, 0], 3, 1]}),
        }
        self.rippling = {self.KEYBOARD}   # the daemon draws ripples itself: a frame stops that, and restore() does not start it again
        self.before = self.effects()

    def effects(self) -> dict:
        """What the devices show. An effect such as wave has no colors of its own; the daemon keeps the last ones."""
        used = {"static": 3, "reactive": 3, "ripple": 3, "breathDual": 6}
        return {(n, zone): (e[0], list(e[1][:used.get(e[0], 0)]), e[2], e[3], n in self.rippling) for n, (_, zones) in self.devices.items() for zone, e in zones.items()}

    def frames(self, name: str) -> list:
        return [v for n, what, v in list(self.log) if n == name and what == "frame"]

    def statics(self, name: str) -> list:
        return [v for n, what, v in list(self.log) if n == name and what == "static"]

    def start(self) -> None:
        with self.lock:
            self.up, self.run, self.sync = True, self.run + 1, True

    def stop(self) -> None:
        self.up = False

    def open(self):
        with self.lock:
            self.opened += 1
            return self.Manager(self)

    class Manager:
        def __init__(self, daemon) -> None:
            self.d, self.run = daemon, daemon.run
            self.check()
            self.devices = [OpenRazerMock.Device(self, name) for name in list(daemon.devices)]

        def check(self, name: str = "") -> None:
            if not self.d.up or self.run != self.d.run:
                raise RuntimeError("org.freedesktop.DBus.Error.ServiceUnknown")
            if name and (name in self.d.asleep or name not in self.d.devices):
                raise OSError("org.freedesktop.DBus.Error.UnknownObject")

        @property
        def sync_effects(self) -> bool:
            self.check()
            return self.d.sync

        @sync_effects.setter
        def sync_effects(self, on: bool) -> None:
            self.check()
            assert isinstance(on, bool)
            self.d.sync = on

    class Device:
        def __init__(self, manager, name: str) -> None:
            size, zones = manager.d.devices[name]
            self.name, self.serial = name, f"XX{sum(name.encode())}"
            self.fx = OpenRazerMock.Zone(manager, name, "fx")
            self.fx.has = lambda what: what == ("static" if "fx" in zones else None) or what.replace("_static", "") in zones
            self.fx.misc = argparse.Namespace(scroll_wheel=None, left=None, right=None, backlight=None, logo=None)
            for zone in zones:
                if zone != "fx":
                    setattr(self.fx.misc, {"scroll": "scroll_wheel"}.get(zone, zone), OpenRazerMock.Zone(manager, name, zone))
            self.fx.advanced = OpenRazerMock.Matrix(manager, name, *size) if size else None

    class Zone:
        """fx of a device, or one LED of fx.misc"""

        def __init__(self, manager, name: str, zone: str) -> None:
            self.m, self.name, self.zone = manager, name, zone

        def _own(self) -> list:
            self.m.check(self.name)
            return self.m.d.devices[self.name][1][self.zone]   # KeyError: getEffect does not exist for this device

        effect = property(lambda self: self._own()[0])
        colors = property(lambda self: bytes(self._own()[1]))
        speed = property(lambda self: self._own()[2])
        wave_dir = property(lambda self: self._own()[3])

        def _set(self, effect: str, *colors: int, speed: int | None = None, wave_dir: int | None = None) -> None:
            own = self._own()
            assert all(type(v) is int and 0 <= v <= 255 for v in colors), colors
            own[0], own[1][:len(colors)] = effect, colors
            own[2], own[3] = own[2] if speed is None else speed, own[3] if wave_dir is None else wave_dir
            self.m.d.log.append((self.name, "static" if effect == "static" else "effect", (self.zone, effect, colors)))

        def static(self, red, green, blue) -> None:
            self._set("static", red, green, blue)

        def spectrum(self) -> None:
            self._set("spectrum")

        def wave(self, direction) -> None:
            assert direction in (1, 2)
            self._set("wave", wave_dir=direction)

        def reactive(self, red, green, blue, time) -> None:
            assert time in (1, 2, 3, 4)
            self._set("reactive", red, green, blue, speed=time)

        def breath_dual(self, *colors) -> None:
            assert len(colors) == 6
            self._set("breathDual", *colors)

        def ripple(self, red, green, blue, refreshrate=0.05) -> None:
            self._set("ripple", red, green, blue)
            self.m.d.rippling.add(self.name)

    class Matrix:
        """fx.advanced; its attribute "matrix" is the frame"""

        def __init__(self, manager, name: str, rows: int, cols: int) -> None:
            self.m, self.name, self.rows, self.cols = manager, name, rows, cols
            self.cells = {}
            self.matrix = self

        def __setitem__(self, key, rgb) -> None:
            assert isinstance(key, tuple) and 0 <= key[0] < self.rows and 0 <= key[1] < self.cols, key
            assert isinstance(rgb, (list, tuple)) and len(rgb) == 3 and all(0 <= v <= 255 for v in rgb), rgb
            self.cells[key] = list(rgb)

        def draw(self) -> None:
            self.m.check(self.name)
            self.m.d.rippling.discard(self.name)
            self.m.d.log.append((self.name, "frame", [[self.cells.get((r, c), [0, 0, 0]) for c in range(self.cols)] for r in range(self.rows)]))

        def restore(self) -> None:
            self.m.check(self.name)
            self.m.d.log.append((self.name, "restore", None))


class RgbMocks:
    """Stand-ins for Razer Chroma, SteelSeries GG, OpenRGB, OpenRazer, WLED, Hyperion and Home Assistant, those with a network
    interface on free local ports. They record what they are sent."""

    TOKEN = "mock-token-0123456789"

    def __init__(self, folder: Path) -> None:
        self.razer: list = []      # (method, path, body)
        self.gg: list = []         # (path, body)
        self.wled: list = []       # bodies of POST requests
        self.orgb: list = []       # (packet id, data)
        self.hyperion: list = []   # bodies
        self.ha: list = []         # (path, body) of POST requests
        self.auth: dict = {}       # kind -> Authorization header of the last request
        self.bad: dict = {}        # kind -> (status, body) that is sent instead of a good answer
        self.lamps = {
            "light.desk": {"state": "on", "attributes": {"brightness": 120, "color_mode": "color_temp", "color_temp_kelvin": 2700, "friendly_name": "Desk",
                                                         "supported_color_modes": ["color_temp", "hs"], "effect": None}},
            "light.shelf": {"state": "off", "attributes": {"brightness": None, "friendly_name": "Shelf"}},
        }
        self.openrazer = OpenRazerMock()
        self.razer_result: dict = {}
        self.gg_delay = 0.0
        self.wled_state = {"on": False, "bri": 90, "ps": -1, "pl": -1, "seg": [{"id": 0, "col": [[1, 2, 3], [4, 5, 6], [7, 8, 9]], "fx": 5}]}
        self.props = folder / "coreProps.json"
        self.servers: dict = {}
        self.orgb_conns: list = []
        self.orgb_shown: list | None = None   # LED colors while the device is in custom mode
        self.ports: dict = {}
        mocks = self

        class Http(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a) -> None:
                pass

            def _any(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
                body = json.loads(raw) if raw else None
                mocks.auth[self.server.kind] = self.headers.get("Authorization")
                self.send_reply(mocks.answer(self.server.kind, self.command, self.path, body, self.server.server_address[1]))

            do_GET = do_POST = do_PUT = do_DELETE = _any

            def send_reply(self, obj) -> None:
                status, obj = obj if isinstance(obj, tuple) else (200, obj)
                data = obj if isinstance(obj, bytes) else json.dumps(obj).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._http = Http

    def answer(self, kind: str, method: str, path: str, body, port: int):
        if kind == "razer":
            self.razer.append((method, path, body))
            if path == "/razer/chromasdk":
                return {"sessionid": 1, "uri": f"http://localhost:{port}/chromasdk"}
            return {"tick": 1} if path.endswith("/heartbeat") else {"result": self.razer_result.get(path.rsplit("/", 1)[-1], 0)}
        if kind == "gg":
            time.sleep(self.gg_delay)
            self.gg.append((path, body))
            return {}
        if kind == "hyperion":
            self.hyperion.append(body)
            return self.bad.get(kind) or {"command": body["command"], "success": True, "tan": 0}
        if kind == "ha":
            return self._home_assistant(method, path, body)
        if method == "POST":
            self.wled.append(body)
            return {"success": True}
        return self.wled_state

    def _home_assistant(self, method: str, path: str, body):
        if self.auth["ha"] != f"Bearer {self.TOKEN}":
            return 401, b"401: Unauthorized"
        if self.bad.get("ha"):
            return self.bad["ha"]
        if method == "GET":
            lamp = self.lamps.get(path.rsplit("/", 1)[-1])
            return {"entity_id": path.rsplit("/", 1)[-1], **lamp} if lamp else (404, {"message": "Entity not found."})
        self.ha.append((path, body))
        if path == "/api/services/light/turn_on":
            for name in body["entity_id"]:
                self.lamps[name] = {"state": "on", "attributes": {"brightness": body["brightness"], "color_mode": "rgb", "rgb_color": body["rgb_color"]}}
        elif path == "/api/services/scene/apply":
            for name, state in body["entities"].items():
                self.lamps[name] = {"state": state["state"], "attributes": {k: v for k, v in state.items() if k != "state"}}
        else:
            return 400, {"message": "Bad request"}
        return []

    def start(self, kind: str) -> None:
        if kind == "openrazer":
            self.openrazer.start()
            return
        if kind == "orgb":
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":   # the port can be used again right after a stop
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", self.ports.get(kind, 0)))
            srv.listen(4)
            self.ports[kind] = srv.getsockname()[1]
            self.servers[kind] = srv
            threading.Thread(target=self._orgb_loop, args=(srv,), daemon=True).start()
            return
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", self.ports.get(kind, 0)), self._http)
        srv.kind, srv.daemon_threads = kind, True
        self.ports[kind] = srv.server_address[1]
        self.servers[kind] = srv
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        if kind == "gg":
            self.props.write_text(json.dumps({"address": f"127.0.0.1:{self.ports[kind]}"}), encoding="utf-8")

    def drop_orgb(self) -> None:
        for conn in self.orgb_conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()
        self.orgb_conns.clear()

    def stop(self, kind: str) -> None:
        if kind == "openrazer":
            self.openrazer.stop()
            return
        srv = self.servers.pop(kind, None)
        if srv is None:
            return
        if kind == "orgb":
            if os.name != "nt":   # Linux keeps listening until accept() in the other thread returns
                srv.shutdown(socket.SHUT_RDWR)
            srv.close()
            self.drop_orgb()
            return
        srv.shutdown()
        srv.server_close()

    def stop_all(self) -> None:
        for kind in list(self.servers):
            self.stop(kind)

    # A keyboard with 4 LEDs and two modes. "Breathing" (index 1) is active and has one color per LED.
    ORGB_COLORS = [(9, 8, 7), (6, 5, 4), (3, 2, 1), (10, 11, 12)]

    @staticmethod
    def orgb_mode(name: bytes, value: int, color_mode: int) -> bytes:
        return (struct.pack("<H", len(name) + 1) + name + b"\0" + struct.pack("<i", value)
                + struct.pack("<11I", 7, 1, 9, 0, 100, 1, 2, 5, 80, 0, color_mode) + struct.pack("<H", 1) + bytes((1, 2, 3, 0)))

    def orgb_controller(self) -> bytes:
        def s(text: bytes) -> bytes:
            return struct.pack("<H", len(text) + 1) + text + b"\0"
        body = struct.pack("<i", 5) + s(b"Mock Keyboard") + s(b"v") + s(b"d") + s(b"1") + s(b"0001") + s(b"USB")
        body += struct.pack("<Hi", 2, 0 if self.orgb_shown else 1) + self.orgb_mode(b"Direct", 0, 1) + self.orgb_mode(b"Breathing", 3, 1)
        body += struct.pack("<H", 0) + struct.pack("<H", 4) + b"".join(s(b"Key") + struct.pack("<I", i) for i in range(4))
        body += struct.pack("<H", 4) + b"".join(bytes((*c, 0)) for c in (self.orgb_shown or self.ORGB_COLORS))
        return struct.pack("<I", len(body) + 4) + body

    def _orgb_loop(self, srv: socket.socket) -> None:
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            self.orgb_conns.append(conn)
            threading.Thread(target=self._orgb_serve, args=(conn,), daemon=True).start()

    def _orgb_serve(self, conn: socket.socket) -> None:
        try:
            stream = conn.makefile("rb")
            while True:
                hdr = stream.read(16)
                if len(hdr) < 16:
                    return
                _, dev, pid, length = struct.unpack("<4sIII", hdr)
                data = stream.read(length)
                reply = {40: struct.pack("<I", 3), 0: struct.pack("<I", 1)}.get(pid) or (self.orgb_controller() if pid == 1 else None)
                if reply is not None:
                    conn.sendall(struct.pack("<4sIII", b"ORGB", dev, pid, len(reply)) + reply)
                elif pid != 50:
                    self.orgb.append((pid, data))
                    if pid == 1101:
                        self.orgb_shown = None
                    elif pid == 1100 or self.orgb_shown:
                        self.orgb_shown = [(50, 50, 50)] * 4
        except (OSError, ValueError):
            pass


def run_rgb_bridge_checks() -> list[str]:
    """The RGB bridge against stand-ins for every supported program. No real device is used."""
    import tempfile
    spec = importlib.util.spec_from_file_location("dojutsu_rgb_bridge_dev", RGB_DIR / "dojutsu_rgb_bridge.py")
    assert spec is not None and spec.loader is not None
    br = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(br)
    RED, BLUE, GREEN = [200, 0, 0], [0, 0, 200], [0, 200, 0]
    good: dict[str, bool] = {}
    # Shorter waits than in real use, so that the checks take seconds
    for cls in (br.OpenRGBBackend, br.RazerChromaBackend, br.SteelSeriesBackend, br.OpenRazerBackend, br.HyperionBackend, br.HomeAssistantBackend):
        cls.RETRY_S = 0.3
    br.RazerChromaBackend.MISSING_S = br.OpenRazerBackend.MISSING_S = 0.8
    # Razer's Windows service as the checks want it, not as it is on this computer
    razer_service = {"stopped": False}
    real_service_check, br.windows_service_stopped = br.windows_service_stopped, lambda name: razer_service["stopped"]
    br.RazerChromaBackend.SERVICE_CHECK_S = 0.2
    br.OpenRazerBackend.RESCAN_S, br.OpenRazerBackend.SETTLE_S, br.HomeAssistantBackend.GAP_S = 1.0, 0.3, 0.2
    # Without Linux and OpenRazer's library there is no such backend, so the bridge runs as it does without this support
    if not sys.platform.startswith("linux"):
        good["OpenRazer only on Linux"] = not br.OpenRazerBackend.installed()
    br.OpenRazerBackend.installed = staticmethod(lambda: True)
    br.RGBBridgeState.SOURCE_HOLD_S = 0.6
    br.RGBBridgeState.IDLE_RELEASE_S = 1.2

    def until(cond, sec: float = 6.0) -> bool:
        end = time.monotonic() + sec
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.02)
        return bool(cond())

    class Rig:
        """A bridge and its stand-ins; send() acts as the wallpaper"""

        def __init__(self, *kinds: str, backend: str = "auto", wled: bool = False, hyperion: bool = False, ha: str = "", token: str = RgbMocks.TOKEN) -> None:
            self.dir = tempfile.TemporaryDirectory()
            self.m = RgbMocks(Path(self.dir.name))
            for kind in ("razer", "orgb", *(["hyperion"] if hyperion else []), *(["ha"] if ha else [])):   # reserve a port, so that a program can start later
                self.m.start(kind)
                self.m.stop(kind)
            for kind in kinds:
                self.m.start(kind)
            self.st = br.RGBBridgeState(argparse.Namespace(
                port=0, backend=backend, openrgb_host="127.0.0.1", openrgb_port=self.m.ports["orgb"],
                wled=f"http://127.0.0.1:{self.m.ports['wled']}" if wled else "", brightness=1.0, preview=False, quiet=True,
                hyperion=f"http://localhost:{self.m.ports['hyperion']}" if hyperion else "", hyperion_token=token,
                home_assistant=f"http://127.0.0.1:{self.m.ports['ha']}" if ha else "", ha_token=token, ha_lights=ha.split(",")))
            # Nothing is contacted before the first color, so the addresses can be set now
            self.st.razer.endpoint = f"http://localhost:{self.m.ports['razer']}/razer/chromasdk"
            self.st.steelseries.props_path = str(self.m.props)
            self.st.openrazer._open = self.m.openrazer.open

        def send(self, main=RED, **more) -> dict:
            return self.st.handle_packet({"id": "a", "main": main, "hot": [255, 255, 255], "ts": time.time() * 1000, **more}, wait_hw=False)

        def stream(self, sec: float, main=RED, cond=None, **more) -> bool:
            end = time.monotonic() + sec
            while time.monotonic() < end:
                self.send(main, **more)
                if cond and cond():
                    return True
                time.sleep(0.05)
            return cond is None

        def close(self) -> None:
            self.st.close()
            self.m.stop_all()
            self.dir.cleanup()

    def razer_colors(m: RgbMocks, dev: str = "mouse") -> list:
        return [b for meth, p, b in m.razer if meth == "PUT" and p.endswith("/" + dev)]

    def gg_events(m: RgbMocks) -> list:
        return [b["data"]["frame"] for p, b in m.gg if p == "/game_event"]

    def last(items: list, default=None):
        return items[-1] if items else default

    def late_start() -> None:
        # Programs that start later are found, in both orders; nothing is touched before the wallpaper sends a color
        for first, second in (("gg", "razer"), ("razer", "gg")):
            rig = Rig(first)
            time.sleep(0.3)
            good[f"no device is touched before the first color ({first})"] = not rig.m.razer and not rig.m.gg
            seen = {"gg": lambda: bool(gg_events(rig.m)), "razer": lambda: bool(razer_colors(rig.m))}
            ok = rig.stream(4, cond=seen[first])
            rig.m.start(second)
            good[f"{second} opened after {first} is found"] = ok and rig.stream(5, cond=seen[second])
            rig.m.razer.clear(), rig.m.gg.clear()
            rig.stream(0.4, GREEN)
            good[f"both keep getting colors ({first} first)"] = seen["gg"]() and seen["razer"]()
            rig.close()

    def soon_again() -> None:
        # Paused and played again within seconds: the lights come back at once, not at the next search
        for kind, name in (("orgb", "openrgb"), ("razer", "razer")):
            rig = Rig()
            rig.m.start(kind)
            backend = getattr(rig.st, name)
            rig.stream(4, cond=lambda: backend.connected)
            backend.RETRY_S = 60
            rig.st.handle_packet({"id": "a", "release": True, "ts": time.time() * 1000}, wait_hw=False)
            gone = until(lambda: not backend.connected)
            good[f"{name} again soon after a release"] = gone and rig.stream(3, GREEN, cond=lambda: backend.connected)
            rig.close()

    def openrgb_later() -> None:
        # OpenRGB opened later takes over and the others get their own lighting back; when it closes, they are used again
        rig = Rig("gg", "razer")
        rig.stream(4, cond=lambda: gg_events(rig.m) and razer_colors(rig.m))
        rig.m.start("orgb")
        took = rig.stream(5, cond=lambda: any(p == 1050 for p, _ in rig.m.orgb) and ("DELETE", "/chromasdk", None) in rig.m.razer
                          and any(p == "/stop_game" for p, _ in rig.m.gg))
        rig.m.stop("orgb"), rig.m.razer.clear(), rig.m.gg.clear()
        good["OpenRGB takes over and hands back"] = took and rig.stream(5, GREEN, cond=lambda: gg_events(rig.m) and razer_colors(rig.m))
        rig.close()

    def hand_back() -> None:
        # Handing the lights back: on a release message, when the colors stop, and when the bridge ends
        rig = Rig("orgb", "wled", wled=True)
        mode = struct.pack("<I", 8 + len(rig.m.orgb_mode(b"Breathing", 3, 1))) + struct.pack("<i", 1) + rig.m.orgb_mode(b"Breathing", 3, 1)
        leds = struct.pack("<IH", 6 + 16, 4) + b"".join(bytes((*c, 0)) for c in rig.m.ORGB_COLORS)
        restored = lambda: rig.m.orgb[-2:] == [(1101, mode), (1050, leds)]
        wled_back = lambda: bool(rig.m.wled) and rig.m.wled[-1].get("on") is False and rig.m.wled[-1]["seg"][0]["col"][0] == [1, 2, 3]
        lit = lambda: any(p == 1050 for p, _ in rig.m.orgb) and bool(rig.m.wled) and rig.m.wled[-1].get("on") is True
        rig.stream(4, cond=lit)
        good["custom mode before the first color"] = [p for p, _ in rig.m.orgb][:2] == [1100, 1050]
        late = time.time() * 1000 - 50
        rig.st.handle_packet({"id": "a", "release": True, "ts": time.time() * 1000}, wait_hw=False)
        rig.send(ts=late)   # was on its way when the wallpaper let go
        good["release message: OpenRGB mode, LED colors and WLED"] = until(lambda: restored() and wled_back())
        time.sleep(0.3)
        good["a late color does not take the lights again"] = restored() and wled_back()
        rig.m.orgb.clear()
        rig.stream(4, cond=lambda: any(p == 1050 for p, _ in rig.m.orgb))
        rig.m.drop_orgb(), rig.m.orgb.clear()   # OpenRGB closes the connection while the devices show our colors
        rig.stream(4, GREEN, cond=lambda: any(p == 1050 for p, _ in rig.m.orgb))
        rig.st.handle_packet({"id": "a", "release": True, "ts": time.time() * 1000}, wait_hw=False)
        good["the first mode is kept over a reconnect"] = until(restored)
        rig.m.orgb.clear(), rig.m.wled.clear()
        good["colors after a release work again"] = rig.stream(4, GREEN, cond=lit)
        good["colors that stop hand the lights back"] = until(lambda: restored() and wled_back(), 4)
        rig.m.orgb.clear(), rig.m.wled.clear()
        rig.stream(4, cond=lit)
        rig.st.close()
        good["the end of the bridge hands the lights back"] = restored() and wled_back()
        rig.close()
        rig = Rig("gg", "razer")
        rig.stream(4, cond=lambda: gg_events(rig.m) and razer_colors(rig.m))
        rig.st.handle_packet({"id": "a", "release": True, "ts": time.time() * 1000}, wait_hw=False)
        good["release message: Razer and SteelSeries"] = until(lambda: last(rig.m.razer, " ")[0] == "DELETE" and last(rig.m.gg, " ")[0] == "/stop_game")
        rig.m.razer.clear(), rig.m.gg.clear()
        good["Razer and SteelSeries after a release"] = rig.stream(4, GREEN, cond=lambda: gg_events(rig.m) and razer_colors(rig.m))

        # Two wallpapers: one of them controls the lights, the one that was used last
        rig.m.gg.clear()
        now_ms = time.time() * 1000
        states = {"a": set(), "b": set()}
        for _ in range(12):
            states["a"].add(rig.send(RED, used=now_ms - 5000)["state"])
            states["b"].add(rig.send(BLUE, id="b", used=now_ms - 9000)["state"])
            time.sleep(0.04)
        mains = [f["main-color"] for f in gg_events(rig.m)]
        good["two wallpapers do not alternate"] = "other" in states["b"] and "other" not in states["a"] and all(c["blue"] == 0 for c in mains)
        rig.m.gg.clear()
        for _ in range(12):
            rig.send(RED, used=now_ms - 5000)
            rig.send(BLUE, id="b", used=now_ms - 100)
            time.sleep(0.04)
        mains = [f["main-color"] for f in gg_events(rig.m)]
        good["the wallpaper used last takes over"] = bool(mains) and mains[-1]["blue"] == 200 and sum(c["red"] == 200 for c in mains) <= 1
        good["the other one follows when it stops"] = rig.stream(3, RED, cond=lambda: last(gg_events(rig.m), {"main-color": {"red": 0}})["main-color"]["red"] == 200)
        good["a time in the future gives no lasting right"] = (rig.send(BLUE, id="b", used=9e15)["state"] != "other" and time.sleep(0.05) is None
                                                              and rig.send(RED, used=time.time() * 1000 + 1)["state"] != "other")
        rig.close()

    def razer_service_off() -> None:
        # Synapse answers "result 0" and shows nothing while its Windows service is stopped: the bridge has to say so
        rig = Rig("razer")
        told = lambda: "Razer Chroma SDK Service" in " ".join(rig.st.health()["problems"])
        rig.stream(4, cond=lambda: razer_colors(rig.m))
        good["Razer service runs: no problem"] = bool(razer_colors(rig.m)) and not told()
        razer_service["stopped"] = True
        good["Razer service stopped is told"] = rig.stream(3, cond=told)
        rig.m.razer.clear()
        good["Razer service stopped: colors are still sent"] = rig.stream(3, GREEN, cond=lambda: razer_colors(rig.m))
        razer_service["stopped"] = False
        good["Razer service started later"] = rig.stream(3, cond=lambda: not told())
        razer_service["stopped"] = True
        rig.stream(3, cond=told)
        rig.m.stop("razer")
        good["Synapse closed: no word about its service"] = rig.stream(8, BLUE, cond=lambda: not told())   # a new color, so that it is noticed at once
        razer_service["stopped"] = False
        rig.close()
        # The real question to Windows: a service that always runs, and one that does not exist
        good["Windows is asked about a service"] = not real_service_check("RpcSs") and not real_service_check("DojutsuNoSuchService")

    def razer() -> None:
        # Razer: left and right half, error results, no repeated requests, a slow program does not delay the others
        rig = Rig("gg", "razer")
        rig.stream(3, RED, dual=True, rightMain=BLUE, cond=lambda: razer_colors(rig.m) and razer_colors(rig.m, "keyboard") and razer_colors(rig.m, "chromalink"))
        none = {"effect": "", "param": [[0] * 7] * 9}
        kb, ms = last(razer_colors(rig.m, "keyboard"), none), last(razer_colors(rig.m), none)
        good["Razer keyboard halves"] = kb["effect"] == "CHROMA_CUSTOM" and len(kb["param"]) == 6 and all(row == [200] * 11 + [200 << 16] * 11 for row in kb["param"])
        good["Razer mouse halves"] = (ms["effect"] == "CHROMA_CUSTOM2" and [len(r) for r in ms["param"]] == [7] * 9 and ms["param"][2][0] == ms["param"][2][3] == 200
                                      and ms["param"][2][6] == ms["param"][7][3] == 200 << 16)
        good["other Razer devices get the main color"] = last(razer_colors(rig.m, "headset")) == {"effect": "CHROMA_STATIC", "param": {"color": 200}}
        rig.m.razer.clear()
        rig.stream(0.6, RED, dual=True, rightMain=BLUE)
        good["an unchanged color is not sent again"] = len([1 for m, _, _ in rig.m.razer if m == "PUT"]) == 0
        rig.m.razer_result = {"headset": 1168, "keypad": 1168}
        rig.m.razer.clear()
        for i in range(24):
            rig.send([10 + i * 8, 0, 0])
            time.sleep(0.05)
        good["a missing Razer device does not end the session"] = len(razer_colors(rig.m)) > len(razer_colors(rig.m, "headset")) > 0 and all(m == "PUT" for m, _, _ in rig.m.razer)
        rig.m.razer_result = {d: 1168 for d in ("keyboard", "mouse", "mousepad", "headset", "keypad", "chromalink")}
        failed = rig.stream(4, GREEN, cond=lambda: any(m == "DELETE" for m, _, _ in rig.m.razer))
        rig.m.razer_result = {}
        rig.m.razer.clear()
        good["refused colors open a new Razer session"] = failed and rig.stream(3, RED, cond=lambda: rig.st.razer.connected and razer_colors(rig.m))
        rig.m.gg_delay = 0.4
        rig.m.razer.clear(), rig.m.gg.clear()
        for i in range(40):
            rig.send([100 + i * 3, 0, 0])
            time.sleep(0.05)
        good["a slow program does not delay the others"] = len(razer_colors(rig.m)) > 2 * len(gg_events(rig.m)) > 0
        rig.m.gg_delay = 0.0
        rig.close()

    def release(rig: Rig) -> None:
        rig.st.handle_packet({"id": "a", "release": True, "ts": time.time() * 1000}, wait_hw=False)

    def openrazer() -> None:
        # OpenRazer: frames for devices with a matrix, stored colors for the others, one device or the whole daemon missing
        rig = Rig()
        d = rig.m.openrazer
        time.sleep(0.2)
        good["OpenRazer is not touched before the first color"] = d.opened == 0
        rig.stream(0.8, RED)
        good["OpenRazer missing: no error, still looked for"] = d.opened >= 2 and not d.log and not rig.st.openrazer.connected and rig.send()["state"] == "searching"
        rig.m.start("openrazer")
        pair = {"dual": True, "rightMain": BLUE}
        good["openrazer-daemon started later is found"] = rig.stream(4, RED, **pair, cond=lambda: d.frames(d.KEYBOARD) and d.statics(d.HEADSET) and len(d.statics(d.ESSENTIAL)) == 2)
        good["OpenRazer keyboard halves"] = d.frames(d.KEYBOARD)[-1] == [[RED] * 11 + [BLUE] * 11] * 6
        good["OpenRazer LED order"] = d.frames(d.MOUSE)[-1] == [[RED, BLUE, BLUE]]
        good["OpenRazer devices without a matrix"] = (d.statics(d.HEADSET) == [("fx", "static", tuple(RED))]
                                                     and d.statics(d.ESSENTIAL) == [("scroll", "static", tuple(RED)), ("logo", "static", tuple(BLUE))])
        good["OpenRazer effect sync is off meanwhile"] = d.sync is False
        good["OpenRazer names for local tools"] = d.KEYBOARD in rig.st.health()["devices"] and rig.st.backend_name == "openrazer"
        d.log.clear()
        rig.stream(0.6, RED, **pair)
        good["OpenRazer: an unchanged color is not sent again"] = not d.log
        for i in range(12):
            rig.send(RED, flash=1.0 if i % 6 < 3 else 0.0, bass=i / 12, **pair)
            time.sleep(0.05)
        good["OpenRazer: flashes only on devices with a matrix"] = len(d.frames(d.KEYBOARD)) > 2 and not d.statics(d.HEADSET) and not d.statics(d.ESSENTIAL)
        for i in range(8):   # a color that keeps changing is stored once, when it stays
            rig.send([10 + i * 20, 0, 0])
            time.sleep(0.05)
        good["OpenRazer: a moving color is stored once"] = rig.stream(3, GREEN, cond=lambda: d.statics(d.HEADSET)) and [v[2] for v in d.statics(d.HEADSET)] == [tuple(GREEN)]
        # One device does not answer, for example a wireless mouse that sleeps
        d.asleep.add(d.MOUSE)
        d.log.clear()
        for i in range(8):
            rig.send([20 + i * 20, 0, 0])
            time.sleep(0.05)
        good["a missing OpenRazer device does not stop the others"] = len(d.frames(d.KEYBOARD)) >= 3 and not d.frames(d.MOUSE) and rig.st.openrazer.connected
        d.asleep.clear()
        good["an OpenRazer device that is back gets colors"] = rig.stream(4, RED, cond=lambda: d.frames(d.MOUSE))
        d.devices["Mock Mat"] = ((1, 15), {"fx": ["wave", [0] * 9, 1, 1]})
        good["an OpenRazer device plugged in later is found"] = rig.stream(4, RED, cond=lambda: d.frames("Mock Mat"))
        del d.devices["Mock Mat"]
        # The daemon restarts. It has stored our color for the devices without a matrix, but what was there first counts
        rig.m.stop("openrazer"), d.log.clear()
        rig.stream(0.6, GREEN)
        good["openrazer-daemon ends: no error"] = not rig.st.openrazer.connected and "does not answer" in rig.st.openrazer.problem
        rig.m.start("openrazer")
        good["openrazer-daemon restarted is found"] = rig.stream(4, GREEN, cond=lambda: d.frames(d.KEYBOARD) and d.frames(d.MOUSE)) and d.sync is False
        release(rig)
        good["OpenRazer effects come back"] = until(lambda: d.effects() == d.before and d.sync is True) and {n for n, what, _ in d.log if what == "restore"} == {d.KEYBOARD, d.MOUSE}
        d.log.clear()
        good["OpenRazer after a release"] = rig.stream(4, RED, cond=lambda: d.sync is False and d.statics(d.HEADSET))
        time.sleep(0.1)
        rig.m.stop("openrazer"), rig.m.start("openrazer")   # ... and the bridge lets go right after a restart
        release(rig)
        good["OpenRazer effects come back after a restart"] = until(lambda: d.effects() == d.before)
        d.log.clear()
        rig.stream(4, RED, cond=lambda: d.sync is False and d.statics(d.HEADSET))
        rig.st.close()
        good["the end of the bridge hands OpenRazer back"] = d.effects() == d.before and d.sync is True
        rig.close()

        # OpenRGB drives the devices of all brands, so OpenRazer lets go when it starts
        rig = Rig("openrazer")
        d = rig.m.openrazer
        rig.stream(4, cond=lambda: d.statics(d.HEADSET))
        rig.m.start("orgb")
        good["OpenRGB takes over from OpenRazer"] = rig.stream(4, cond=lambda: d.effects() == d.before) and rig.st.backend_name == "openrgb"
        rig.close()

        # All devices are unplugged while the bridge sets their colors
        rig = Rig("openrazer")
        d = rig.m.openrazer
        rig.stream(4, cond=lambda: d.sync is False)
        d.devices.clear()
        good["OpenRazer without devices: no error"] = rig.stream(4, cond=lambda: not rig.st.openrazer.connected)
        rig.st.close()
        good["OpenRazer effect sync comes back without devices"] = d.sync is True
        rig.close()

        # Malformed answers and a library that cannot be loaded
        rig = Rig("openrazer")
        d = rig.m.openrazer
        for i, size in enumerate(((0, 0), (-1, 5), (1, 257), (99, 200))):
            d.devices[f"Bad{'x' * i}"] = (size, {})
        d.devices["\x1b[2JOdd"] = (None, {"fx": ["no-such-effect", [300, 1], "?", None]})
        good["odd OpenRazer devices are left out"] = (rig.stream(4, cond=lambda: d.frames(d.KEYBOARD) and d.statics(d.HEADSET)) and not d.statics("\x1b[2JOdd")
                                                     and not [n for n, _, _ in d.log if n.startswith("Bad")] and all(n.isprintable() for n in rig.st.health()["devices"]))
        rig.close()
        for answer, text in ((lambda: argparse.Namespace(devices=None), "does not answer"), (lambda: argparse.Namespace(devices=[None, 1, "x"]), "no device")):
            backend = br.OpenRazerBackend()
            backend._open = answer
            good[f"OpenRazer answer without devices ({text})"] = not backend.update(tuple(RED), tuple(RED), {}) and text in backend.problem
            backend.close()
        def refuse(*a):
            raise NotImplementedError
        for wave in (refuse, lambda *a: False):   # openrazer 3.12 and before
            did: list = []
            br.OpenRazerBackend._write_effect(argparse.Namespace(wave=wave, spectrum=lambda: did.append("spectrum")), ("wave", [], 1, 1))
            good[f"OpenRazer effect that cannot be set again ({wave.__name__})"] = did == ["spectrum"]
        backend, tries = br.OpenRazerBackend(), []

        def broken():
            tries.append(1)
            raise ImportError("No module named 'dbus'")
        backend._open, backend.RETRY_S = broken, 0.0
        good["a broken OpenRazer library is loaded once"] = not any(backend.update(tuple(RED), tuple(RED), {}) for _ in range(3)) and tries == [1] and "library" in backend.problem

    def hyperion() -> None:
        # Hyperion and HyperHDR: a color, or an image for two eyes; the source ends on release, or by itself
        rig = Rig(hyperion=True)
        m = rig.m
        rig.stream(6, RED, cond=lambda: rig.st.hyperion.problem)   # Windows takes a while to refuse a connection
        good["Hyperion missing: no error"] = rig.send()["state"] == "searching" and "Hyperion does not answer" in " ".join(rig.st.health()["problems"])
        m.start("hyperion")
        good["Hyperion started later is found"] = rig.stream(4, RED, cond=lambda: m.hyperion and m.hyperion[-1].get("color") == RED) and until(lambda: rig.st.hyperion.connected)
        one = m.hyperion[-1]
        good["Hyperion color"] = one["command"] == "color" and one["color"] == RED and one["duration"] > 5000 and 4 <= len(one["origin"]) <= 20 and one["priority"] == 60
        good["Hyperion token"] = m.auth["hyperion"] == f"token {m.TOKEN}" and m.TOKEN not in json.dumps(rig.st.health())
        m.hyperion.clear()
        rig.stream(0.5, RED)
        good["Hyperion: an unchanged color is not sent again"] = not m.hyperion
        rig.stream(3, RED, dual=True, rightMain=BLUE, cond=lambda: m.hyperion)
        two = m.hyperion[-1]
        picture = Image.open(io.BytesIO(base64.b64decode(two["imagedata"])))
        picture.load()
        good["Hyperion image for two eyes"] = (two["command"], two["format"], picture.mode) == ("image", "auto", "RGB") and all(
            picture.getpixel((x, y)) == tuple(RED if x < picture.width // 2 else BLUE) for x in range(picture.width) for y in range(picture.height))
        m.stop("hyperion")
        rig.stream(3, GREEN, cond=lambda: not rig.st.hyperion.connected)
        m.hyperion.clear(), m.start("hyperion")
        good["Hyperion restarted is found"] = rig.stream(4, GREEN, cond=lambda: m.hyperion)
        release(rig)
        good["release message: Hyperion"] = until(lambda: last(m.hyperion) == {"command": "clear", "priority": 60})
        m.hyperion.clear(), m.start("orgb")
        good["Hyperion next to OpenRGB, after a release"] = rig.stream(4, RED, cond=lambda: m.hyperion and rig.st.backend_name == "openrgb + hyperion")
        for reply in ((200, b"<html>"), (200, []), (200, {"success": "yes"}), (200, {"success": False, "error": "No Authorization"}), (500, {})):
            m.bad["hyperion"] = reply
            failed = rig.stream(3, [len(str(reply)), 0, 0], cond=lambda: not rig.st.hyperion.connected and rig.st.hyperion.problem)
            told = rig.st.hyperion.problem
            m.bad.clear()
            good[f"Hyperion answers {reply}"] = failed and (("token" in told) == ("Authorization" in str(reply))) and rig.stream(3, GREEN, cond=lambda: rig.st.hyperion.connected)
        m.hyperion.clear()
        rig.st.close()
        good["the end of the bridge clears Hyperion"] = last(m.hyperion) == {"command": "clear", "priority": 60}
        rig.close()

    def home_assistant() -> None:
        # Home Assistant: the state of the lamps is read first and applied again; steady colors only, not too often
        rig = Rig(ha="light.desk,light.none,light.shelf")
        m = rig.m
        lamps = lambda: {k: (v["state"], {a: b for a, b in v["attributes"].items() if a in br.HomeAssistantBackend.KEPT and b is not None}) for k, v in m.lamps.items()}
        before = lamps()
        rig.stream(6, RED, cond=lambda: rig.st.homeassistant.problem)
        good["Home Assistant missing: no error"] = rig.send()["state"] == "searching" and "Home Assistant does not answer" in " ".join(rig.st.health()["problems"])
        m.start("ha")
        pair = {"dual": True, "rightMain": [0, 0, 100]}
        colors = lambda: {k: (v["state"], v["attributes"].get("brightness"), v["attributes"].get("rgb_color")) for k, v in m.lamps.items()}
        good["Home Assistant started later is found"] = rig.stream(4, RED, **pair, cond=lambda: len(m.ha) >= 2)
        # Three lamps are given and the second one does not exist: the first two are the left half
        good["Home Assistant lamps left and right"] = rig.stream(4, RED, **pair, cond=lambda: colors() == {
            "light.desk": ("on", 200, [255, 0, 0]), "light.shelf": ("on", 100, [0, 0, 255])})
        m.ha.clear()
        for i in range(20):
            rig.send(RED, flash=1.0 if i % 6 < 3 else 0.0, **pair)
            time.sleep(0.03)
        good["Home Assistant: no flashes"] = not m.ha
        for i in range(30):
            rig.send([20 + i * 5, 0, 0], **pair)
            time.sleep(0.03)
        good["Home Assistant: not too many calls"] = 2 <= len(m.ha) <= 8 and all(b["entity_id"] == ["light.desk"] for _, b in m.ha)
        m.stop("ha")
        rig.stream(3, GREEN, cond=lambda: not rig.st.homeassistant.connected)
        m.start("ha")
        good["Home Assistant restarted is found"] = rig.stream(4, GREEN, cond=lambda: colors()["light.desk"] == ("on", 200, [0, 255, 0]))
        release(rig)
        good["release message: Home Assistant"] = until(lambda: lamps() == before) and m.ha[-1][0] == "/api/services/scene/apply"
        good["Home Assistant after a release"] = rig.stream(4, RED, cond=lambda: colors()["light.desk"] == ("on", 200, [255, 0, 0]))
        for reply in ((200, b"<html>"), (200, []), (200, {"state": "on"}), (200, {"state": 5, "attributes": {}}), (500, {"message": "x"})):
            m.bad["ha"] = reply
            failed = rig.stream(3, BLUE, cond=lambda: not rig.st.homeassistant.connected) if reply[0] != 200 else not br.HomeAssistantBackend(
                f"http://127.0.0.1:{m.ports['ha']}", m.TOKEN, ["light.desk"]).update(tuple(RED), tuple(RED), {})
            m.bad.clear()
            good[f"Home Assistant answers {reply}"] = failed and rig.stream(3, RED, cond=lambda: rig.st.homeassistant.connected)
        rig.st.close()
        good["the end of the bridge hands the lamps back"] = lamps() == before
        rig.close()
        rig = Rig("ha", ha="light.desk", token="another-token-1")
        good["Home Assistant refuses a token"] = (rig.stream(3, RED, cond=lambda: rig.st.homeassistant.problem) and "refuses the token" in rig.st.homeassistant.problem
                                                 and not rig.m.ha and "another-token-1" not in json.dumps(rig.st.health()))
        rig.close()

    def trouble() -> None:
        # A lamp that is slower than our time limit: one call per lamp and color, and the other half is not left out
        calls: list[str] = []
        ha = br.HomeAssistantBackend("http://127.0.0.1:1", RgbMocks.TOKEN, ["light.desk", "light.shelf"])

        def call(path, obj=None, timeout=1.0):
            if obj is None:
                return b'{"state": "off", "attributes": {}}'
            calls.append(obj.get("entity_id", ["scene"])[0])
            if fails:
                raise fails.pop()
            if calls[-1] == "light.desk":
                raise TimeoutError
            return b"[]"
        fails: list[Exception] = []
        ha._call, ha.GAP_S = call, 0.0
        for _ in range(4):
            ha.update(tuple(RED), tuple(BLUE), {"main": RED, "rightMain": BLUE, "dual": True})
        good["a slow lamp gets one call"] = calls == ["light.desk", "light.shelf"] and ha.connected
        # The state of the lamps is not forgotten when giving it back fails
        fails += [ConnectionError(), ConnectionError()]
        ha.hand_back()
        ha.update(tuple(GREEN), tuple(GREEN), {"main": GREEN})
        calls.clear()
        good["a failed hand-back is made up for"] = ha._saved["light.desk"]["state"] == "off" and (ha.hand_back(), calls, ha._saved)[1:] == (["scene"], {})
        # /health answers while OpenRGB is busy
        rig = Rig()
        with rig.st.openrgb._lock:
            asked = threading.Thread(target=rig.st.health, daemon=True)
            asked.start(); asked.join(2.0)
            good["/health does not wait for OpenRGB"] = not asked.is_alive()
        rig.close()
        # OpenRGB finds devices while the bridge reads them: the list is read again from the start
        orgb = br.OpenRGBBackend()
        answers = [(40, struct.pack("<I", 3)), (0, struct.pack("<I", 2)), (1, b"one"), (100, b""), (1, b"two"), (0, struct.pack("<I", 2)), (1, b"new one"), (1, b"new two")]
        orgb._send_pkt = lambda *a: None
        orgb._recv_pkt = lambda: (0, *answers.pop(0))
        orgb._parse_controller = lambda idx, data: {"index": idx, "name": data.decode(), "leds": 1}
        server = socket.create_server(("127.0.0.1", 0))
        try:
            orgb.port = server.getsockname()[1]
            good["OpenRGB list changes during the start"] = orgb.connect() and orgb.device_names() == ["new one", "new two"]
        finally:
            orgb._drop(); server.close()

    def colors() -> None:
        # Flashes, brightness and the colors of a sleeping pair
        lum = lambda c: sum(w * ((v / 255 / 12.92) if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4) for w, v in zip((0.2126, 0.7152, 0.0722), c))
        most = 0
        for name, period in (("flash", 2), ("lightning", 2), ("bass", 4), ("flash", 3)):
            lim, low, up, rises = br.FlashLimiter(), 9.0, False, []
            for k in range(120):
                on = (k % period) < period / 2
                c, _ = br.compute_frame_colors({"main": [120, 0, 0], "hot": [255, 220, 200], name: 1.0 if on else 0.0}, 1.0, lim, k / 12)
                v = lum(c)
                if up and v < low:
                    up = False
                    low = v
                low = min(low, v) if not up else low
                if not up and v > low + 0.1:
                    rises.append(k / 12)
                    up, low = True, v - 0.05
            most = max(most, max(sum(1 for r in rises if s <= r < s + 1) for s in rises) if rises else 0)
        good["at most three flashes per second"] = 1 <= most <= 3
        one, _ = br.compute_frame_colors({"main": [120, 0, 0], "hot": [255, 220, 200], "flash": 1.0}, 1.0, br.FlashLimiter(), 0.0)
        good["a single flash keeps its strength"] = one[1] > 100
        half, _ = br.compute_frame_colors({"main": [200, 100, 0], "level": 0.5}, 1.0)
        odd = [br.compute_frame_colors({"main": [200, 100, 0], "level": v}, 1.0)[0] for v in ("x", None, float("nan"), 7, True)]
        good["brightness from the wallpaper"] = half == (100, 50, 0) and all(c == (200, 100, 0) for c in odd)
        dim = br.compute_frame_colors({"main": RED, "deep": [100, 0, 0], "dual": True, "rightMain": BLUE, "rightDeep": [0, 0, 100], "asleep": True}, 1.0)
        good["a sleeping pair keeps two colors"] = dim[0][0] > 0 and dim[0][2] == 0 and dim[1][2] > 0 and dim[1][0] == 0

    def page() -> None:
        # What the page is told, the exact Origin in the answer, and the stop request
        rig = Rig()
        quits: list = []
        srv = br.ReusableTCPServer(("127.0.0.1", 0), br.make_handler(rig.st, on_quit=lambda: quits.append(1)))
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

        def call(path: str, origin: str | None, body: dict) -> tuple[int, dict, str | None]:
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=json.dumps(body).encode("utf-8"), method="POST",
                                         headers={"Content-Type": "text/plain", **({"Origin": origin} if origin else {})})
            try:
                with urllib.request.urlopen(req, timeout=5) as res:
                    return res.status, json.loads(res.read()), res.headers.get("Access-Control-Allow-Origin")
            except urllib.error.HTTPError as exc:
                return exc.code, {}, exc.headers.get("Access-Control-Allow-Origin")

        pkt = lambda: {"id": "a", "main": RED, "ts": time.time() * 1000}
        good["the exact Origin comes back"] = all(call("/rgb", o, pkt())[2] == o for o in ("file://", "null", "https://AbC.localhost", "http://127.0.0.1:8080"))
        status, reply, _ = call("/rgb", "null", pkt())
        good["the page is told: searching"] = status == 200 and set(reply) == {"ok", "stale", "state"} and reply["state"] == "searching"
        rig.m.start("gg")
        rig.stream(4, cond=lambda: gg_events(rig.m))
        good["the page is told: connected, other"] = (until(lambda: call("/rgb", "null", pkt())[1].get("state") == "connected")
                                                     and call("/rgb", "null", {**pkt(), "id": "b"})[1]["state"] == "other")
        good["pages cannot stop the bridge"] = call("/quit", "null", {})[0] == 403 and call("/quit", "http://127.0.0.1:8080", {})[0] == 403 and not quits
        good["a local tool can stop the bridge"] = call("/quit", None, {})[0] == 200 and until(lambda: quits == [1], 2)
        # A wallpaper that closes while the bridge answers is no error (no traceback in the console)
        slow, errors = rig.st.handle_packet, io.StringIO()
        rig.st.handle_packet = lambda p, wait_hw=True: (time.sleep(0.25), slow(p, wait_hw))[1]
        gone = socket.create_connection(srv.server_address)
        body = json.dumps(pkt()).encode("utf-8")
        with contextlib.redirect_stderr(errors):
            gone.sendall(b"POST /rgb HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: null\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            time.sleep(0.1)
            gone.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))
            gone.close()   # sends a reset
            time.sleep(0.6)
        good["a closed connection is no error"] = "dojutsu_rgb_bridge" not in errors.getvalue()
        srv.shutdown()
        srv.server_close()
        rig.close()

        # Start with Windows: full paths in quotes, the windowless Python, other options kept
        cmd = br.autostart_command(r"C:\My Apps\py\python.exe", r"C:\My Apps\dojutsu_rgb_bridge.py", ["--backend", "auto", "--preview", "--autostart", "on", "--wled", "http://192.168.1.50"], lambda p: True)
        good["autostart command"] = os.name != "nt" or cmd == r'"C:\My Apps\py\pythonw.exe" "C:\My Apps\dojutsu_rgb_bridge.py" --quiet --backend auto --wled http://192.168.1.50'
        cmd = br.autostart_command("python", "bridge.py", ["--ha-token-file", "a.txt", "--hyperion-token-file=b.txt"], lambda p: False)
        good["autostart: full paths of token files"] = os.path.abspath("a.txt") in cmd and "--hyperion-token-file=" + os.path.abspath("b.txt") in cmd
        script = (RGB_DIR / "start-rgb-bridge.sh").read_bytes()
        good["the start file for Linux"] = script.startswith(b"#!/bin/sh\n") and b"\r" not in script and b"dojutsu_rgb_bridge.py" in script

        # The real program: a second start says so and ends, --stop ends the first one
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = str(probe.getsockname()[1])
        run = lambda *a: subprocess.run([sys.executable, str(RGB_DIR / "dojutsu_rgb_bridge.py"), "--port", port, *a], capture_output=True, text=True, timeout=20)
        first = subprocess.Popen([sys.executable, str(RGB_DIR / "dojutsu_rgb_bridge.py"), "--port", port, "--backend", "preview", "--quiet"])
        try:
            until(lambda: br.running_bridge(int(port)), 10)
            again, silent, stop = run("--backend", "preview"), run("--backend", "preview", "--quiet"), run("--stop")
            good["a second start"] = again.returncode == 1 and "already running" in again.stdout and silent.returncode == 0
            good["--stop ends a running bridge"] = stop.returncode == 0 and "stopped" in stop.stdout and first.wait(10) == 0
        finally:
            if first.poll() is None:
                first.kill()

    groups = (late_start, soon_again, openrgb_later, hand_back, razer, razer_service_off, openrazer, hyperion, home_assistant, trouble, colors, page)
    with concurrent.futures.ThreadPoolExecutor(len(groups)) as pool:
        for done in [pool.submit(g) for g in groups]:
            done.result()
    assert all(good.values()), f"RGB bridge: {[k for k, v in good.items() if not v]}"
    return [f"RGB BRIDGE OK: {len(good)} checks with stand-ins | late start of every program | two wallpapers | lights handed back | Razer halves and errors | OpenRazer, Hyperion and Home Assistant: missing, late, restarted, malformed, handed back | flash limit | page status | stop and autostart"]


def start_mock_openrgb_and_bridge():
    """Spin up an in-process mock OpenRGB TCP server (4-LED keyboard) + live dojutsu_rgb_bridge."""
    bridge_path = RGB_DIR / "dojutsu_rgb_bridge.py"
    spec = importlib.util.spec_from_file_location("dojutsu_rgb_bridge", bridge_path)
    assert spec is not None and spec.loader is not None, f"Failed to load {bridge_path}"
    bridge_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge_mod)

    received_led_frames: list[list[tuple[int, int, int]]] = []
    frames_lock = threading.Lock()
    srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv_sock.bind(("127.0.0.1", 0))
    orgb_port = srv_sock.getsockname()[1]
    srv_sock.listen(4)
    stop_flag = threading.Event()

    def build_mock_controller_data() -> bytes:
        def pack_str(s: str) -> bytes:
            b = s.encode("utf-8") + b"\x00"
            return struct.pack("<H", len(b)) + b

        body = bytearray()
        body += struct.pack("<i", 5)  # DEVICE_TYPE_KEYBOARD
        body += pack_str("Mock Dojutsu RGB Keyboard")
        body += pack_str("Dojutsu")  # vendor (proto v1+)
        body += pack_str("Test Keyboard")  # desc
        body += pack_str("1.0")  # version
        body += pack_str("0001")  # serial
        body += pack_str("USB")  # location
        body += struct.pack("<Hi", 0, 0)  # 0 modes, active_mode=0
        body += struct.pack("<H", 0)  # 0 zones
        body += struct.pack("<H", 4)  # 4 LEDs (left 2 + right 2)
        return struct.pack("<I", len(body) + 4) + bytes(body)

    def orgb_loop():
        srv_sock.settimeout(0.2)
        while not stop_flag.is_set():
            try:
                conn, _ = srv_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(0.5)

            def recv_n(n: int) -> bytes | None:
                buf = bytearray()
                while len(buf) < n:
                    if stop_flag.is_set():
                        return None
                    try:
                        chunk = conn.recv(n - len(buf))
                    except socket.timeout:
                        continue   # a real OpenRGB server keeps an idle connection open
                    if not chunk:
                        return None
                    buf.extend(chunk)
                return bytes(buf)

            try:
                while not stop_flag.is_set():   # `break` waits for the next connection: the bridge closes this one when it hands the lights back
                    hdr = recv_n(16)
                    if hdr is None:
                        break
                    magic, dev_idx, pkt_id, length = struct.unpack("<4sIII", hdr)
                    if magic != b"ORGB":
                        break
                    data = recv_n(length)
                    if data is None:
                        break
                    if pkt_id == 40:  # protocol version
                        conn.sendall(struct.pack("<4sIIII", b"ORGB", 0, 40, 4, 3))
                    elif pkt_id == 0:  # controller count
                        conn.sendall(struct.pack("<4sIIII", b"ORGB", 0, 0, 4, 1))
                    elif pkt_id == 1:  # controller data
                        cdata = build_mock_controller_data()
                        conn.sendall(struct.pack("<4sIII", b"ORGB", dev_idx, 1, len(cdata)) + cdata)
                    elif pkt_id == 1050 and len(data) >= 6:  # UPDATE_LEDS
                        _, n_leds = struct.unpack_from("<IH", data, 0)
                        leds = []
                        for i in range(n_leds):
                            r, g, b, _ = struct.unpack_from("<BBBB", data, 6 + i * 4)
                            leds.append((r, g, b))
                        with frames_lock:
                            received_led_frames.append(leds)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass

    orgb_thread = threading.Thread(target=orgb_loop, daemon=True)
    orgb_thread.start()

    ns = argparse.Namespace(
        port=0, backend="openrgb", openrgb_host="127.0.0.1", openrgb_port=orgb_port,
        wled="", hyperion="", home_assistant="", brightness=1.0, preview=False, quiet=True,
    )
    bstate = bridge_mod.RGBBridgeState(ns)
    bhttpd = bridge_mod.ReusableTCPServer(("127.0.0.1", 0), bridge_mod.make_handler(bstate))
    bport = bhttpd.server_address[1]
    bthread = threading.Thread(target=bhttpd.serve_forever, daemon=True)
    bthread.start()

    def cleanup():
        stop_flag.set()
        bhttpd.shutdown()
        bhttpd.server_close()
        bstate.close()
        try:
            srv_sock.close()
        except Exception:
            pass

    return f"http://127.0.0.1:{bport}/rgb", bstate, received_led_frames, frames_lock, cleanup


def check_lively_notes(browser, url: str) -> str:
    """The notes of the Studio inside Lively show only while they apply. The page cannot read Lively's settings: storage
    that is still there at a later start proves that Disk cache is on, and only the Reactive edition has the options for
    sound and CPU / GPU load in Lively's own panel."""
    errors: list[str] = []

    def start(ctx, reactive=False, page=None):
        """A start of the player (a new page) or a reload of the same one; Lively then sends its saved values"""
        pg = page or ctx.new_page()
        if page:
            pg.reload(wait_until="domcontentloaded")
        else:
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(url, wait_until="domcontentloaded")
        pg.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
        pg.evaluate("""(reactive) => { const send = window.livelyPropertyListener; send('glow', 65); send('clickOn', true); if(reactive){ send('audioReactive', false); send('systemStress', false); }
          window.DOJUTSU.openConfig(true); window.tick = (id) => document.getElementById(id).click();
          window.note = () => { const n = document.getElementById('host-note'); return n.hidden ? '' : [['Disk cache', 'disk'], ['System audio', 'audio'], ['CPU/GPU', 'load']].filter(x => n.textContent.includes(x[0])).map(x => x[1]).join(); };
          window.shut = () => document.querySelector('#host-note .host-note-x').click(); }""", reactive)
        return pg

    # Disk cache off, or the very first start: a note after the first change made in the Studio, also after a reload
    ctx = browser.new_context(viewport={"width": 1100, "height": 720})
    pg = start(ctx)
    # A search is no change: the note would move the panel under the click that leaves the field
    pg.click("#lib-search"); pg.keyboard.type("sa"); pg.click("#p-down")
    assert pg.evaluate("() => note()") == "", "The Disk cache note appears after a search in the eye library"
    got = pg.evaluate("() => { const out = [note()]; tick('chk-auto'); out.push(note()); shut(); out.push(note()); tick('chk-auto'); out.push(note()); return out; }")
    assert got == ["", "disk", "", ""], f"Disk cache note at a first start [before a change, after it, closed, after another change]: {got}"
    pg.wait_for_timeout(500 * SLOW)
    pg = start(ctx, page=pg)
    got = pg.evaluate("() => { tick('chk-auto'); return note(); }")
    assert got == "disk", f"A reload is no proof that Disk cache is on: {got}"
    pg.wait_for_timeout(500 * SLOW)
    pg.close()
    # A later start with the same storage: Disk cache is on. No note any more, also after a reset of the Studio
    pg = start(ctx)
    got = pg.evaluate("() => { tick('chk-auto'); const out = [note()]; window.DOJUTSU.resetDefaults(); return out; }")
    pg.close()
    pg = start(ctx)
    got.append(pg.evaluate("() => { tick('chk-auto'); return note(); }"))
    assert got == ["", ""], f"Disk cache note although it is on [next start, after a reset]: {got}"
    # Standard edition: the options for sound and load explain at once what is missing. Closing one note keeps the other,
    # also at the next start, until the option is switched on again
    got = pg.evaluate("""() => { const out = []; tick('chk-audio'); out.push(note()); shut(); out.push(note()); tick('chk-sys'); out.push(note()); tick('chk-sys'); out.push(note()); tick('chk-sys'); return out; }""")
    assert got == ["audio", "", "load", ""], f"Notes of the standard edition: {got}"
    pg.wait_for_timeout(500 * SLOW)
    pg.close()
    pg = start(ctx)
    got = pg.evaluate("() => { const out = [note()]; tick('chk-audio'); tick('chk-audio'); out.push(note()); return out; }")
    assert got == ["load", "audio,load"], f"A closed note at the next start [kept closed, option switched on again]: {got}"
    ctx.close()
    # Reactive edition: no note, however late the first reading arrives
    ctx = browser.new_context(viewport={"width": 1100, "height": 720})
    pg = start(ctx, reactive=True)
    pg.wait_for_function("() => performance.now() > 4200", timeout=15000 * SLOW)
    got = pg.evaluate("() => { tick('chk-audio'); tick('chk-sys'); return note(); }")
    assert got == "disk", f"The Reactive edition has sound and load: {got}"
    ctx.close()
    assert not errors, f"Lively notes: {errors}"
    return "LIVELY NOTES OK: Disk cache until storage has survived a start, not after a reset | missing sound and load only in the standard edition | closed one by one"


def check_rename_fix_mark(browser, url: str) -> str:
    """lively-rename-fix separates the input of the wallpaper from the desktop and joins it while the title of the page asks
    for the keyboard: only as long as a text field of the Studio is in use, so icons can be renamed while the Studio is open.
    Lively shows the title of the page as the title of that window."""
    fix = (ROOT / "lively-rename-fix" / "LivelyRenameFix.cs").read_text(encoding="utf-8")
    mark = re.search(r'const string KeysMark = "([^"]+)", DragMark = "([^"]+)"', fix)
    assert mark, "LivelyRenameFix.cs: KeysMark or DragMark not found"
    for host, call in (("Lively", "window.livelyPropertyListener('glow', 65)"),
                       ("Wallpaper Engine", "window.wallpaperPropertyListener.applyUserProperties({glow: {value: 65}})"), ("a browser", "0")):
        ctx = browser.new_context(viewport={"width": 1100, "height": 720})
        pg = ctx.new_page()
        pg.goto(f"{url}?manual=1", wait_until="domcontentloaded")
        pg.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
        plain = pg.evaluate(f"() => {{ {call}; window.DOJUTSU.openConfig(true); return document.title; }}")
        assert plain and mark[1] not in plain, f"{host}: the open Studio alone asks for the keyboard: {plain}"
        # [what happens, the request it must leave in the title]; focused: what the browser says about the keyboard
        got = pg.evaluate("""async () => { const wait = (ms) => new Promise(r => setTimeout(r, ms)), id = (x) => document.getElementById(x), out = {};
          let focused = true; document.hasFocus = () => focused;
          const press = (el) => { if(el.focus) el.focus(); for(const t of ['pointerdown', 'pointerup']) el.dispatchEvent(new PointerEvent(t, {bubbles: true})); };
          const titles = []; new MutationObserver(() => titles.push(document.title)).observe(document.querySelector('title'), {childList: true});
          const step = async (name, ms, act) => { act(); await wait(ms); out[name] = document.title; };
          await step('check box', 600, () => press(id('chk-auto')));
          await step('field', 600, () => press(id('lib-search')));
          await step('field again', 600, () => press(id('lib-search')));
          await step('another control', 50, () => press(id('p-down')));
          await step('field, third time', 600, () => press(id('lib-search')));
          await step('the desktop or another program', 50, () => { focused = false; dispatchEvent(new Event('blur')); });
          titles.length = 0;
          await step('no keyboard given', 1400, () => press(id('lib-search')));
          out.requests = titles.filter(t => /\\d\\]$/.test(t)).length; focused = true;
          await step('field, last time', 600, () => press(id('lib-search')));
          await step('Studio closed', 50, () => window.DOJUTSU.openConfig(false));
          return out; }""")
        # A drag in the Studio is reported after 8 px and once more, until the button is released; one beside it is not
        drag = pg.evaluate("""async () => { const wait = (ms) => new Promise(r => setTimeout(r, ms)), out = [];
          const fire = (el, type, x) => el.dispatchEvent(new PointerEvent(type, {bubbles: true, clientX: x, clientY: 300, buttons: 1}));
          window.DOJUTSU.openConfig(true); const see = () => out.push(document.title);
          const slider = document.getElementById('rng-glow'), scene = document.getElementById('c');
          fire(slider, 'pointerdown', 900); fire(slider, 'pointermove', 905); see();
          fire(slider, 'pointermove', 910); see(); await wait(300); see(); fire(slider, 'pointerup', 910); see();
          fire(slider, 'pointermove', 950); see();
          fire(scene, 'pointerdown', 100); fire(scene, 'pointermove', 200); see(); fire(scene, 'pointerup', 200);
          return out; }""")
        if host == "Lively":
            seen = [t.removeprefix(f"{plain} {mark[2]}") for t in drag[1:3]]
            assert all(re.fullmatch(r"\d\]", n) for n in seen) and seen[0] != seen[1], f"A drag in the Studio needs two different marks: {drag}"
            del drag[1:3]
        assert set(drag) == {plain}, f"{host}: title before, after and beside a drag in the Studio: {drag}"
        # Every other way into a text field, with a real mouse: a button that puts the cursor there, and a selection that is
        # dragged out of the field. A click on the picture gives the keyboard back.
        ways = []
        def title_after(act, ms=300):
            act(); pg.wait_for_timeout(ms); ways.append(pg.title())
        def drag_out():
            box = pg.locator("#lib-search").bounding_box()
            pg.mouse.move(box["x"] + 60, box["y"] + 8); pg.mouse.down(); pg.mouse.move(box["x"] + 20, box["y"] + 60, steps=4); pg.mouse.up()
        pg.evaluate("() => { const f = document.getElementById('lib-search'); f.value = 'sa'; f.dispatchEvent(new Event('input')); f.blur(); document.querySelector('.p-body').scrollTop = 0; }")
        title_after(lambda: pg.click("#btn-search-clear"))
        title_after(lambda: pg.mouse.click(200, 400))
        title_after(drag_out)
        title_after(lambda: pg.mouse.click(200, 400))
        pg.evaluate("() => { [...document.querySelectorAll('.p-tab')].find(b => b.textContent === 'LOOK').click(); document.getElementById('scene-name').value = ''; }")
        title_after(lambda: pg.click("#btn-save-scene"))
        title_after(lambda: pg.mouse.click(200, 400))
        wanted = [host == "Lively" and n % 2 == 0 for n in range(6)]
        assert [mark[1] in t for t in ways] == wanted and all(t == plain for t, w in zip(ways, wanted) if not w), f"{host}: title after [search cleared, picture, selection dragged out, picture, scene without a name, picture]: {ways}"
        asked = [k for k, v in got.items() if k != "requests" and v != plain]
        if host == "Lively":
            numbers = [got[k].removeprefix(f"{plain} {mark[1]}") for k in ("field", "field again", "field, third time", "field, last time")]
            assert asked == ["field", "field again", "field, third time", "field, last time"] and got["requests"] == 2, f"Requests for the keyboard: {got}"
            assert all(re.fullmatch(r"\d\]", n) for n in numbers) and numbers[0] != numbers[1], f"Every request needs another number: {got}"
        else:
            assert not asked and got["requests"] == 0, f"{host}: the title changes: {got}"
        ctx.close()
    return "RENAME FIX MARK OK: the title asks for the keyboard only while a text field of the Studio is in use, and reports a drag in the Studio, only in Lively"


def check_kanji(browser, url: str) -> str:
    """The Japanese name above the title and at the edge: in the picture, beside the eye, and for two eyes at both edges."""
    look = """() => { const box = (id) => { const e = document.getElementById(id), r = e.getBoundingClientRect(); return e.textContent && r.width ? [e.textContent, Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)] : null; };
      return {above: box('hk'), left: box('kj-l'), right: box('kj-r'), title: box('ht')}; }"""
    for w, h in ((1280, 720), (1920, 1080), (1024, 768), (2560, 1080), (412, 732)):
        ctx = browser.new_context(viewport={"width": w, "height": h})
        pg = ctx.new_page()
        pg.goto(f"{url}?kanji=right&eye=itachi-ms", wait_until="domcontentloaded")
        pg.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
        edge = w / 2 + 0.98 * min(h * (0.46 if w >= h else 0.3), w * 0.47 / 0.98)   # right corner of the eye
        for eye, name in (("itachi-ms", "万華鏡写輪眼"), ("madara-ems", "永遠の万華鏡写輪眼"), ("ulquiorra", "刀剣解放第二階層"), ("gojo-six-eyes", "六眼"), ("kogan", None)):
            pg.evaluate("(id) => window.DOJUTSU.setEye(id, true)", eye)
            got = pg.evaluate(look)
            at = got["above"] if w < h else got["right"]
            assert (at[0] if at else None) == name and not got["left"] and not (got["right"] if w < h else got["above"]), f"Japanese name {w}x{h} {eye}: {got}"
            if name:
                assert at[1] >= 0 and at[2] >= 0 and at[3] <= w and at[4] <= h, f"Japanese name leaves the screen, {w}x{h} {eye}: {got}"
                assert at[4] <= got["title"][2] if w < h else at[1] >= edge, f"Japanese name covers the {'title' if w < h else 'eye'}, {w}x{h} {eye}: {got} ({edge:.0f})"
        if w >= h:
            pg.evaluate("() => { const D = window.DOJUTSU; D.setEye('sasuke-ems', true); D.applyConfig({dualEye: true, secondEye: 'sasuke-rinnegan', showHud: false}); }")
            two = pg.evaluate(look)
            assert two["left"][0] == "永遠の万華鏡写輪眼" and two["right"][0] == "輪廻眼" and two["left"][1] >= 0 and two["right"][3] <= w, f"Japanese names of two eyes: {two}"
            mid = h / 2 + 0.09 * h   # the corners of the two eyes lie in the middle of the height
            assert all(two[s][2] > mid and two[s][4] <= h - 40 for s in ("left", "right")), f"Japanese names cover the corners of the two eyes, {w}x{h}: {two}"
            pg.evaluate("() => window.DOJUTSU.applyConfig({showHud: true, hudPos: 'bottom-left'})")
            high = pg.evaluate(look)
            assert all(0 < high[s][2] and high[s][4] < h / 2 - 0.09 * h for s in ("left", "right")), f"Japanese names beside a title in a lower corner, {w}x{h}: {high}"
            pg.evaluate("() => { const D = window.DOJUTSU; D.applyConfig({dualEye: false, showHud: true, hudPos: 'top-center'}); D.prop('titleKanji', 1); }")
            above = pg.evaluate(look)
            assert above["above"] and above["above"][4] <= above["title"][2] and not above["right"], f"Japanese name above the title: {above}"
            # The left edge mirrors the right one; the largest size still leaves the eye free and stays on the screen
            pg.evaluate("() => { const D = window.DOJUTSU; D.prop('titleKanji', 3); D.prop('kanjiSize', 180); D.setEye('madara-ems', true); }")
            left = pg.evaluate(look)["left"]
            assert left and left[1] >= 0 and left[3] <= w - edge and left[2] >= 0 and left[4] <= h, f"Japanese name at the left edge, {w}x{h}: {left}"
            # Every line of the title on its own, its size, and the clock right under whatever is left of it
            lines = pg.evaluate("""() => { const D = window.DOJUTSU, seen = () => ['hk', 'ht', 'hs', 'hd'].filter(id => document.getElementById(id).getClientRects().length).join(), out = {}, box = (id) => document.getElementById(id).getBoundingClientRect();
              D.prop('titleKanji', 1); D.prop('kanjiSize', 100); D.applyConfig({showClock: true, clockPos: 'top-center'}); out.all = seen(); out.gap = [Math.round(box('clock').top - box('hud').bottom)];
              for(const k of ['titleName', 'titleSub', 'titleCount']){ D.prop(k, false); out[k] = seen(); out.gap.push(Math.round(box('clock').top - box('hud').bottom)); D.prop(k, true); }
              const a = box('ht').height; D.prop('titleSize', 180); out.grown = box('ht').height / a; D.prop('titleSize', 100); D.applyConfig({showClock: false, clockPos: 'bottom-center'}); return out; }""")
            assert [lines[k] for k in ("all", "titleName", "titleSub", "titleCount")] == ["hk,ht,hs,hd", "hk,hs,hd", "hk,ht,hd", "hk,ht,hs"], f"Lines of the title: {lines}"
            assert len(set(lines["gap"])) == 1 and 20 <= lines["gap"][0] <= 60 and 1.6 < lines["grown"] < 2, f"Clock under the title, size of the title, {w}x{h}: {lines}"
            pg.evaluate("() => window.DOJUTSU.prop('titleKanji', 0)")
            assert pg.evaluate("() => [...document.querySelectorAll('#hk,.kanji')].every(e => !e.getClientRects().length)"), "Japanese name shows although it is off"
        ctx.close()
    return "JAPANESE NAMES OK: every eye but Kogan | beside the eye in five screen shapes | two eyes: below or above their corners | above the title on upright screens | right and left edge, every line of the title alone, sizes, the clock under it"


def check_own_texts(browser, url: str) -> str:
    """Character sets, pictures written with a text, own title texts and the clock, set as the Studio and the hosts do it."""
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1280, "height": 720})
    pg = ctx.new_page()
    pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    pg.goto(f"{url}?eye=three-tomoe", wait_until="domcontentloaded")
    pg.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
    sets = json.loads((STUDIO_DIR / "config.json").read_text(encoding="utf-8"))["_help"].get("charsets") or re.findall(r"'(\w+)'", re.search(r"const LIVELY_CHARSETS = \[(.*?)\]", (STUDIO_DIR / "index.html").read_text(encoding="utf-8")).group(1))
    light = {}
    for i, name in enumerate(sets):
        pg.evaluate("(i) => { const D = window.DOJUTSU; D.prop('charset', i); D.look(640, 360); Object.assign(D.state, {nextBlink: 1e9, blinkT: -1, blink: 0, nextMicroGlitch: 1e9}); }", i)   # a blink would make the picture dark
        pg.wait_for_timeout(350 * SLOW)
        assert pg.evaluate("() => window.DOJUTSU.cfg.charset") == name, f"Host list of character sets: entry {i} is not {name}"
        light[name] = ImageStat.Stat(Image.open(io.BytesIO(pg.screenshot())).convert("L").crop((340, 200, 940, 520))).mean[0]
    assert all(0.55 * light["ascii"] < v < 2.6 * light["ascii"] for v in light.values()), f"Brightness of the character sets: {light}"
    # A text of the user, a gap only between words, and without a text the name of the eye, also right after a change
    written = pg.evaluate("""async () => { const D = window.DOJUTSU, out = [], now = async (id) => { if(id) D.setEye(id, true); D.step(0.02); out.push(D._stats().written); };
      D.applyConfig({charset: 'own', ownChars: 'NARUTO'}); await now(); D.applyConfig({ownChars: '写輪眼'}); await now(); D.applyConfig({ownChars: ''}); for(const id of ['three-tomoe', 'rinnegan', 'geass', 'kogan', 'itachi-ms']) await now(id);
      D.applyConfig({charset: 'seals'}); await now(); D.applyConfig({charset: 'ascii'}); await now(); return out; }""")
    assert written == ["NARUTO ", "写輪眼", "写輪眼", "輪廻眼", "ギアス", "KOGAN ", "万華鏡写輪眼", "子丑寅卯辰巳午未申酉戌亥", ""], f"Text of the picture: {written}"
    # It can be read: every line of the exported text is a piece of the repeated word
    text = pg.evaluate("() => { const D = window.DOJUTSU; D.setEye('three-tomoe', true); D.applyConfig({charset: 'own', ownChars: 'NARUTO'}); return D.exportAscii('txt', false, {cols: 120, shape: '16:9'}); }")
    lines = [l for l in text.split("\n") if l.strip()]
    assert len(lines) > 15 and text.count("NARUTO") > 60 and all(any(all(c == " " or c == ("NARUTO " * 40)[k + s] for k, c in enumerate(l)) for s in range(7)) for l in lines), f"Exported text: {text[:400]}"
    # Every letter shows at every length of the text: dividing by some lengths rounds
    lost = pg.evaluate("""() => { const D = window.DOJUTSU, all = 'ABCDEFGHKLMNPRSTUVWXYZ234', bad = []; for(let n = 2; n <= 24; n++){ const w = all.slice(0, n); D.applyConfig({charset: 'own', ownChars: w}); const t = D.exportAscii('txt', false, {cols: 160, shape: '16:9'});
      const count = [...w].map(c => t.split(c).length - 1), most = Math.max(...count); if(count.some(c => c < most * 0.35)) bad.push([n, count]); } return bad; }""")
    assert not lost, f"Letters that are missing in the picture: {lost}"
    # Own texts are plain text, cut to their length, and not part of a shared link
    own = pg.evaluate("""() => { const D = window.DOJUTSU, t = (id) => document.getElementById(id), out = {}; D.applyConfig({charset: 'ascii', ownChars: '', titleKanji: 'right', ownTitle: '<b>MY PC</b>', ownSub: 'x'.repeat(99), ownKanji: 'HOKAGE\\u202e\\n'});
      out.title = t('ht').textContent; out.tags = t('hud').querySelectorAll('b').length; out.sub = t('hs').textContent.length; out.edge = t('kj-r').textContent; out.link = D._lookUrl ? D._lookUrl() : ''; out.fields = [t('txt-title').value, t('txt-kanji').value];
      D.openConfig(true); const f = t('txt-title'); f.value = 'FROM THE STUDIO'; f.dispatchEvent(new Event('input', {bubbles: true})); out.studio = t('ht').textContent; D.openConfig(false);
      D.applyConfig({ownTitle: '', ownSub: '', ownKanji: ''}); out.back = [t('ht').textContent, t('hs').textContent, t('kj-r').textContent]; return out; }""")
    assert own["title"] == "<b>MY PC</b>" and own["tags"] == 0 and own["sub"] == 60 and own["edge"] == "HOKAGE" and own["studio"] == "FROM THE STUDIO", f"Own texts: {own}"
    assert own["back"] == ["SHARINGAN", "UCHIHA · THREE TOMOE", "写輪眼"] and "MY" not in own["link"], f"Own texts taken back: {own}"
    # Clock: seconds, date and size on their own; the title above it at the bottom makes room
    clock = pg.evaluate("""() => { const D = window.DOJUTSU, c = document.getElementById('clock'), t = document.getElementById('clk-t'), out = {}, box = (e) => e.getBoundingClientRect(); D.applyConfig({showClock: true, clockPos: 'bottom-center', hudPos: 'bottom-center', titleKanji: 'off'});
      out.full = t.textContent; out.gap = [box(c).top - box(document.getElementById('hud')).bottom]; const h = box(t).height; D.prop('clockSeconds', false); out.short = t.textContent; D.prop('clockDate', false); out.date = document.getElementById('clk-d').getClientRects().length;
      out.gap.push(box(c).top - box(document.getElementById('hud')).bottom); D.prop('clockSize', 400); out.grown = box(t).height / h; out.gap.push(box(c).top - box(document.getElementById('hud')).bottom); out.inside = box(document.getElementById('hud')).top >= 0; return out; }""")
    assert re.fullmatch(r"\d\d:\d\d:\d\d", clock["full"]) and re.fullmatch(r"\d\d:\d\d", clock["short"]) and clock["date"] == 0 and 3.6 < clock["grown"] < 4.4, f"Clock: {clock}"
    assert max(clock["gap"]) - min(clock["gap"]) < 2 and min(clock["gap"]) > 10 and clock["inside"], f"Title above the clock: {clock}"
    # Wallpaper Engine and Lively send the texts as strings
    for host in ("window.wallpaperPropertyListener.applyUserProperties({ownTitle: {value: 'HOST'}, charset: {value: 9}, ownChars: {value: 'ABC'}})", "(livelyPropertyListener('ownTitle', 'HOST'), livelyPropertyListener('charset', 9), livelyPropertyListener('ownChars', 'ABC'))"):
        hp = ctx.new_page()
        hp.goto(f"{url}?embed=1", wait_until="domcontentloaded")
        hp.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
        hp.evaluate(f"() => {{ {host}; }}")
        hp.wait_for_function("() => document.getElementById('ht').textContent === 'HOST' && window.DOJUTSU._stats().written === 'ABC '", timeout=5000 * SLOW)
        hp.close()
    assert not errors, "Errors with own texts:\n" + "\n".join(errors[:5])
    ctx.close()
    return f"OWN TEXTS OK: {len(sets)} character sets as bright as ASCII | picture written with a text or the name of the eye, readable in the export | own title, second line and edge as plain text | clock without seconds or date, in every size | both hosts"


def check_old_browser(browser, url: str) -> str:
    """A browser that does not know a word of the page's script runs none of it: a message has to say so."""
    ctx = browser.new_context(viewport={"width": 412, "height": 732})
    pg = ctx.new_page()
    try:
        broken = (STUDIO_DIR / "index.html").read_text(encoding="utf-8").replace("window.DOJUTSU = {\n  prop(", "window.DOJUTSU = {\n  prop((", 1)
        pg.route("**/index.html*", lambda route: route.fulfill(body=broken, content_type="text/html"))
        pg.goto(url, wait_until="load")
        box = pg.locator("#err").bounding_box()
        assert pg.evaluate("() => !window.DOJUTSU") and box and "newer browser" in pg.locator("#err").inner_text() and box["height"] > 700, f"Old browser: no message ({box})"
        pg.unroute("**/index.html*")
        pg.goto(url, wait_until="load")
        assert pg.evaluate("() => Boolean(window.DOJUTSU)") and not pg.locator("#err").is_visible(), "The message for old browsers shows in a current one"
    finally:
        ctx.close()
    return "OLD BROWSER OK: a page that cannot start says so, a current browser shows nothing"


def check_screen_saver_exit(browser, url: str) -> str:
    """With ?screensaver=1 any input sets the title that DojutsuStudio.cs looks for five times a second. It has to stay."""
    for name, act in (("click", lambda pg: pg.mouse.click(300, 300, delay=90)), ("key", lambda pg: pg.keyboard.press("a")),
                      ("key, then the window loses the focus", lambda pg: (pg.keyboard.press("a"), pg.evaluate("() => dispatchEvent(new Event('blur'))")))):
        ctx = browser.new_context(viewport={"width": 800, "height": 500})
        pg = ctx.new_page()
        pg.goto(f"{url}?screensaver=1", wait_until="domcontentloaded")
        pg.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
        pg.wait_for_timeout(500)
        before = pg.title()
        act(pg)
        pg.wait_for_timeout(400)
        assert before != "DOJUTSU_SCR_EXIT" and pg.title() == "DOJUTSU_SCR_EXIT", f"Screen saver, {name}: title {before!r} -> {pg.title()!r}"
        ctx.close()
    return "SCREEN SAVER EXIT OK: the title that ends the screen saver stays after a click, a key and a lost focus"


def check_host_pickers(browser, url: str) -> str:
    """Lists and color fields of the Studio inside Lively and Wallpaper Engine. A browser opens them as windows of their
    own; both hosts also pass a click on such a window to the page behind it, which closes the window and presses what lies
    under it. So the page must draw them itself. Neither host reports a held button while the mouse moves."""
    done = []
    for host, call in (("Lively", "window.livelyPropertyListener('glow', 65)"),
                       ("Wallpaper Engine", "window.wallpaperPropertyListener.applyUserProperties({glow: {value: 65}})"), ("a browser", "0")):
        ctx = browser.new_context(viewport={"width": 1100, "height": 720})
        pg, errors = ctx.new_page(), []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{url}?manual=1", wait_until="domcontentloaded")
        pg.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
        pg.evaluate(f"() => {{ {call}; window.DOJUTSU.applyConfig({{dualEye: true, dayNightMode: true}}); window.DOJUTSU.openConfig(true); }}")
        pg.evaluate("""() => { window.native = [];
          addEventListener('mousedown', e => { if(e.target.tagName === 'SELECT') native.push([e.target.id, !e.defaultPrevented]); });
          addEventListener('click', e => { if(e.target.type === 'color') native.push([e.target.id, !e.defaultPrevented]); });
          window.tab = (n) => [...document.querySelectorAll('#p-nav .p-tab')].find(t => t.textContent === n).click();
          window.mid = (e) => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
          // Mouse messages the way the hosts pass them on: no held button while the mouse moves
          window.send = (type, x, y) => { const el = document.elementFromPoint(x, y) || document.body, o = {bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, button: type === 'move' ? -1 : 0, buttons: type === 'down' ? 1 : 0, pointerType: 'mouse', pointerId: 1, isPrimary: true};
            el.dispatchEvent(new PointerEvent('pointer' + type, o)); el.dispatchEvent(new MouseEvent('mouse' + type, Object.assign({}, o, {button: 0})));
            if(type === 'down') window.sent = el; if(type === 'up' && window.sent === el) el.click(); };
          window.press = (e) => { const [x, y] = mid(e); send('move', x, y); send('down', x, y); send('up', x, y); }; }""")
        pg.wait_for_function("() => Math.abs(document.getElementById('panel').getBoundingClientRect().right - innerWidth) < 1.5", timeout=4000 * SLOW)
        controls = pg.evaluate("""() => { const out = [];
          for(const t of document.querySelectorAll('#p-nav .p-tab')){ t.click();
            for(const el of document.querySelectorAll('.p-body > .on :is(select, input[type=color])')) if(el.offsetParent) out.push([t.textContent, el.id]); }
          return out; }""")
        assert len(controls) > 10, f"{host}: lists and color fields not found: {controls}"
        if host == "a browser":
            pg.evaluate("() => { tab('LOOK'); press(document.getElementById('sel-theme')); press(document.getElementById('col-main')); }")
            assert pg.evaluate("() => [native, document.getElementById('pop').hidden]") == [[["sel-theme", True], ["col-main", True]], True], "A browser must keep its own lists and color picker"
            ctx.close()
            continue
        for tab, cid in controls:
            r = pg.evaluate("""([t, id]) => { tab(t); const el = document.getElementById(id), pop = document.getElementById('pop'); el.scrollIntoView({block: 'center'});
              return new Promise(done => setTimeout(() => { native.length = 0; press(el);
                const box = pop && !pop.hidden && pop.getBoundingClientRect(), pan = document.getElementById('panel').getBoundingClientRect(), own = el.getBoundingClientRect();
                const res = {native: native.some(n => n[1]), open: !!box, items: pop ? pop.querySelectorAll('.pop-item').length : 0, options: el.options ? el.options.length : 0,
                  inside: !!box && box.left >= pan.left && box.right <= pan.right && box.top >= 0 && box.bottom <= innerHeight - 40, covers: !!box && box.top < own.bottom - 1 && box.bottom > own.top + 1};
                press(el); res.closed = !!pop && pop.hidden; done(res); }, 60)); }""", [tab, cid])
            assert not r["native"], f"{host}: {cid} opens a window of its own: {r}"
            assert r["open"] and r["inside"] and not r["covers"] and r["closed"], f"{host}: the list or color picker of {cid}: {r}"
            assert cid.startswith("col-") or r["items"] == r["options"], f"{host}: {cid} shows {r['items']} of {r['options']} entries"
        # A choice arrives as one change and does not press what lies under the list
        got = pg.evaluate("""() => { tab('LOOK'); const D = window.DOJUTSU, sel = document.getElementById('sel-theme'); D.applyConfig({customColorEnabled: false, mangaFilter: false});
          const checks = () => [...document.querySelectorAll('.p-body > .on input[type=checkbox]')].filter(c => c.id !== 'chk-eyetheme').map(c => c.checked).join(); const c0 = checks(); let n = 0; sel.addEventListener('change', () => n++);
          press(sel); press(document.querySelectorAll('#pop .pop-item')[2]); return {theme: D.cfg.theme, shown: sel.value, changes: n, same: checks() === c0, closed: document.getElementById('pop').hidden}; }""")
        assert got == {"theme": 2, "shown": "2", "changes": 1, "same": True, "closed": True}, f"{host}: choosing a theme: {got}"
        # A long list opens at the current entry; dragging it and its rail scroll it, and a drag chooses nothing
        long = pg.evaluate("""() => { tab('EYES'); const D = window.DOJUTSU, sel = document.getElementById('sel-second'); D.applyConfig({dualEye: true}); D.prop('secondEye', 30); sel.dispatchEvent(new Event('input', {bubbles: true}));
          sel.value = D.cfg.secondEye; press(sel); const list = document.getElementById('pop-list'), act = list.querySelector('.act'), out = {}, was = D.cfg.secondEye;
          const l = list.getBoundingClientRect(), a = act.getBoundingClientRect(); out.current = a.top >= l.top - 1 && a.bottom <= l.bottom + 1 && act.textContent === sel.selectedOptions[0].textContent;
          let t = list.scrollTop, x = l.left + 40, y = l.top + l.height / 2; send('move', x, y); send('down', x, y); for(let k = 1; k <= 8; k++) send('move', x, y + 10 * k); send('up', x, y + 80);
          out.dragged = Math.round(t - list.scrollTop); return new Promise(done => setTimeout(() => { out.open = !document.getElementById('pop').hidden; out.kept = D.cfg.secondEye === was;
            const tr = document.querySelector('#pop .rail-track').getBoundingClientRect(); send('down', tr.left + 5, tr.bottom - 2); send('up', tr.left + 5, tr.bottom - 2);
            out.end = list.scrollHeight - list.clientHeight - list.scrollTop < 3; send('down', 200, 300); out.outside = document.getElementById('pop').hidden; send('up', 200, 300); done(out); }, 60)); }""")
        assert long == {"current": True, "dragged": 80, "open": True, "kept": True, "end": True, "outside": True}, f"{host}: a long list: {long}"
        # Color picker: it starts at the current color; the field and the hue bar follow a drag, also outside the field
        color = pg.evaluate("""() => { tab('LOOK'); const D = window.DOJUTSU, el = document.getElementById('col-main'), out = {}; el.value = '#3366cc'; press(el); out.start = document.getElementById('pop-hex').textContent.slice(0, 7);
          const f = document.querySelector('#pop .sv').getBoundingClientRect(), h = document.querySelector('#pop .hue').getBoundingClientRect();
          send('down', h.left + 5, h.top + 5); send('move', h.left - 40, h.top + 5); send('up', h.left - 40, h.top + 5); out.red = D.cfg.customMainColor;
          send('down', f.left + 20, f.top + 20); send('move', f.right + 60, f.top - 30); out.corner = D.cfg.customMainColor; send('up', f.right + 60, f.top - 30); send('move', f.left + 2, f.bottom - 2); out.after = D.cfg.customMainColor;
          out.on = D.cfg.customColorEnabled; out.field = el.value; document.querySelector('#pop .pop-done').click(); out.closed = document.getElementById('pop').hidden; return out; }""")
        assert color["start"] == "#3366CC" and color["red"].lower() == "#cc3333", f"{host}: color picker: {color}"
        assert [color[k] for k in ("corner", "after", "on", "field", "closed")] == ["#ff0000", "#ff0000", True, "#ff0000", True], f"{host}: color picker: {color}"
        # The event of a scroll before the list was opened can arrive late; only a scroll after it closes the list
        late = pg.evaluate("""() => { tab('LOOK'); const b = document.querySelector('.p-body'), pop = document.getElementById('pop'), out = []; b.scrollTop = 40; const sel = document.getElementById('sel-theme'), r = sel.getBoundingClientRect(), v = b.getBoundingClientRect(); if(r.top < v.top || r.bottom > v.bottom) return 'the list is out of view'; press(sel);
          b.dispatchEvent(new Event('scroll')); out.push(pop.hidden); b.scrollTop = 0; b.dispatchEvent(new Event('scroll')); out.push(pop.hidden); return out; }""")
        assert late == [False, True], f"{host}: a list and scrolling the panel: {late}"
        # A slider follows the mouse until the button is released
        slider = pg.evaluate("""() => { tab('LOOK'); const D = window.DOJUTSU, el = document.getElementById('rng-glow'), r = el.getBoundingClientRect(), y = r.top + r.height / 2, out = []; let changes = 0; el.addEventListener('change', () => changes++);
          D.applyConfig({glow: 65}); send('down', r.left + r.width / 2, y); send('move', r.right + 50, y + 30); out.push(+el.value === +el.max, Math.round(D.cfg.glow * 100) === +el.max); send('move', r.left - 50, y); out.push(+el.value === +el.min);
          send('up', r.left - 50, y); send('move', r.right, y); out.push(+el.value === +el.min, changes); return out; }""")
        assert slider == [True, True, True, True, 1], f"{host}: dragging a slider: {slider}"
        # Keys, where a host passes them: Space opens the list, arrows and Enter choose, Escape closes only the list
        pg.evaluate("() => { tab('LOOK'); window.DOJUTSU.prop('charset', 0); const s = document.getElementById('sel-charset'); s.selectedIndex = 0; s.focus(); }")
        for key in ("Space", "ArrowDown", "Enter"): pg.keyboard.press(key)
        keys = [pg.evaluate("() => document.getElementById('sel-charset').selectedIndex")]
        pg.keyboard.press("Space"); pg.keyboard.press("Escape")
        keys += pg.evaluate("() => [document.getElementById('pop').hidden, document.getElementById('panel').classList.contains('open')]")
        assert keys == [1, True, True], f"{host}: list by keyboard: {keys}"
        assert not errors, f"{host}: {errors}"
        done.append(f"{host} {len(controls)}")
        ctx.close()
    return f"STUDIO LISTS IN HOSTS OK: drawn by the page ({', '.join(done)} lists and color fields), drag, rail, color picker, sliders, keys; a browser keeps its own"


# The checks of the page in Chrome in parts that don't need each other: each one opens its own pages
RUNTIME_PARTS = ("page", "hosts", "settings", "jutsu", "studio", "eyes", "phone", "speed")
# What runs side by side on a computer with enough processors. "jutsu" compiles shaders on several processors the whole
# time, "settings" and "studio" mostly wait. "speed" judges frame rates, so it runs when nothing else does.
SIDE_BY_SIDE = ("jutsu", "page,hosts,eyes", "settings,phone", "studio")
ALONE = ("speed",)


def run_runtime_checks(parts: tuple[str, ...] = RUNTIME_PARTS) -> list[str]:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

    notes: list[str] = []
    httpd, port = start_http_server(ROOT)
    base_url = f"http://127.0.0.1:{port}"
    studio_url = f"{base_url}/dojutsu-studio/index.html"
    rgb_url, rgb_state, rgb_led_frames, rgb_frames_lock, rgb_cleanup = start_mock_openrgb_and_bridge()
    chrome_path = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")

    try:
        with sync_playwright() as p:
            launch_kwargs = {
                "headless": True,
                "args": [
                    "--use-gl=angle",
                    f"--use-angle={ANGLE}",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ] + (["--enable-unsafe-swiftshader"] if ANGLE == "swiftshader" else []),
            }
            if chrome_path.exists():
                launch_kwargs["executable_path"] = str(chrome_path)
            browser = p.chromium.launch(**launch_kwargs)
            # Playwright's 30 s default for page loads and waits, scaled like the other waits (software rendering on CI)
            plain_new_context = browser.new_context

            def new_context(*args, **kwargs):
                if TEST_SCALE < 1:
                    kwargs.setdefault("device_scale_factor", TEST_SCALE)
                ctx = plain_new_context(*args, **kwargs)
                ctx.set_default_timeout(30000 * SLOW)
                return ctx

            browser.new_context = new_context

            def open_page(ctx_, url, attach):
                """GitHub's runners now and then stall a single page load for minutes; a stalled load gets one new page."""
                for attempt in (1, 2):
                    p_ = ctx_.new_page()
                    attach(p_)
                    try:
                        p_.goto(url, wait_until="domcontentloaded", timeout=(20000 if attempt == 1 else 30000) * SLOW)
                        return p_
                    except PlaywrightTimeoutError:
                        if attempt == 2:
                            raise
                        p_.close()

            kerrors: list[str] = []
            # Records what the page hands to the eye shader for each eye it draws: center (px), scale and shock waves
            draw_spy = """(() => {
              const P = WebGL2RenderingContext.prototype, names = new WeakMap(), cur = window.__uniforms = {};
              window.__eyes = [];
              const loc = P.getUniformLocation;
              P.getUniformLocation = function(p, n){ const l = loc.call(this, p, n); if(l) names.set(l, n.replace('[0]', '')); return l; };
              for(const fn of ['uniform1f', 'uniform2f', 'uniform4fv']){
                const orig = P[fn];
                P[fn] = function(l, ...a){ if(l) cur[names.get(l)] = fn === 'uniform4fv' ? Array.from(a[0]) : a; return orig.call(this, l, ...a); };
              }
              const draw = P.drawArrays;
              P.drawArrays = function(...a){
                if(cur.uShock){ window.__eyes.push({eye: cur.uEye, scale: cur.uScale[0], flip: cur.uFlipX[0], blink: cur.uBlink[0], shock: cur.uShock}); delete cur.uShock; }
                return draw.apply(this, a);
              };
            })()"""

            def k_page(w, h, query="?manual=1"):
                c = browser.new_context(viewport={"width": w, "height": h})
                c.add_init_script(draw_spy)
                p = open_page(c, f"{studio_url}{query}", lambda p_: (
                    p_.on("pageerror", lambda e: kerrors.append(f"pageerror: {e}")),
                    p_.on("console", lambda m: kerrors.append(m.text) if m.type in ("error", "warning") else None)))
                p.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                p.evaluate("""() => { window.dual = (left, right, extra) => {
                  const D = window.DOJUTSU; D.resetDefaults();
                  D.applyConfig(Object.assign({dualEye: true, secondEye: right, atmosphere: 'none', clickMode: 'single'}, extra));
                  D.setEye(left, true); window.go(60); D.state.shocks.length = 0; D.state.shake = 0;
                }; window.go = (n) => { for(let i = 0; i < n; i++) window.DOJUTSU.step(1 / 60); };
                // The two eyes of the next frame, in px of the page; wave = where the newest shock wave starts in each eye
                window.frame = () => { window.DOJUTSU.state.shake = 0; window.__eyes.length = 0; window.go(1); const k = 1 / devicePixelRatio;
                  return window.__eyes.slice(-2).map(e => ({x: e.eye[0] * k, y: e.eye[1] * k, scale: e.scale * k, flip: e.flip,
                    wave: e.shock[3] ? [(e.eye[0] + e.shock[0] * e.scale) * k, (e.eye[1] - e.shock[1] * e.scale) * k] : null})); }; }""")
                return c, p

            if "page" in parts:
                # ---- Test A: Cold Load & Click Latency ----
                ctx = browser.new_context(viewport={"width": 1280, "height": 720})
                page = ctx.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
                page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

                t0 = time.perf_counter()
                page.goto(f"{base_url}/dojutsu-studio/index.html", wait_until="domcontentloaded")
                page.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                # Wait for at least 1 rendered frame
                page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                cold_ms = (time.perf_counter() - t0) * 1000.0
                assert cold_ms < 2000.0 * SLOW, f"Cold load too slow: {cold_ms:.1f}ms"

                # Check initial loop running
                stats0 = page.evaluate("() => window.DOJUTSU._stats()")
                assert stats0["running"] is True, f"Expected loop running=True, got {stats0}"

                # Measure 6 clicks (allowing brief 250ms spacing for background prewarm)
                click_times: list[float] = []
                for _ in range(6):
                    page.wait_for_timeout(180 * SLOW)
                    tc = time.perf_counter()
                    page.evaluate("() => window.DOJUTSU.click(640, 360)")
                    page.evaluate("() => new Promise(r => requestAnimationFrame(r))")
                    click_times.append((time.perf_counter() - tc) * 1000.0)
                avg_click = sum(click_times) / len(click_times)
                max_click = max(click_times)
                # Pre-warm only what the next input can show (it used to compile every eye at every start: ~15 CPU-s)
                page.wait_for_timeout(1500 * SLOW)
                warm_count = page.evaluate("() => window.DOJUTSU._stats().cachedShaders")
                assert warm_count <= 14, f"Background pre-warm compiled {warm_count} eye programs (expected only the reachable ones)"
                # Random click order: the eye picked (and pre-warmed) in advance is the one the click shows
                rnd_ok = page.evaluate("""async () => {
              const D = window.DOJUTSU;
              D.applyConfig({ clickMode: 'random' });
              D.setEye(D.cfg.playlist[5].eye.id, true);
              await new Promise(r => setTimeout(r, 600));
              const pre = D.state.nextRandIdx, expect = pre >= 0 ? D.cfg.playlist[pre].eye.id : null;
              D.click(640, 360);
              const ok = expect !== null && D.state.curEntry.eye.id === expect;
              D.applyConfig({ clickMode: 'sequence' });
              return ok;
            }""")
                assert rnd_ok, "Random click did not use the pre-picked, pre-warmed eye"
                notes.append(f"PERF OK: cold load {cold_ms:.0f}ms | 6 clicks avg {avg_click:.1f}ms (max {max_click:.1f}ms) | {warm_count} programs pre-warmed (reachable eyes only)")

                # ---- Test B: Every Eye Compiles & Renders ----
                all_ids = page.evaluate("() => window.DOJUTSU.eyes.map(e => e.id)")
                assert len(all_ids) == EXPECTED_EYES
                compiled_ok = page.evaluate("""() => {
              let ok = 0;
              for (const e of window.DOJUTSU.eyes) {
                window.DOJUTSU.setEye(e.id, true);
                window.DOJUTSU.step(0.05);
                ok++;
              }
              return ok;
            }""")
                assert compiled_ok == EXPECTED_EYES
                # Verify final rendered eye has non-black pixels
                shot_bytes = page.screenshot(type="png")
                with Image.open(io.BytesIO(shot_bytes)) as im:
                    extrema = im.convert("RGB").getextrema()
                    assert any(hi > 20 for (_, hi) in extrema), f"Rendered canvas appears completely black: {extrema}"
                notes.append(f"RENDER OK: {EXPECTED_EYES}/{EXPECTED_EYES} eyes compiled & rendered cleanly (non-black verified)")

                # ---- Test C: corrupt input, caches and edge cases ----
                # 1. Corrupt config resilience
                res_cfg = page.evaluate("""() => {
              window.DOJUTSU.applyConfig({
                density: NaN, fps: -5, glow: 'abc', spinSpeed: Infinity,
                offsetX: 999, offsetY: -999, eyeScale: 5, eyeGap: 999,
                dayStartHour: NaN, nightStartHour: 99, sleepSeconds: -10,
                jutsuOverride: 6, atmosphere: 'bogus', behavior: 'bogus',
                playlist: [null, 'does-not-exist', 'itachi-ms']
              });
              const c = window.DOJUTSU.cfg, s = window.DOJUTSU.state;
              const nans = Object.entries(c).filter(([k, v]) => typeof v === 'number' && !Number.isFinite(v)).map(([k]) => k);
              return {
                density: c.density, fps: c.fps, offsetX: c.offsetX, offsetY: c.offsetY,
                eyeScale: c.eyeScale, eyeGap: c.eyeGap, dayStartHour: c.dayStartHour,
                nightStartHour: c.nightStartHour, sleepSeconds: c.sleepSeconds,
                jutsuOverride: c.jutsuOverride, plLen: c.playlist.length,
                rPlIdx: s.rPlIdx, nans
              };
            }""")
                assert res_cfg["nans"] == [], f"NaN leaked into CFG: {res_cfg['nans']}"
                assert res_cfg["density"] == 12 and res_cfg["fps"] == 10
                assert res_cfg["offsetX"] == 40 and res_cfg["offsetY"] == -40
                assert res_cfg["eyeScale"] == 50 and res_cfg["eyeGap"] == 75
                assert res_cfg["dayStartHour"] == 7 and res_cfg["nightStartHour"] == 23
                assert res_cfg["sleepSeconds"] == 15 and res_cfg["jutsuOverride"] == 0
                assert res_cfg["plLen"] == 1 and res_cfg["rPlIdx"] == 0

                # 2. Atlas cache efficiency on redundant resize
                atlas_res = page.evaluate("""() => {
              window.DOJUTSU.resetDefaults();
              const b0 = window.DOJUTSU._stats().atlasBuilds;
              window.dispatchEvent(new Event('resize'));
              window.dispatchEvent(new Event('resize'));
              const b1 = window.DOJUTSU._stats().atlasBuilds;
              window.DOJUTSU.prop('charset', 1);
              const b2 = window.DOJUTSU._stats().atlasBuilds;
              window.DOJUTSU.prop('charset', 0);
              return {b0, b1, b2};
            }""")
                assert atlas_res["b1"] == atlas_res["b0"], f"Atlas rebuilt redundantly on resize: {atlas_res}"
                assert atlas_res["b2"] == atlas_res["b0"] + 1, f"Atlas failed to rebuild on charset change: {atlas_res}"

                # 3. Strict Izanagi eye-scoping
                iz_res = page.evaluate("""() => {
              window.DOJUTSU.resetDefaults();
              window.DOJUTSU.prop('jutsuEnabled', true);
              window.DOJUTSU.setEye('itachi-ms', true);
              window.DOJUTSU.castJutsu();
              const nonIz = window.DOJUTSU.state.izanagiT;
              window.DOJUTSU.setEye('naka-ms', true);
              window.DOJUTSU.castJutsu();
              const isIz = window.DOJUTSU.state.izanagiT;
              return {nonIz, isIz};
            }""")
                assert iz_res["nonIz"] == 0 and iz_res["isIz"] > 0, f"Izanagi scoping failed: {iz_res}"

                # 4. Visibility event stability
                page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")

                # 5. Two-click reset, empty search with Clear Filter, postMessage allowlist
                ux_sec = page.evaluate("""() => {
              window.DOJUTSU.resetDefaults();
              window.DOJUTSU.openConfig(true);
              window.DOJUTSU.prop('glow', 90);
              const btnReset = document.getElementById('btn-reset');
              btnReset.click();
              const armedAfter1 = btnReset.dataset.armed === '1' && Math.round(window.DOJUTSU.cfg.glow * 100) === 90;
              btnReset.click();
              const resetAfter2 = btnReset.dataset.armed === '0' && Math.round(window.DOJUTSU.cfg.glow * 100) === 65;

              const si = document.getElementById('lib-search');
              si.value = 'zzz-nonexistent-eye-xyz';
              si.dispatchEvent(new Event('input'));
              const emptyText = document.getElementById('lib-wrap').textContent;
              const clearFilterBtn = document.querySelector('#lib-wrap button');
              const hadEmpty = emptyText.includes('No eyes match') && !!clearFilterBtn;
              if (clearFilterBtn) clearFilterBtn.click();
              const restoredCards = document.querySelectorAll('#lib-wrap .lib-card').length;

              // Old presets from localStorage or config.json must not replace the built-in bonus and all-eyes presets
              window.DOJUTSU.applyConfig({ presets: { bonus: ['gojo-six-eyes'], all: ['one-tomoe'], myCustom: ['itachi-ms'] } });
              const bonusFresh = window.DOJUTSU.cfg.presets.bonus.length === window.DOJUTSU.eyes.filter(e => e.cat === 'Bonus Anime').length
                && window.DOJUTSU.cfg.presets.bonus.includes('ichigo-hollow')
                && window.DOJUTSU.cfg.presets.bonus.includes('soul-king')
                && window.DOJUTSU.cfg.presets.bonus.includes('ulquiorra')
                && window.DOJUTSU.cfg.presets.bonus.includes('rukia-bankai')
                && window.DOJUTSU.cfg.presets.all.length === window.DOJUTSU.eyes.length
                && Array.isArray(window.DOJUTSU.cfg.presets.myCustom);
              window.DOJUTSU.openConfig(false);

              // postMessage bridge: only the embedding parent (gallery.html) may drive the studio. A top-level page
              // receiving a forged same-origin message (no parent) must ignore it, even for allowlisted props.
              window.DOJUTSU.prop('fps', 30);
              window.dispatchEvent(new MessageEvent('message', { origin: location.origin, data: { src: 'dojutsu-gallery', cmd: 'prop', name: 'fps', val: 60 } }));
              const fpsUnchanged = window.DOJUTSU.cfg.fps === 30;
              window.dispatchEvent(new MessageEvent('message', { origin: location.origin, data: { src: 'dojutsu-gallery', cmd: 'prop', name: 'dualEye', val: true } }));
              const forgedIgnored = window.DOJUTSU.cfg.dualEye === false;
              window.DOJUTSU.resetDefaults();
              return { armedAfter1, resetAfter2, hadEmpty, restoredCards, bonusFresh, fpsUnchanged, forgedIgnored };
            }""")
                assert all([ux_sec["armedAfter1"], ux_sec["resetAfter2"], ux_sec["hadEmpty"], ux_sec["restoredCards"] == EXPECTED_EYES, ux_sec["bonusFresh"], ux_sec["fpsUnchanged"], ux_sec["forgedIgnored"]]), (
                    f"Usability/security runtime check failed: {ux_sec}"
                )
                notes.append(
                    f"HARDENING OK: corrupt config sanitized (0 NaN) | atlas cache hit ({atlas_res['b0']}->{atlas_res['b1']} on 2x resize) | Izanagi eye-scoped | 2-click reset + postMessage allowlist verified"
                )

                # ---- Test D: event bus and RGB sync through the bridge to a mock OpenRGB server ----
                rgb_check = page.evaluate("""async (rgbUrl) => {
              // Loopback guard must reject non-localhost URLs
              window.DOJUTSU.applyConfig({ rgbBridgeUrl: 'https://evil.example/steal' });
              const rejectedNonLoopback = window.DOJUTSU.cfg.rgbBridgeUrl === 'http://127.0.0.1:17420/rgb';

              let evEye = 0, evJutsu = 0, evRgb = 0;
              const u1 = window.DOJUTSU.on('eyeChange', () => evEye++);
              const u2 = window.DOJUTSU.on('jutsuCast', () => evJutsu++);
              const u3 = window.DOJUTSU.on('rgbFrame', () => evRgb++);

              window.DOJUTSU.applyConfig({
                rgbBridgeUrl: rgbUrl, rgbSync: true,
                dualEye: true, secondEye: 'sasuke-rinnegan', jutsuEnabled: true
              });
              window.DOJUTSU.setEye('sasuke-ems', true);
              window.DOJUTSU.step(0.05);
              window.DOJUTSU.pushRgbSync();
              window.DOJUTSU.castJutsu();
              u1(); u2(); u3();
              return { rejectedNonLoopback, evEye, evJutsu, evRgb };
            }""", rgb_url)
                assert rgb_check["rejectedNonLoopback"], "Non-loopback rgbBridgeUrl was not rejected!"
                assert rgb_check["evEye"] >= 1 and rgb_check["evJutsu"] >= 1 and rgb_check["evRgb"] >= 1, f"Event bus failed: {rgb_check}"
                # Dual-eye split on a 4-LED keyboard: the left LEDs are mostly red, the right LEDs mostly blue / lavender. The
                # second eye comes once the lids have closed, and the bridge connects to OpenRGB on the first packet, so on a
                # slow machine this takes a while. The page keeps sending until then.
                has_split, frames_deadline = False, time.monotonic() + 8 * SLOW
                while not has_split and time.monotonic() < frames_deadline:
                    page.wait_for_timeout(50)
                    with rgb_frames_lock:
                        frames_snap = list(rgb_led_frames)
                    has_split = any(len(f) == 4 and f[0][0] > f[0][2] and f[3][2] > f[3][0] for f in frames_snap)
                page.evaluate("() => window.DOJUTSU.resetDefaults()")
                assert rgb_state.packets >= 1 and frames_snap, f"OpenRGB bridge: {rgb_state.packets} packet(s), {len(frames_snap)} LED frame(s)"
                assert has_split, f"Expected Dual-Eye left/right RGB keyboard split in OpenRGB frames: {frames_snap[-3:]}"

                # ---- Test D2: concurrency and race conditions ----
                # 1) JS resetDefaults vs pending saveLocal debounce timer + stale album-art Image.onload race
                js_race = page.evaluate("""async () => {
              // Trigger debounced saveLocal, then immediately resetDefaults() and wait >400ms
              window.DOJUTSU.setEye('itachi-ms', true);
              window.DOJUTSU.resetDefaults();
              await new Promise(r => setTimeout(r, 420));
              const storageCleanAfterReset = localStorage.getItem('dojutsu_studio_v1') === null;

              // Stale album-art decode race: feed Track A thumbnail (1x1 red PNG), immediately clear to Track B (null)
              const red1x1 = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC';
              window.livelyCurrentTrack({ Title: 'Old Track', Thumbnail: red1x1 });
              window.livelyCurrentTrack(null);
              await new Promise(r => setTimeout(r, 120));
              const staleAlbumDropped = window.DOJUTSU.state.mediaRgb === null;
              return { storageCleanAfterReset, staleAlbumDropped };
            }""")
                assert js_race["storageCleanAfterReset"], f"Pending saveLocal raced with resetDefaults: {js_race}"
                assert js_race["staleAlbumDropped"], f"Stale album art onload overwrote cleared track: {js_race}"

                # 2) 20 concurrent requests to the bridge; out-of-order (older) frames are dropped
                base_pkts = rgb_state.packets
                base_stale = rgb_state.dropped_stale

                def post_rgb(payload: dict) -> dict:
                    req = urllib.request.Request(
                        rgb_url,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "text/plain"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=2.0 * SLOW) as res:
                        return json.loads(res.read().decode("utf-8"))

                # The reset above handed the lights back; until then the page is the one that sets the colors
                released = time.monotonic() + 5 * SLOW
                while rgb_state._source_seen is not None and time.monotonic() < released:
                    time.sleep(0.05)
                assert rgb_state._source_seen is None, "The page did not hand the lights back after a settings reset"
                # First send a high-ts packet, then burst 20 concurrent threads (10 newer + 10 stale older ts)
                high_ts = int(time.time() * 1000) + 50000
                r_hi = post_rgb({"eye": "gojo-six-eyes", "main": [56, 242, 255], "ts": high_ts})
                assert r_hi["ok"] and not r_hi["stale"]
                burst_payloads = [
                    {"eye": "stale-eye", "main": [255, 0, 0], "ts": high_ts - 1000 - i}
                    for i in range(10)
                ] + [
                    {"eye": f"fresh-{i}", "main": [120, 200, 255], "ts": high_ts + 10 + i}
                    for i in range(10)
                ]
                with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                    burst_results = list(pool.map(post_rgb, burst_payloads))
                assert all(r.get("ok") for r in burst_results)
                delta_ok = rgb_state.packets - base_pkts
                delta_stale = rgb_state.dropped_stale - base_stale
                assert delta_ok + delta_stale == 21, f"Lost packet under concurrency: ok={delta_ok}, stale={delta_stale}, " \
                    f"states {[r.get('state') for r in [r_hi, *burst_results]]}"
                assert delta_stale >= 10, f"Expected >=10 stale packets dropped, got {delta_stale}"
                assert rgb_state.last_eye != "stale-eye", "Stale packet overwrote newer RGB state!"

                notes.append(
                    f"RGB SYNC OK: loopback guard | Event Bus | OpenRGB binary ORGB ({len(frames_snap)} frames, Dual-Eye L/R split verified)"
                )
                notes.append(
                    f"CONCURRENCY OK: reset/saveLocal race | stale album-art race | 20-thread RGB burst (ok={delta_ok}, stale_dropped={delta_stale}, 0 lost)"
                )

                # ---- Test E: every Lively property (Reactive edition), every WE property, the Lively hooks, Reset ----
                with zipfile.ZipFile(ROOT / "DOJUTSU-STUDIO-Lively-Reactive.zip") as rz:
                    lprops = json.loads(rz.read("LivelyProperties.json"))
                we_props = json.loads((WE_DIR / "project.json").read_text(encoding="utf-8"))["general"]["properties"]
                sweep_res = page.evaluate("""([lprops, weProps, rgbUrl]) => {
              window.DOJUTSU.applyConfig({ rgbBridgeUrl: rgbUrl });
              for (const [k, spec] of Object.entries(lprops)) {
                if (k === 'resetDefaults') continue;
                let v = spec.value;
                if (spec.type === 'checkbox') v = !v;
                else if (spec.type === 'dropdown') v = Math.min(1, spec.items.length - 1);
                else if (spec.type === 'slider') v = spec.max;
                else if (spec.type === 'color') v = '#00ffcc';
                window.livelyPropertyListener(k, v);
              }
              const wePayload = {};
              for (const [k, spec] of Object.entries(weProps)) {
                let v = spec.value;
                if (spec.type === 'bool') v = !v;
                else if (spec.type === 'combo') v = Math.min(2, spec.options.length - 1);
                else if (spec.type === 'slider') v = spec.min;
                else if (spec.type === 'color') v = '0.200 0.800 1.000';
                wePayload[k] = { value: v };
              }
              window.wallpaperPropertyListener.applyUserProperties(wePayload);
              window.wallpaperPropertyListener.applyGeneralProperties({ fps: 30 });
              window.livelyAudioListener(new Array(128).fill(0.45));
              window.livelySystemInformation({ CurrentCpu: 55, CurrentGpu3d: 40 });
              window.livelyCurrentTrack({ Title: 'Girei', Artist: 'Yasuharu Takanashi' });
              window.DOJUTSU.step(0.05);
              window.DOJUTSU.cfg.favorites.push('itachi-ms');
              // Host turns RGB sync back off (no bridge on the default port in this test) before the reset replays host values
              window.livelyPropertyListener('rgbSync', false);
              window.livelyPropertyListener('resetDefaults', true);
              // Reset clears Studio-only state but re-applies the host panel's current values, so the wallpaper keeps
              // matching what Lively / Wallpaper Engine show in their Customize panel.
              return {
                dualEye: window.DOJUTSU.cfg.dualEye,
                customColorEnabled: window.DOJUTSU.cfg.customColorEnabled,
                jutsuHold: window.DOJUTSU.cfg.jutsuHold,
                favorites: window.DOJUTSU.cfg.favorites.length,
                plLen: window.DOJUTSU.cfg.playlist.length,
                fps: window.DOJUTSU.cfg.fps,
                fpsCap: window.DOJUTSU._stats().hostFpsCap,
                capNoteProfile: document.getElementById('v-fps-cap').textContent,   // the sweep chose the profile with 60 FPS
                capNoteBelow: (window.DOJUTSU.prop('perfProfile', 0), document.getElementById('v-fps-cap').hidden),
                capNoteAbove: (window.DOJUTSU.prop('fps', 60), document.getElementById('v-fps-cap').textContent)
              };
            }""", [lprops, we_props, rgb_url])
                assert sweep_res["dualEye"] is True and sweep_res["customColorEnabled"] is True and sweep_res["jutsuHold"] is False, sweep_res  # the sweep flips every checkbox
                n_naruto = len(json.loads((STUDIO_DIR / "config.json").read_text(encoding="utf-8"))["presets"]["naruto"])
                assert sweep_res["favorites"] == 0 and sweep_res["plLen"] == n_naruto, sweep_res  # WE preset combo value 2 = Naruto
                assert sweep_res["fps"] == 15 and sweep_res["fpsCap"] == 30, f"WE general FPS must cap, not overwrite, the FPS property: {sweep_res}"
                assert sweep_res["capNoteProfile"] == "WE CAP 30" and sweep_res["capNoteBelow"] is True and sweep_res["capNoteAbove"] == "WE CAP 30", f"Studio note for the Wallpaper Engine FPS cap: {sweep_res}"

                # ---- Test E2: host integration (property order, pause / resume, stereo audio) ----
                host_res = page.evaluate("""async () => {
              window.DOJUTSU.resetDefaults();
              // 1) WE sends all properties at once: dualPreset=1 (Sasuke EMS + Rinnegan) must survive secondEye=0, singleEye=0 and preset=0 (async config.json)
              window.wallpaperPropertyListener.applyUserProperties({
                preset: { value: 0 },
                glow: { value: 88 },
                dualEye: { value: true },
                secondEye: { value: 0 },
                dualPreset: { value: 1 },
                singleEye: { value: 0 },
                jutsuOverride: { value: 1 },
                audioReactive: { value: true },
                audioSens: { value: 100 }
              });
              await new Promise(r => setTimeout(r, 150));
              const batchDualOk = window.DOJUTSU.cfg.dualEye === true && window.DOJUTSU.cfg.secondEye === 'sasuke-rinnegan';
              const batchGlowOk = Math.round(window.DOJUTSU.cfg.glow * 100) === 88;
              const batchJutsuOk = window.DOJUTSU.cfg.jutsuOverride === 3; // Amaterasu

              // 2) WE setPaused(true / false) stops and restarts the render loop
              window.wallpaperPropertyListener.setPaused(true);
              const wePaused = window.DOJUTSU._stats().running === false && window.DOJUTSU._stats().paused === true;
              window.wallpaperPropertyListener.setPaused(false);
              const weResumed = window.DOJUTSU._stats().running === true && window.DOJUTSU._stats().paused === false;

              // 3) Lively livelyWallpaperPlaybackChanged({IsPaused}) stops and restarts the render loop
              window.livelyWallpaperPlaybackChanged({ IsPaused: true });
              const livelyPaused = window.DOJUTSU._stats().running === false && window.DOJUTSU._stats().paused === true;
              window.livelyWallpaperPlaybackChanged({ IsPaused: false });
              const livelyResumed = window.DOJUTSU._stats().running === true && window.DOJUTSU._stats().paused === false;

              // 4) WE stereo audio (128 floats: 0..63 left = 0, 64..127 right = 0.9) must raise audioBass
              for (let i = 0; i < 80; i++) window.DOJUTSU.step(0.1);   // the flat noise of Test E no longer counts as the loudest level
              window.DOJUTSU.state.audioBass = 0;
              const stereo = new Array(128).fill(0);
              for (let i = 64; i < 73; i++) stereo[i] = 0.9;
              window.DOJUTSU._audio(stereo, true);
              window.DOJUTSU.step(0.05);
              const stereoOk = window.DOJUTSU.state.audioBass > 0.3;

              window.DOJUTSU.resetDefaults();
              return { batchDualOk, batchGlowOk, batchJutsuOk, wePaused, weResumed, livelyPaused, livelyResumed, stereoOk };
            }""")
                assert all(host_res.values()), f"Lively/WE deep integration check failed: {host_res}"
                notes.append("HOOKS OK: 51 Lively + 48 WE props | batch precedence | WE & Lively pause/resume stops the loop | WE stereo audio")

                # ---- Test E3: 4K desktop and mobile PNG export, canvas restored afterwards ----
                export_res = page.evaluate("""() => {
              const cv = document.getElementById('c');
              const origW = cv.width, origH = cv.height;
              window.DOJUTSU.setEye('almighty', true);
              window.DOJUTSU.step(0.05);
              const deskUrl = window.DOJUTSU.capture4K(false, false);
              const mobUrl = window.DOJUTSU.capture4K(false, true);
              return { origW, origH, afterW: cv.width, afterH: cv.height, deskUrl, mobUrl };
            }""")
                assert export_res["origW"] == export_res["afterW"] and export_res["origH"] == export_res["afterH"], (
                    f"Canvas size not restored after 4K capture: {export_res['origW']}x{export_res['origH']} -> {export_res['afterW']}x{export_res['afterH']}"
                )
                for label, url, expected_sz in [
                    ("Desktop 4K", export_res["deskUrl"], (3840, 2160)),
                    ("Mobile 4K", export_res["mobUrl"], (2160, 3840)),
                ]:
                    assert isinstance(url, str) and url.startswith("data:image/png;base64,"), f"{label} invalid data URL"
                    raw = base64.b64decode(url.split(",", 1)[1])
                    with Image.open(io.BytesIO(raw)) as im:
                        assert im.size == expected_sz, f"{label} size mismatch: {im.size} != {expected_sz}"
                        extrema = im.convert("RGB").getextrema()
                        assert any(hi > 20 for (_, hi) in extrema), f"{label} image is black"
                notes.append("4K EXPORT OK: Desktop 3840x2160 & Mobile 2160x3840 decoded + canvas restored")

                # ---- Test E4: ASCII text export (plain, colored HTML, ANSI) of the frame on screen ----
                ascii_res = page.evaluate("""() => {
              // A known layout: earlier tests leave two eyes moved to a corner, and sleep mode closes them on a slow runner
              window.DOJUTSU.applyConfig({charset: 'ascii', sleepMode: false, dualEye: false, eyeGap: 48, offsetX: 0, offsetY: 0, eyeScale: 100});
              window.DOJUTSU.setEye('itachi-ms', true);
              window.DOJUTSU.step(0.05);
              window.DOJUTSU.state.blink = 1;   // the export leaves a blink out: a closed lid must not empty the text
              const t0 = performance.now();
              const txt = window.DOJUTSU.exportAscii('txt');
              const ms = performance.now() - t0;
              const cv = document.getElementById('c'), before = [cv.width, cv.height];
              const banner = window.DOJUTSU.exportAscii('txt', false, {cols: 60, shape: '3:1'});
              const square = window.DOJUTSU.exportAscii('txt', false, {cols: 40, shape: '1:1'});
              const html = window.DOJUTSU.exportAscii('html'), ansi = window.DOJUTSU.exportAscii('ansi');
              const blinkKept = window.DOJUTSU.state.blink === 1;
              // Two small eyes moved to a corner: the eye framings center them again
              window.DOJUTSU.applyConfig({dualEye: true, offsetX: -40, offsetY: -40, eyeScale: 50});
              window.DOJUTSU.step(0.05);
              window.DOJUTSU.state.blink = 0;
              const dualBanner = window.DOJUTSU.exportAscii('txt', false, {cols: 60, shape: '3:1'});
              return { txt, ms, html, ansi, banner, square, dualBanner, before, after: [cv.width, cv.height], blinkKept };
            }""")
                txt, html_out, ansi = ascii_res["txt"], ascii_res["html"], ascii_res["ansi"]
                assert isinstance(txt, str) and isinstance(html_out, str) and isinstance(ansi, str), "ASCII export returned nothing"
                lines = txt.rstrip("\n").split("\n")
                ascii_set = set(" .'`,:;-~^\"_!*+=<>?/\\|()[]{}1ilrcvunxzjftLJCYTFUOZXQ0aeosmwqpdbkhgyAEHKMNPRSVWBDG#%&$@8")
                assert 8 <= len(lines) <= 400, f"ASCII export has {len(lines)} lines"
                # Plain text has no color: its characters come from a short ramp picked by brightness
                assert set(txt) - {"\n"} <= set(" .:-=+*#%@"), f"ASCII txt export uses characters outside its ramp: {set(txt) - set(' .:-=+*#%@') - {chr(10)}}"
                assert len(set(txt) - {"\n", " "}) >= 6, "ASCII txt export uses too few brightness levels"
                inked = sum(1 for ch_ in txt if ch_ not in " \n")
                assert inked > 500, f"ASCII export is almost empty ({inked} characters)"
                mid = lines[len(lines) // 2]
                assert len(mid.strip()) > 40, "ASCII export: the eye row in the middle is empty"
                assert html_out.startswith("<!DOCTYPE html>") and "<pre>" in html_out and "<script" not in html_out.lower(), "ASCII HTML export malformed"
                pre = html_out.split("<pre>", 1)[1].split("</pre>", 1)[0]
                plain = re.sub(r"<[^>]+>", "", pre)
                assert "<" not in plain and ">" not in plain, "ASCII HTML export: characters are not escaped"
                assert all(c in ascii_set or c == "\n" for c in re.sub(r"&(amp|lt|gt);", "x", plain)), "ASCII HTML text differs from the charset"
                assert "\x1b[38;2;" in ansi and all(l.endswith("\x1b[0m") for l in ansi.rstrip("\n").split("\n") if "\x1b[" in l), "ASCII ANSI export malformed"
                assert ascii_res["ms"] < 3000 * SLOW, f"ASCII export too slow: {ascii_res['ms']:.0f} ms"
                # A smaller size draws the frame again at that size: the eye is in it, and the canvas gets its size back
                sizes = []
                for key, max_cols, min_ink in (("banner", 60, 120), ("square", 40, 80), ("dualBanner", 60, 90)):   # two eyes are drawn smaller
                    small = ascii_res[key]
                    assert isinstance(small, str), f"ASCII {key} export returned nothing"
                    rows_ = small.removesuffix("\n").split("\n")   # rows of spaces at the bottom are kept as empty lines
                    assert max(len(r) for r in rows_) <= max_cols, f"ASCII {key} export is wider than {max_cols} characters"
                    assert sum(1 for c in small if c not in " \n") > min_ink, f"ASCII {key} export is almost empty:\n{small}"
                    if key != "dualBanner":
                        sizes.append(f"{max_cols}x{len(rows_)}")
                assert 6 <= len(ascii_res["banner"].removesuffix("\n").split("\n")) <= 14, "ASCII 3:1 banner has the wrong height"
                assert 16 <= len(ascii_res["square"].removesuffix("\n").split("\n")) <= 26, "ASCII 1:1 square has the wrong height"
                assert ascii_res["after"] == ascii_res["before"], f"Canvas not restored after a sized text export: {ascii_res}"
                assert ascii_res["blinkKept"], "The text export must give the blink state back"
                notes.append(f"ASCII EXPORT OK: {len(lines)} lines txt | colored HTML escaped | ANSI 24-bit | banner and square {' / '.join(sizes)}, two eyes centered | {ascii_res['ms']:.0f} ms")

                # ---- Test F2: dispose() releases shaders, timers, audio and listeners ----
                disp_res = page.evaluate("""() => {
              window.DOJUTSU.prop('jutsuOn', true);
              window.DOJUTSU.applyConfig({jutsuEnabled: true, jutsuOverride: 47}); window.DOJUTSU.castJutsu(true); // a jutsu with a picture
              window.DOJUTSU.prop('showClock', true);
              window.DOJUTSU.prop('dayNightMode', true);
              window.DOJUTSU.on('eyeChange', () => {});
              const before = window.DOJUTSU._stats();
              window.DOJUTSU.dispose();
              const after = window.DOJUTSU._stats();
              return { before, after };
            }""")
                assert disp_res["before"]["activeTimers"] >= 2 and disp_res["before"]["cachedShaders"] >= 1 and disp_res["before"]["jutsu"]["pictures"] == 1, f"State before dispose(): {disp_res['before']}"
                after = disp_res["after"]
                assert (
                    after["disposed"] is True
                    and after["running"] is False
                    and after["cachedShaders"] == 0
                    and after["jutsu"]["pictures"] == 0
                    and after["activeTimers"] == 0
                    and after["hasAudioCtx"] is False
                    and after["hasMic"] is False
                    and after["eventListeners"] == 0
                ), f"Resource leak detected after dispose(): {after}"
                notes.append(
                    f"DISPOSE OK: 0 leaks ({disp_res['before']['cachedShaders']}->0 GPU shaders, {disp_res['before']['activeTimers']}->0 timers, AudioCtx/Mic/EventBus torn down)"
                )

                assert not errors, f"Runtime errors detected in index.html:\n" + "\n".join(errors)
                ctx.close()

            if "hosts" in parts:
                # ---- Test G: host property order, last write wins across restarts, v11 regressions (fresh profile) ----
                hctx = browser.new_context(viewport={"width": 1280, "height": 720})
                hpage = hctx.new_page()
                herrors: list[str] = []
                hpage.on("pageerror", lambda e: herrors.append(f"pageerror: {e}"))
                hpage.on("console", lambda m: herrors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
                hpage.goto(studio_url, wait_until="domcontentloaded")
                hpage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                # 1) Lively startup order (file order: preset, singleEye, ..., dualEye, dualPreset, secondEye): the
                #    "Right eye" default (0 = mirror) sent after the combo preset must not replace it.
                hyd = hpage.evaluate("""async () => {
              const send = (k, v) => window.livelyPropertyListener(k, v);
              send('preset', 0); send('singleEye', 0); send('glow', 65);
              send('dualEye', true); send('dualPreset', 1); send('secondEye', 0);
              await new Promise(r => setTimeout(r, 200));
              const st = window.DOJUTSU.state, c = window.DOJUTSU.cfg;
              return { dual: c.dualEye, second: c.secondEye, left: (st.curEntry || {eye:{}}).eye.id };
            }""")
                assert hyd == {"dual": True, "second": "sasuke-rinnegan", "left": "sasuke-ems"}, f"Lively hydration order bug: {hyd}"
                # 2) Studio edit (glow 30 via the panel slider) must survive a restart where Lively re-sends glow=65 unchanged
                hpage.evaluate("""() => {
              const r = document.getElementById('rng-glow'); r.value = '30'; r.dispatchEvent(new Event('input'));
            }""")
                hpage.wait_for_timeout(450 * SLOW)
                hpage.reload(wait_until="domcontentloaded")
                hpage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                lww = hpage.evaluate("""async () => {
              const send = (k, v) => window.livelyPropertyListener(k, v);
              send('preset', 0); send('singleEye', 0); send('glow', 65);
              send('dualEye', true); send('dualPreset', 1); send('secondEye', 0);
              await new Promise(r => setTimeout(r, 150));
              const keptStudioGlow = Math.round(window.DOJUTSU.cfg.glow * 100) === 30;
              const keptDual = window.DOJUTSU.cfg.dualEye === true && window.DOJUTSU.cfg.secondEye === 'sasuke-rinnegan';
              send('glow', 72); // a real change in the host panel wins again
              const hostChangeApplied = Math.round(window.DOJUTSU.cfg.glow * 100) === 72;
              return { keptStudioGlow, keptDual, hostChangeApplied };
            }""")
                assert all(lww.values()), f"Host/Studio last-write-wins persistence failed: {lww}"
                # 3) Regression fixes: keyboard focus, Now-Playing "null", WE audio > 1.0, playlist row removal, Day/Night, scenes
                reg = hpage.evaluate("""async () => {
              const D = window.DOJUTSU, out = {};
              window.livelyCurrentTrack(JSON.stringify({ Title: 'Girei', Artist: 'Takanashi' }));
              const shown = D.state.mediaTitle === 'Girei';
              window.livelyCurrentTrack('null'); // Lively: JSON "null" when playback stops
              out.trackCleared = shown && D.state.mediaTitle === '' && D.state.mediaArtist === '';
              D.prop('audioReactive', true); D.state.audioBass = 0;
              const loud = new Array(128).fill(0); for (let i = 0; i < 9; i++){ loud[i] = 3.0; loud[i + 64] = 3.0; }
              D._audio(loud, 'we'); // WE values can be above 1.0 and must not be taken for 0..255 bytes
              D.step(0.05); out.loudAudio = D.state.audioBass > 0.3;
              D.setPlaylist(['one-tomoe', 'two-tomoe', 'three-tomoe', 'itachi-ms']);
              D.setEye('three-tomoe', true);
              D.openConfig(true);
              document.querySelector('#pl-list .pl-item .pl-act button[title="Remove"]').click();
              out.removeKeepsEye = D.state.curEntry.eye.id === 'three-tomoe' && D.cfg.playlist.length === 3;
              D.prop('dayStartHour', 0); D.prop('nightStartHour', 0); // whole day = "day"
              D.applyConfig({ dayEye: 'byakugan' });
              D.prop('dayNightMode', true);
              const dayEyeShown = D.state.curEntry.eye.id === 'byakugan';
              D.setEye('itachi-ms', true);
              D._dayNightTick();
              out.dayNightRespectsClick = dayEyeShown && D.state.curEntry.eye.id === 'itachi-ms';
              D.prop('dayNightMode', false);
              const nameIn = document.getElementById('scene-name');
              nameIn.value = 'Night Desk'; document.getElementById('btn-save-scene').click();
              out.sceneSaved = !!D.cfg.customScenes['Night Desk'];
              const del = [...document.querySelectorAll('#scene-row .scene-del')].pop();
              del.click(); const armed = !!D.cfg.customScenes['Night Desk']; del.click();
              out.sceneDeleted = armed && !D.cfg.customScenes['Night Desk'];
              // Integer glow/spin values are percents on load as on export (1 % glow / 5 % spin used to become 100 % / 300 %)
              D.applyConfig({ glow: 1, spinSpeed: 5 });
              const lowOk = Math.abs(D.cfg.glow - 0.01) < 1e-9 && Math.abs(D.cfg.spinSpeed - 0.05) < 1e-9;
              D.applyConfig({ glow: 0.65, spinSpeed: 1.5 }); // legacy fraction / multiplier form still accepted
              out.percentUnits = lowOk && Math.abs(D.cfg.glow - 0.65) < 1e-9 && Math.abs(D.cfg.spinSpeed - 1.5) < 1e-9;
              // The host's Dual-eye checkbox stays the master switch: a live combo change must not turn dual mode on
              window.livelyPropertyListener('dualEye', false); window.livelyPropertyListener('dualPreset', 2);
              out.comboKeepsDualOff = D.cfg.dualEye === false && D.cfg.secondEye === 'rinnegan';
              return out;
            }""")
                hpage.click("#lib-search")
                hpage.keyboard.type("itachi")  # one 'c': before v11 it closed the panel mid-word
                reg["typingKeepsPanel"] = hpage.evaluate("() => document.getElementById('panel').classList.contains('open') && document.getElementById('lib-search').value === 'itachi'")
                hpage.keyboard.press("Escape")
                reg["escapeClosesPanel"] = hpage.evaluate("() => !document.getElementById('panel').classList.contains('open')")
                # A slider focused inside the panel must not swallow arrow keys after the panel is closed
                hpage.evaluate("() => { window.DOJUTSU.setPlaylist(['one-tomoe','two-tomoe','three-tomoe']); window.DOJUTSU.openConfig(true); document.getElementById('rng-glow').focus(); }")
                hpage.keyboard.press("Escape")
                hpage.keyboard.press("ArrowRight")
                reg["arrowsAfterClose"] = hpage.evaluate("() => window.DOJUTSU.state.curEntry.eye.id === 'two-tomoe' && !document.getElementById('panel').contains(document.activeElement)")
                # Shortcuts work on every keyboard layout (key/code pairs as Chromium reports them for each layout)
                layout = hpage.evaluate("""() => {
              const D = window.DOJUTSU, panel = document.getElementById('panel'), out = {};
              const press = (key, code) => document.body.dispatchEvent(new KeyboardEvent('keydown', { key, code, bubbles: true, cancelable: true }));
              press('&', 'Digit1'); out.azertyDigit = D.state.curEntry.eye.id === 'one-tomoe';     // French AZERTY, unshifted top row
              press('ě', 'Digit3'); out.czechDigit = D.state.curEntry.eye.id === 'three-tomoe'; // Czech QWERTZ
              press('с', 'KeyC'); out.cyrillicC = panel.classList.contains('open');             // Russian / Ukrainian
              press('ψ', 'KeyC'); out.greekC = !panel.classList.contains('open');               // Greek
              const hud = D.cfg.hud;
              press('ı', 'KeyH'); out.latinKeepsOwnKey = D.cfg.hud === hud;                     // Turkish F: a Latin letter is never remapped
              press('ח', 'KeyH'); out.hebrewH = D.cfg.hud === !hud;                             // Hebrew
              press('ח', 'KeyH');
              press('h', ''); out.noCodeStillWorks = D.cfg.hud === !hud; press('h', '');           // hosts that forward keys without a code
              return out;
            }""")
                assert all(layout.values()), f"Keyboard layout shortcuts failed: {layout}"
                # 12/24-hour clock: Studio, Lively host value, panel checkbox and the Day / Night hour labels
                clock = hpage.evaluate("""async () => {
              const D = window.DOJUTSU, t = () => document.getElementById('clk-t').textContent, out = {};
              D.prop('showClock', true); D.prop('clock12h', false);
              out.h24 = /^([01]\\d|2[0-3]):[0-5]\\d:[0-5]\\d$/.test(t());
              window.livelyPropertyListener('clock12h', true);
              out.h12 = /^(1[0-2]|[1-9]):[0-5]\\d:[0-5]\\d (AM|PM)$/.test(t());
              D.prop('dayStartHour', 0); D.prop('nightStartHour', 13); D.openConfig(true);
              const day = document.getElementById('v-dayh'), night = document.getElementById('v-nighth'), box = document.getElementById('chk-clock12');
              out.hourLabels12 = day.textContent === '12:00 AM' && night.textContent === '1:00 PM';
              out.panelBox = box.checked === true;
              window.livelyPropertyListener('clock12h', false);
              out.back24 = day.textContent === '00:00' && night.textContent === '13:00' && /^\\d\\d:\\d\\d:\\d\\d$/.test(t());
              box.click();  // Studio panel path: applies at once and is saved
              out.studioToggle = D.cfg.clock12h === true && / (AM|PM)$/.test(t());
              await new Promise(r => setTimeout(r, 450));
              out.saved = JSON.parse(localStorage.getItem('dojutsu_studio_v1')).cfg.clock12h === true;
              D.applyConfig({ clock12h: false }); out.configFile = D.cfg.clock12h === false;
              D.openConfig(false); D.prop('showClock', false); D.prop('dayStartHour', 7); D.prop('nightStartHour', 20);
              return out;
            }""")
                assert all(clock.values()), f"12/24-hour clock failed: {clock}"
                assert all(reg.values()), f"v11 regression checks failed: {reg}"
                # 4) RGB bridge refuses foreign web pages (CSRF) and non-loopback Host headers (DNS rebinding)
                def rgb_status(headers: dict) -> int:
                    req = urllib.request.Request(rgb_url, data=b'{"main":[1,2,3]}', method="POST", headers={"Content-Type": "text/plain", **headers})
                    try:
                        with urllib.request.urlopen(req, timeout=2.0 * SLOW) as res:
                            return res.status
                    except urllib.error.HTTPError as exc:
                        return exc.code
                before_pkts = rgb_state.packets
                assert rgb_status({"Origin": "https://evil.example"}) == 403
                assert rgb_status({"Host": "attacker.example:17420"}) == 421
                assert rgb_state.packets == before_pkts, "RGB bridge acted on a refused request"
                assert rgb_status({"Origin": "null"}) == 200 and rgb_status({"Origin": "https://0123456789abcdef.localhost"}) == 200
                # Pages can never read bridge status / device names (no CORS on GET; minimal POST body for browsers)
                req = urllib.request.Request(rgb_url.replace("/rgb", "/health"), headers={"Origin": "null"})
                with urllib.request.urlopen(req, timeout=2.0 * SLOW) as res:
                    assert res.headers.get("Access-Control-Allow-Origin") is None, "Bridge status must not be CORS-readable"
                req = urllib.request.Request(rgb_url, data=b'{"main":[1,2,3]}', method="POST", headers={"Content-Type": "text/plain", "Origin": "null"})
                with urllib.request.urlopen(req, timeout=2.0 * SLOW) as res:
                    assert set(json.loads(res.read().decode("utf-8"))) == {"ok", "stale", "state"}, "Browser POST response leaks bridge details"
                bridge_mod_check = importlib.util.module_from_spec(importlib.util.spec_from_file_location("b2", RGB_DIR / "dojutsu_rgb_bridge.py"))
                importlib.util.spec_from_file_location("b2", RGB_DIR / "dojutsu_rgb_bridge.py").loader.exec_module(bridge_mod_check)
                assert not bridge_mod_check.is_allowed_origin("null", frozenset(), allow_null=False), "--strict-origin must refuse null"
                # 5) Day/Night after a restart: a stale saved eye/lock must not survive into the other phase,
                #    and a click leaves the scheduled eye to resume the playlist
                hpage.evaluate("""() => window.DOJUTSU.applyConfig({ playlist: ['gojo-six-eyes', 'sukuna', 'geass'], dayNightMode: true,
              dayStartHour: 0, nightStartHour: 0, dayEye: 'byakugan', nightEye: 'rinne-sharingan' })""")
                hpage.wait_for_timeout(450 * SLOW)
                hpage.evaluate("""() => { const st = JSON.parse(localStorage.getItem('dojutsu_studio_v1')); st.lock = 'rinne-sharingan';
              localStorage.setItem('dojutsu_studio_v1', JSON.stringify(st)); }""")
                hpage.reload(wait_until="domcontentloaded")
                hpage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                dn = hpage.evaluate("""() => { const D = window.DOJUTSU; const shown = D.state.curEntry.eye.id;
              D.click(640, 360); return { shown, afterClick: D.state.curEntry.eye.id, locked: D.cfg.singleLock }; }""")
                assert dn["shown"] == "byakugan" and dn["afterClick"] in ("gojo-six-eyes", "sukuna", "geass") and dn["locked"] is None, f"Day/Night restart bug: {dn}"
                hpage.evaluate("() => window.DOJUTSU.applyConfig({ dayNightMode: false })")
                # 6) Screen saver mode: reads saved settings, never writes them, and signals the .scr through the title on input
                hpage.goto(studio_url + "?screensaver=1", wait_until="domcontentloaded")
                hpage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                before_store = hpage.evaluate("() => localStorage.getItem('dojutsu_studio_v1')")
                hpage.evaluate("() => { window.DOJUTSU.setEye('kurama', true); window.DOJUTSU.prop('glow', 12); }")
                hpage.wait_for_timeout(450 * SLOW)
                title_before = hpage.title()
                cursor_hidden = hpage.evaluate("() => getComputedStyle(document.body).cursor === 'none' && getComputedStyle(document.querySelector('canvas')).cursor === 'none'")
                hpage.keyboard.press("a")
                scr = {"titleBefore": title_before, "titleAfter": hpage.title(), "cursorHidden": cursor_hidden,
                       "storeUnchanged": hpage.evaluate("() => localStorage.getItem('dojutsu_studio_v1')") == before_store}
                assert scr["titleBefore"] != "DOJUTSU_SCR_EXIT" and scr["titleAfter"] == "DOJUTSU_SCR_EXIT" and scr["storeUnchanged"] and scr["cursorHidden"], f"Screen saver mode failed: {scr}"
                # 7) Names that exist on every JS object ("constructor", "__proto__") from a link or a config file can't break
                #    the page (it used to stop loading, and kept failing after a reload because the value was saved)
                hpage.goto(studio_url + "?charset=constructor&dual=1&second=constructor&atmo=constructor&preset=__proto__&eye=constructor",
                           wait_until="domcontentloaded")
                hpage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                hpage.wait_for_timeout(450 * SLOW)
                proto_url = hpage.evaluate("""() => { const c = window.DOJUTSU.cfg;
              return { charset: c.charset, second: c.secondEye, atmo: c.atmosphere, playlist: c.playlist.length }; }""")
                hpage.goto(studio_url, wait_until="domcontentloaded")
                hpage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                proto_cfg = hpage.evaluate("""() => {
              const D = window.DOJUTSU;
              D.applyConfig(JSON.parse('{"__proto__": {"polluted": 1}, "charset": "toString", "favorites": ["constructor"],' +
                ' "customScenes": {"__proto__": {"eye": "itachi-ms"}, "constructor": {"eye": "kurama"}},' +
                ' "presets": {"__proto__": ["itachi-ms"], "hasOwnProperty": ["byakugan"]}}'));
              const out = { polluted: ({}).polluted !== undefined, charset: D.cfg.charset, favorites: D.cfg.favorites.length,
                scenes: Object.keys(D.cfg.customScenes).sort().join(','), customPreset: (D.cfg.presets.hasOwnProperty || []).length };
              D.applyScene('constructor'); out.sceneApplied = D.state.curEntry.eye.id === 'kurama';
              const nameIn = document.getElementById('scene-name'); D.openConfig(true);
              nameIn.value = '__proto__'; document.getElementById('btn-save-scene').click();
              out.savedProtoName = Object.prototype.hasOwnProperty.call(D.cfg.customScenes, '__proto__');
              D.openConfig(false); D.resetDefaults();
              return out;
            }""")
                assert (proto_url["charset"] == "ascii" and proto_url["second"] == "mirror" and proto_url["atmo"] == "rain"
                        and proto_url["playlist"] >= 1 and not herrors), f"Prototype-name URL broke the page: {proto_url} {herrors}"
                assert (not proto_cfg["polluted"] and proto_cfg["charset"] == "ascii" and proto_cfg["favorites"] == 0
                        and proto_cfg["scenes"] == "__proto__,constructor" and proto_cfg["customPreset"] == 1
                        and proto_cfg["sceneApplied"] and proto_cfg["savedProtoName"]), f"Prototype-name config handling failed: {proto_cfg}"
                assert not herrors, "Runtime errors in host hydration tests:\n" + "\n".join(herrors)
                notes.append("HOST OK: Lively file-order hydration | Studio<->host last-write-wins across restart | Now-Playing null | WE audio >1.0 | FPS cap")
                notes.append("UX OK: shortcuts vs typing/focus & keyboard layouts | prototype-name URLs & configs | playlist row removal | Day/Night clicks & restart | inline scenes | percent units | dual-eye master switch | screen saver mode | RGB CSRF/rebinding/read refused")
                hctx.close()

                # ---- Test H: host eye controls resolve the same live, after a restart with storage and without it ----
                eye_js = "() => { const D = window.DOJUTSU; return { left: D.state.curEntry.eye.id, right: D.cfg.dualEye ? D.cfg.secondEye : null }; }"
                # Same host values as at the end of the live session, in Lively's file order
                replay_js = """async () => {
              const send = (k, v) => window.livelyPropertyListener(k, v);
              send('preset', 2); send('singleEye', 5); send('dualEye', true); send('dualPreset', 1); send('secondEye', 3);
              await new Promise(r => setTimeout(r, 200));
            }"""
                eerrors: list[str] = []

                def fresh_page(ctx_):
                    def attach(p_):
                        p_.on("pageerror", lambda e: eerrors.append(f"pageerror: {e}"))
                        p_.on("console", lambda m: eerrors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
                    p = open_page(ctx_, studio_url, attach)
                    p.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                    return p

                ectx = browser.new_context(viewport={"width": 1280, "height": 720})
                epage = fresh_page(ectx)
                live = epage.evaluate("""async () => {
              const send = (k, v) => window.livelyPropertyListener(k, v);
              const D = window.DOJUTSU, out = {};
              // Lively file order with a locked eye and a combo: the combo sets both eyes (startup used to give Itachi + Rinnegan)
              send('preset', 1); send('singleEye', 4); send('dualEye', true); send('dualPreset', 1); send('secondEye', 0);
              await new Promise(r => setTimeout(r, 200));
              out.hydrated = D.state.curEntry.eye.id === 'sasuke-ems' && D.cfg.secondEye === 'sasuke-rinnegan';
              send('secondEye', 3);   // the combo owns the right eye
              out.rightKept = D.cfg.secondEye === 'sasuke-rinnegan';
              send('singleEye', 5);   // ... and the left eye while dual-eye mode is on
              out.leftKept = D.state.curEntry.eye.id === 'sasuke-ems';
              send('dualEye', false); // single-eye mode: the locked eye (#5 = Sasuke Mangekyo) takes the stage
              out.lockShown = D.state.curEntry.eye.id === 'sasuke-ms';
              send('preset', 2);      // a new click playlist never unpins the locked eye (it used to jump to the first eye)
              out.presetKeepsLock = D.state.curEntry.eye.id === 'sasuke-ms' && D.cfg.singleLock === 'sasuke-ms';
              send('dualEye', true);  // back to the combo
              out.comboBack = D.state.curEntry.eye.id === 'sasuke-ems' && D.cfg.secondEye === 'sasuke-rinnegan';
              return out;
            }""")
                assert all(live.values()), f"Host eye precedence (live) failed: {live}"
                live_eyes = epage.evaluate(eye_js)
                epage.wait_for_timeout(450 * SLOW)
                # Restart with storage (Lively "Disk cache" on, or Wallpaper Engine): unchanged values keep the same screen
                epage.reload(wait_until="domcontentloaded")
                epage.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                epage.evaluate(replay_js)
                kept_eyes = epage.evaluate(eye_js)
                # Restart without storage (Lively's default "Disk cache" off = a new profile) must show the same eyes
                nctx = browser.new_context(viewport={"width": 1280, "height": 720})
                npage = fresh_page(nctx)
                npage.evaluate(replay_js)
                fresh_eyes = npage.evaluate(eye_js)
                assert live_eyes == kept_eyes == fresh_eyes == {"left": "sasuke-ems", "right": "sasuke-rinnegan"}, \
                    f"Live vs restart mismatch: live={live_eyes} kept={kept_eyes} fresh={fresh_eyes}"
                nctx.close()
                ectx.close()
                # Wallpaper Engine keeps its profile: never show the Lively note there
                wctx = browser.new_context(viewport={"width": 1280, "height": 720})
                wpage = fresh_page(wctx)
                we_note_hidden = wpage.evaluate("""() => {
              window.wallpaperPropertyListener.applyUserProperties({ glow: { value: 60 } });
              window.DOJUTSU.openConfig(true);
              return document.getElementById('host-note').hidden;
            }""")
                assert we_note_hidden, "Lively-only host note shown under Wallpaper Engine"
                wctx.close()
                assert not eerrors, "Runtime errors in host eye precedence tests:\n" + "\n".join(eerrors)
                notes.append("HOST EYES OK: combo > lock > playlist identical live, after restart with storage and with a fresh profile")
                notes.append(check_lively_notes(browser, studio_url))

            if "settings" in parts:
                # ---- Test I: resilience and pacing (GPU reset, shared storage, links, panel, frame pacing, reduced motion) ----
                ierrors: list[str] = []

                def i_page(ctx_, url):
                    p = open_page(ctx_, url, lambda p_: p_.on("pageerror", lambda e: ierrors.append(f"pageerror: {e}")))
                    p.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                    return p

                ictx = browser.new_context(viewport={"width": 960, "height": 540})
                ip = i_page(ictx, studio_url)
                # 1) A lost and restored WebGL context still switches eyes (the shader extension belongs to the old context)
                gpu = ip.evaluate("""async () => {
              const D = window.DOJUTSU, ext = document.getElementById('c').getContext('webgl2').getExtension('WEBGL_lose_context');
              if(!ext) return {skipped: true};
              ext.loseContext();
              await new Promise(r => setTimeout(r, 200));
              D.setEye('soul-king', false);            // must not throw while the context is lost
              ext.restoreContext();
              await new Promise(r => setTimeout(r, 400));
              D.setEye('rinnegan', false);
              const t0 = performance.now();
              while(D.state.morph < 0.999 && performance.now() - t0 < 6000) await new Promise(r => setTimeout(r, 100));
              return {morph: D.state.morph, eye: D.state.curEntry.eye.id, running: D._stats().running};
            }""")
                assert gpu.get("skipped") or (gpu["morph"] >= 0.999 and gpu["eye"] == "rinnegan" and gpu["running"]), f"Eye switch after a GPU context restore failed: {gpu}"
                # A context the browser never gives back: the page loads again every time, but not more often than the set gap,
                # and a hidden page waits until it is shown (phones drop the context of hidden pages). Short times for the test.
                def quick(route):
                    body = route.fetch().text()
                    for old, new in (("GL_RELOAD_GAP = 60000", "GL_RELOAD_GAP = 2500"), ("setTimeout(glRecover, 5000)", "setTimeout(glRecover, 300)"),
                                     ("setTimeout(glRecover, 1500)", "setTimeout(glRecover, 300)")):
                        assert body.count(old) == 1, f"Recovery code changed: {old}"
                        body = body.replace(old, new)
                    route.fulfill(body=body, content_type="text/html; charset=utf-8")
                lctx = browser.new_context(viewport={"width": 480, "height": 270})
                lctx.route("**/index.html*", quick)
                lost = i_page(lctx, studio_url)
                lose = "() => { window.__old = true; const x = document.getElementById('c').getContext('webgl2').getExtension('WEBGL_lose_context'); if(x) x.loseContext(); return Boolean(x); }"
                back = "() => !window.__old && Boolean(window.DOJUTSU && window.DOJUTSU._stats) && window.DOJUTSU._stats().running && !document.getElementById('c').getContext('webgl2').isContextLost()"
                if lost.evaluate(lose):
                    starts = []
                    for n in range(2):
                        if n: lost.evaluate(lose)
                        lost.wait_for_function(back, timeout=15000 * SLOW)
                        starts.append(lost.evaluate("() => performance.timeOrigin"))
                    assert starts[1] - starts[0] > 2300, f"The page was loaded again too soon after a lost context: {starts}"
                    hide = "(h) => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => h}); document.dispatchEvent(new Event('visibilitychange')); }"
                    lost.wait_for_timeout(2600); lost.evaluate(hide, True); lost.evaluate(lose); lost.wait_for_timeout(900 * SLOW)
                    assert lost.evaluate("() => window.__old === true"), "A hidden page was loaded again"
                    lost.evaluate(hide, False)
                    lost.wait_for_function(back, timeout=15000 * SLOW)
                    lost.wait_for_timeout(2600); lost.evaluate("() => window.DOJUTSU._setPaused(true)"); lost.evaluate(lose); lost.wait_for_timeout(900 * SLOW)
                    assert lost.evaluate("() => window.__old === true"), "A page the host has paused was loaded again"
                    lost.evaluate("() => window.DOJUTSU._setPaused(false)")
                    lost.wait_for_function(back, timeout=15000 * SLOW)
                lctx.close()
                # 2) Two instances sharing storage keep each other's changes
                ip.evaluate("() => { localStorage.clear(); }")
                ip.reload(wait_until="domcontentloaded"); ip.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                ip2 = i_page(ictx, studio_url)
                # Both pages start with no saved data, so each runs its first-run config.json load; wait until both are idle
                for page_ in (ip, ip2):
                    page_.wait_for_function("() => !window.DOJUTSU._stats().configLoading", timeout=10000 * SLOW)
                ip.evaluate("() => { window.DOJUTSU.prop('glow', 20); window.DOJUTSU.applyConfig({customScenes: {'Desk A': {eye: 'kurama', glow: 30}}}); }")
                stored_js = "() => { const s = JSON.parse(localStorage.getItem('dojutsu_studio_v1') || 'null'); return s && s.cfg; }"
                ip.wait_for_function("() => { const s = JSON.parse(localStorage.getItem('dojutsu_studio_v1') || 'null'); return !!(s && s.cfg.glow === 20 && s.cfg.customScenes['Desk A']); }", timeout=10000 * SLOW)
                idx_before = ip2.evaluate("() => window.DOJUTSU.state.plIdx")
                ip2.evaluate("() => window.DOJUTSU.click(480, 270)")
                ip2.wait_for_function(f"() => {{ const s = JSON.parse(localStorage.getItem('dojutsu_studio_v1') || 'null'); return !!(s && s.idx !== {idx_before}); }}", timeout=10000 * SLOW)
                stored = ip.evaluate(stored_js)
                assert stored["glow"] == 20 and "Desk A" in stored["customScenes"], f"A second instance overwrote saved changes: glow={stored['glow']} scenes={list(stored['customScenes'])}"
                ip2.close()
                # 3) A shared link shows its look but does not replace the saved settings
                ip.goto(studio_url + "?eye=kurama&atmo=bloodmoon&hud=false", wait_until="domcontentloaded")
                ip.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                linked = ip.evaluate("() => ({eye: window.DOJUTSU.state.curEntry.eye.id, atmo: window.DOJUTSU.cfg.atmosphere, hud: window.DOJUTSU.cfg.hud})")
                ip.wait_for_timeout(500 * SLOW)
                ip.goto(studio_url, wait_until="domcontentloaded")
                ip.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                plain = ip.evaluate("() => ({atmo: window.DOJUTSU.cfg.atmosphere, hud: window.DOJUTSU.cfg.hud, glow: Math.round(window.DOJUTSU.cfg.glow * 100)})")
                assert linked == {"eye": "kurama", "atmo": "bloodmoon", "hud": False}, f"URL parameters not applied: {linked}"
                assert plain == {"atmo": "rain", "hud": True, "glow": 20}, f"A shared link changed the saved settings: {plain}"
                # "Copy link to this look": the link opens the same look for a visitor with other settings and leaves those alone
                look_js = """() => { const D = window.DOJUTSU, c = D.cfg, s = D.state; return [s.curEntry.eye.id, s.main.map(v => v.toFixed(3)).join(), s.hot.map(v => v.toFixed(3)).join(),
              c.density, c.glow, c.spinSpeed, c.hud, c.hudPos, c.bg, c.offsetX, c.offsetY, c.eyeScale, c.dualEye, c.secondEye, c.eyeGap, c.atmosphere, c.behavior, c.charset,
              c.mangaFilter, c.showClock, c.clockPos, c.clock12h, c.jutsuOverride, c.dayNightMode, c.mediaTheme]; }"""
                looks = [
                    {"atmosphere": "embers", "glow": 90, "density": 10, "dualEye": True, "secondEye": "mirror"},
                    {"dualEye": True, "secondEye": "rinnegan", "eyeGap": 60, "charset": "katakana", "eyeScale": 85, "offsetX": -12, "offsetY": 7, "useEyeTheme": False, "theme": "gold"},
                    {"customColorEnabled": True, "customMainColor": "#12ab9f", "customHotColor": "#fedcba", "showClock": True, "clockPos": "top-left", "clock12h": True, "hudPos": "bottom-right",
                     "background": False, "mangaFilter": True, "behavior": "predator", "spinSpeed": 40, "jutsuOverride": 32},
                    {"showHud": False},
                ]
                ictx.grant_permissions(["clipboard-read", "clipboard-write"])
                for eye_, look in zip(("shion", "kurama", "itachi-ms", "jougan"), looks):
                    ip.goto(studio_url + "?embed=1", wait_until="domcontentloaded")
                    ip.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                    ip.evaluate("([eye, look]) => { const D = window.DOJUTSU; D.resetDefaults(); D.applyConfig(look); D.setEye(eye, true); D.openConfig(true); document.getElementById('btn-share').click(); }", [eye_, look])
                    sent = ip.evaluate(look_js)
                    link = ip.evaluate("() => document.getElementById('share-url').value")
                    ip.wait_for_function("(l) => navigator.clipboard.readText().then(t => t === l)", arg=link, timeout=5000 * SLOW)
                    assert link.startswith("https://myasincavdar.github.io/dojutsu-ascii-wallpaper-studio/dojutsu-studio/index.html?eye=" + eye_ + "&look=1"), f"Link to the look: {link}"
                    assert len(link) < 420, f"Link to the look is too long: {link}"
                    # The visitor: every shared setting has another value, and this eye has its own color and speed in the playlist
                    visitor = {"playlist": [{"eye": eye_, "theme": "tenseigan", "spinSpeed": 250}, "byakugan"], "glow": 33, "density": 16, "dualEye": True, "secondEye": "kaneki", "eyeGap": 30, "eyeScale": 120,
                               "atmosphere": "bloodmoon", "charset": "binary", "customColorEnabled": True, "customMainColor": "#00ff00", "showClock": True, "clockPos": "top-right", "hudPos": "bottom-left",
                               "dayNightMode": True, "mangaFilter": True, "background": False, "offsetX": 20, "behavior": "hypnotic", "jutsuOverride": 5, "spinSpeed": 210, "schemaVersion": 3}
                    ip.goto(studio_url + "?manual=1", wait_until="domcontentloaded")
                    ip.evaluate("(cfg) => localStorage.setItem('dojutsu_studio_v1', JSON.stringify({schemaVersion: 3, idx: 1, cfg}))", visitor)
                    ip.goto(studio_url + link[link.index("?"):], wait_until="domcontentloaded")
                    ip.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                    got = ip.evaluate(look_js)
                    assert got == sent, f"The link shows another look: {link}\n  sent {sent}\n  got  {got}"
                    ip.wait_for_timeout(400 * SLOW)
                    kept = ip.evaluate(stored_js)
                    assert all(kept[k] == visitor[k] for k in ("glow", "density", "atmosphere", "secondEye", "customMainColor", "dayNightMode")), f"Opening a link changed the visitor's saved settings: {kept}"
                # 4) The closed panel is out of the tab order; [C] CONFIG stays available with the title hidden
                panel_state = ip.evaluate("""() => {
              const D = window.DOJUTSU, panel = document.getElementById('panel'), btn = document.getElementById('cfg-btn');
              const closedInert = panel.inert === true && getComputedStyle(panel).visibility === 'hidden';
              D.prop('showHud', false);
              const btnShown = getComputedStyle(btn).display !== 'none';
              D.openConfig(true);
              const openOk = panel.inert === false && btn.getAttribute('aria-expanded') === 'true';
              D.openConfig(false); D.prop('showHud', true);
              return {closedInert, btnShown, openOk};
            }""")
                assert all(panel_state.values()), f"Panel accessibility state wrong: {panel_state}"
                ictx.close()
                check_everyday_use(browser, studio_url)
                check_android_pages(browser, studio_url)
                # 5) Frame pacing on a simulated 144 Hz display (timers and animation frames on a virtual clock)
                pctx = browser.new_context(viewport={"width": 320, "height": 180})
                pctx.add_init_script(FAKE_CLOCK)
                pp = i_page(pctx, studio_url + "?embed=1")
                pacing = pp.evaluate("""() => {
              const D = window.DOJUTSU, out = {};
              // Only the number of rendered frames is measured. Hundreds of real frames drawn at once would queue up
              // in a software GPU for minutes and stall the next page, so the draw calls do nothing here.
              const proto = WebGL2RenderingContext.prototype, NOOP = ['drawArrays', 'drawElements', 'drawArraysInstanced', 'drawElementsInstanced', 'clear', 'blitFramebuffer'];
              const saved = Object.fromEntries(['generateMipmap', ...NOOP].map(k => [k, proto[k]]));
              for(const [hz, fps] of [[144, 60], [144, 30], [165, 60], [75, 30]]){
                D.prop('fps', fps);
                let renders = 0;
                proto.generateMipmap = function(){ renders++; };
                NOOP.forEach(k => { proto[k] = function(){}; });
                D._setPaused(true); window.__fake = true; window.__q = []; window.__timers = []; window.__now = 1000; D._setPaused(false);
                let wake = 0;
                for(let i = 1; i <= hz * 4; i++){
                  const vs = 1000 + i * 1000 / hz;
                  for(;;){ window.__timers.sort((a, b) => a[1] - b[1]); const t = window.__timers[0]; if(!t || t[1] > vs) break; window.__timers.shift(); window.__now = t[1]; t[2](); }
                  window.__now = vs; const q = window.__q; window.__q = []; if(q.length) wake++; q.forEach(([, cb]) => cb(vs));
                }
                Object.assign(proto, saved);
                D._setPaused(true); window.__fake = false; D._setPaused(false);
                out[hz + 'Hz/' + fps] = [renders / 4, wake / 4];
              }
              return out;
            }""")
                for key, (fps_seen, wakeups) in pacing.items():
                    limit = int(key.split("/")[1])
                    assert abs(fps_seen - limit) <= 1.0 and wakeups < int(key.split("Hz")[0]), f"Frame pacing {key}: {fps_seen} FPS, {wakeups} wake-ups/s"
                pctx.close()
                # 6) Reduce motion: no automatic or 4-click glitch, softer flashes and shake
                rctx = browser.new_context(viewport={"width": 640, "height": 360}, reduced_motion="reduce")
                rp = i_page(rctx, studio_url)
                reduced = rp.evaluate("""() => {
              const D = window.DOJUTSU;
              D.state.nextMicroGlitch = 0; D.step(0.05);
              const auto = D.state.glitchPeak;
              for(let i = 0; i < 5; i++) D.click(320, 180);
              return {auto, clicks: D.state.glitchPeak};
            }""")
                assert reduced == {"auto": 0, "clicks": 0}, f"Reduced motion still glitches: {reduced}"
                rctx.close()
                # 7) "Glitch effect" off: none of the four ways starts one, and the picture is the same as before when it is on
                gctx = browser.new_context(viewport={"width": 640, "height": 360})
                gp = i_page(gctx, studio_url)
                glitch = gp.evaluate("""async (slow) => {
              const D = window.DOJUTSU, S = D.state, out = {}, rest = () => { S.glitchUntil = -1; S.glitchPeak = 0; S.nextMicroGlitch = 1e9; S.clicks.length = 0; };
              // The eye changes once its shader is ready, so wait for the start of a glitch before its strength is read
              const level = async () => { for(let i = 0; i < 100 * slow && !(S.glitchUntil > S.t); i++){ D.step(0.02); await new Promise(r => setTimeout(r, 20)); } D.step(0.02); return D._stats().glitch > 0; };
              const ways = {auto: () => { S.nextMicroGlitch = 0; }, eye: () => D.click(320, 180), clicks: () => { for(let i = 0; i < 5; i++) D.click(320, 180); },
                key: () => dispatchEvent(new KeyboardEvent('keydown', {key: 'g', code: 'KeyG'}))};
              for(const on of [true, false]){ D.prop('glitchOn', on); out[on] = []; for(const [n, go] of Object.entries(ways)){ rest(); go(); if(await level()) out[on].push(n); } }
              out.box = document.getElementById('chk-glitch').checked; document.getElementById('chk-glitch').click(); out.cfg = D.cfg.glitchOn; return out;
            }""", SLOW)
                assert glitch["true"] == ["auto", "eye", "clicks", "key"] and glitch["false"] == [], f"Glitch effect switch: {glitch}"
                assert glitch["box"] is False and glitch["cfg"] is True, f"Glitch effect switch in the Studio: {glitch}"
                gctx.close()
                assert not ierrors, "Runtime errors in resilience tests:\n" + "\n".join(ierrors)
                notes.append("RESILIENCE OK: GPU context restore and reload after every loss | shared storage merge | links don't persist | closed panel inert | "
                             f"pacing {', '.join(f'{k}={v[0]:g}fps' for k, v in pacing.items())} | reduced motion")

            if "jutsu" in parts:
                # ---- Test J: every jutsu compiles, shows on screen while it runs and ends cleanly ----
                jerrors: list[str] = []
                jctx = browser.new_context(viewport={"width": 640, "height": 360})
                jp = jctx.new_page()
                jp.on("pageerror", lambda e: jerrors.append(f"pageerror: {e}"))
                jp.on("console", lambda m: jerrors.append(m.text) if m.type in ("error", "warning") else None)
                jp.goto(f"{studio_url}?manual=1&eye=itachi-ms", wait_until="domcontentloaded")
                jp.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                studio_html = (STUDIO_DIR / "index.html").read_text(encoding="utf-8")
                jutsu_ids = [j for j in BUILD.parse_js_array(studio_html, "LIVELY_JUTSU_OVERRIDES", numeric=True) if j]

                def j_shot():
                    with Image.open(io.BytesIO(jp.screenshot(type="png"))) as im:
                        return im.convert("L").resize((160, 90))

                def j_diff(a, b):
                    # mean absolute difference per pixel (0-255)
                    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]

                jfail = []
                for jid in jutsu_ids:
                    jp.evaluate("""(jid) => { const D = window.DOJUTSU; D.resetDefaults();
                  D.applyConfig({jutsuEnabled: true, jutsuOverride: jid}); D.setEye('itachi-ms', true);
                  for(let i = 0; i < 10; i++) D.step(1 / 30); }""", jid)
                    base = j_shot()
                    started = jp.evaluate("""async () => { const D = window.DOJUTSU; D.castJutsu();
                  // A jutsu with a picture waits until it is decoded, in real time
                  for(let i = 0; i < 2000 && D._stats().jutsu.waiting; i++){ D.step(1e-4); await new Promise(r => setTimeout(r, 5)); }
                  for(let i = 0; i < 30 && !D._stats().jutsu.running; i++) D.step(1 / 30);
                  return D._stats().jutsu; }""")
                    dur = jp.evaluate("() => window.DOJUTSU.state.jutsuDur")
                    jp.evaluate("(n) => { for(let i = 0; i < n; i++) window.DOJUTSU.step(1 / 30); }", round(dur * 0.55 * 30))
                    mid = j_shot()
                    jp.evaluate("(n) => { for(let i = 0; i < n; i++) window.DOJUTSU.step(1 / 30); }", round(dur * 0.45 * 30) + 30)
                    end = jp.evaluate("() => ({jutsu: window.DOJUTSU.state.jutsu, s: window.DOJUTSU._stats().jutsu})")
                    visible = j_diff(base, mid)
                    if not (started["running"] and started["type"] == jid and started["programs"].get(str(jid)) == "ready"):
                        jfail.append(f"{jid}: did not start ({started})")
                    elif visible < 2.0:
                        jfail.append(f"{jid}: barely visible (mean difference {visible:.2f})")
                    elif end["jutsu"] != 0 or end["s"]["running"]:
                        jfail.append(f"{jid}: did not end ({end})")
                # The Izanagi eyes cast Izanagi, the other eyes cycle through their own list
                cycle = jp.evaluate("""() => { const D = window.DOJUTSU; D.resetDefaults(); D.applyConfig({jutsuEnabled: true});
              D.setEye('itachi-ms', true); const seen = [];
              for(let i = 0; i < 4; i++){ D.castJutsu(); seen.push(D.state.jutsuType); for(let k = 0; k < 200; k++) D.step(1 / 30); }
              return seen; }""")
                # J always casts; right-click only when the option ("Jutsu on right-click") is on
                jp.evaluate("() => { const D = window.DOJUTSU; D.resetDefaults(); D.setEye('itachi-ms', true); for(let k = 0; k < 200; k++) D.step(1 / 30); }")
                jp.mouse.click(320, 180, button="right")
                right_off = jp.evaluate("() => window.DOJUTSU._stats().jutsu.running || window.DOJUTSU._stats().jutsu.waiting")
                jp.keyboard.press("j")
                j_off = jp.evaluate("() => ({on: window.DOJUTSU.cfg.jutsuEnabled, type: window.DOJUTSU.state.jutsuType, run: window.DOJUTSU._stats().jutsu.running || window.DOJUTSU._stats().jutsu.waiting})")
                # Wallpaper Engine passes no right-click or wheel: with the option on, holding the left button casts and a short
                # click switches the eye on release; dragging the panel scrolls it
                jp.evaluate("() => { const D = window.DOJUTSU; D.resetDefaults(); D.applyConfig({jutsuEnabled: true}); D.setEye('itachi-ms', true); for(let k = 0; k < 200; k++) D.step(1 / 30); }")
                jp.mouse.move(320, 180); jp.mouse.down(); jp.wait_for_timeout(700); jp.mouse.up()
                hold = jp.evaluate("() => ({run: window.DOJUTSU._stats().jutsu.running || window.DOJUTSU._stats().jutsu.waiting, eye: window.DOJUTSU.state.curEntry.eye.id})")
                jp.evaluate("() => { const D = window.DOJUTSU; D.stopJutsu ? D.stopJutsu() : 0; for(let k = 0; k < 300; k++) D.step(1 / 30); }")
                jp.mouse.click(320, 180)
                tap = jp.evaluate("() => ({run: window.DOJUTSU._stats().jutsu.waiting, eye: window.DOJUTSU.state.curEntry.eye.id})")
                # Without clicks: no new eye, no shock wave and no jutsu by click, long press or right-click; the keys still work
                jp.evaluate("() => { const D = window.DOJUTSU; D.resetDefaults(); D.applyConfig({clickOn: false, jutsuEnabled: true}); D.setEye('itachi-ms', true); for(let k = 0; k < 400; k++) D.step(1 / 30); }")
                state = "() => ({eye: window.DOJUTSU.state.curEntry.eye.id, shocks: window.DOJUTSU.state.shocks.length, run: window.DOJUTSU._stats().jutsu.running || window.DOJUTSU._stats().jutsu.waiting})"
                shocks = jp.evaluate(state)["shocks"]
                jp.mouse.click(320, 180); jp.mouse.click(320, 180, button="right")
                jp.mouse.down(); jp.wait_for_timeout(700); jp.mouse.up()
                no_clicks = [jp.evaluate(state)]
                jp.keyboard.press("j"); no_clicks.append(jp.evaluate(state))
                jp.keyboard.press("Space"); no_clicks.append(jp.evaluate(state))
                # The Jutsu switch turns every way of casting off, J included
                jp.evaluate("() => { const D = window.DOJUTSU; D.resetDefaults(); D.applyConfig({jutsuOn: false}); for(let k = 0; k < 400; k++) D.step(1 / 30); }")
                jp.keyboard.press("j")
                off_all = jp.evaluate("() => window.DOJUTSU._stats().jutsu.running || window.DOJUTSU._stats().jutsu.waiting")
                # Automatic jutsu: casts on its own at the chosen interval, also with clicks off, one cast after the other, and
                # never with the Jutsu switch off. A cast by hand starts the count again.
                timer = jp.evaluate("""() => { const D = window.DOJUTSU, S = D.state, out = {}; let at = [], t = 0; const step = (s) => { for(let k = 0; k < s * 10; k++){ t += 0.1; D.step(0.1); } };
              D.resetDefaults(); const u = D.on('jutsuCast', () => at.push(+t.toFixed(1))); D.setEye('itachi-ms', true); step(30); out.off = at.length;
              D.applyConfig({jutsuAutoSeconds: 10, clickOn: false}); t = 0; step(33); out.at = at;
              D.prop('jutsuOn', false); D.prop('jutsuOn', true); at = []; t = 0; step(6); D.castJutsu(); step(8); out.byHand = at;
              at = []; D.prop('jutsuOn', false); step(25); out.jutsuOff = at.length; D.prop('jutsuOn', true);
              out.limits = [3, 99999, 0, 'x'].map(v => { D.applyConfig({jutsuAutoSeconds: v}); return D.cfg.jutsuAuto; });
              out.host = [1, 5, 0].map(v => { D.prop('jutsuAuto', v); return D.cfg.jutsuAuto; }); u(); return out; }""")
                # Reading a pixel waits until the GPU has drawn the thousands of frames of this test; before that the browser shows no new ones
                jp.evaluate("() => { window.DOJUTSU.applyConfig({jutsuOn: true}); const gl = document.querySelector('canvas').getContext('webgl2'); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); }")
                jp.keyboard.press("c")
                # wait until the panel has slid fully in
                jp.wait_for_function("() => { const r = document.getElementById('panel').getBoundingClientRect(); return Math.abs(r.right - innerWidth) < 1.5; }", timeout=4000 * SLOW)
                spot = jp.evaluate("""() => { const b = document.querySelector('#panel .p-body');
              const t = [...b.querySelectorAll('.sec-title, .cat-lbl')].map(e => e.getBoundingClientRect()).find(r => r.top > 200 && r.bottom < 340);
              return t ? {x: t.left + 20, y: t.top + t.height / 2} : null; }""")
                dragged = None
                if spot:
                    jp.mouse.move(spot["x"], spot["y"]); jp.mouse.down()
                    for k in range(1, 11): jp.mouse.move(spot["x"], spot["y"] - 15 * k)
                    jp.mouse.up()
                    dragged = jp.evaluate("() => document.querySelector('#panel .p-body').scrollTop")
                # Section tabs and page buttons move the panel with clicks alone
                jp.evaluate("() => { document.querySelector('#panel .p-body').scrollTop = 0; }")
                jp.click("#p-down"); jp.wait_for_timeout(600)
                paged = jp.evaluate("() => document.querySelector('#panel .p-body').scrollTop")
                jp.click("#p-nav .p-tab:last-child")
                try:
                    jp.wait_for_function("() => document.querySelector('#p-nav .p-tab.act').textContent === 'EXPORT'", timeout=4000 * SLOW)
                except Exception:
                    pass
                tabbed = jp.evaluate("() => document.querySelector('#p-nav .p-tab.act').textContent")
                # The playlist's own rail: ▼ steps down, a click near the bottom of the track jumps to the end
                jp.click("#p-nav .p-tab:nth-child(2)")
                jp.evaluate("() => { document.getElementById('pl-list').scrollTop = 0; }")
                jp.wait_for_timeout(200)
                rail_ok = jp.evaluate("() => ({hidden: document.querySelector('#pl-list + .rail').hidden, items: document.getElementById('pl-list').children.length})")
                if not rail_ok["hidden"]:
                    jp.click("#pl-list + .rail .rail-btn:last-child"); jp.wait_for_timeout(600)
                    rail_ok["stepped"] = jp.evaluate("() => document.getElementById('pl-list').scrollTop")
                    th = jp.evaluate("() => document.querySelector('#pl-list + .rail .rail-track').clientHeight")
                    jp.click("#pl-list + .rail .rail-track", position={"x": 7, "y": th - 1}); jp.wait_for_timeout(200)
                    rail_ok["end"] = jp.evaluate("() => { const b = document.getElementById('pl-list'); return b.scrollHeight - b.clientHeight - b.scrollTop; }")
                jp.keyboard.press("Escape")
                # The [C] hint shows only where keys reach the page: none from Wallpaper Engine until a key arrives
                lp = jctx.new_page()
                lp.goto(f"{studio_url}?manual=1", wait_until="domcontentloaded")
                lp.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                label = lambda: lp.evaluate("() => document.getElementById('cfg-btn').textContent")
                labels = [label()]
                lp.evaluate("() => document.querySelector('#p-nav .p-tab:last-child').click()")   # the capture buttons are in this tab
                hidden = "() => ['btn-mic', 'btn-export', 'btn-snap4k', 'btn-ascii-txt'].map(id => getComputedStyle(document.getElementById(id).closest('.host-hide')).display === 'none')"
                shown_in_browser = lp.evaluate(hidden)
                lp.evaluate("() => window.wallpaperPropertyListener.applyUserProperties({showHud: {value: true}})")
                labels.append(label())
                hidden_in_host = lp.evaluate(hidden)
                lp.keyboard.press("Shift")
                labels.append(label())
                jctx.close()
                assert labels == ["[C] CONFIG", "CONFIG", "[C] CONFIG"], f"CONFIG button label per host / keyboard: {labels}"
                assert shown_in_browser == [False] * 4 and hidden_in_host == [True] * 4, \
                    f"Mic, export and capture must show in a browser and hide in hosts: {shown_in_browser} / {hidden_in_host}"
                assert off_all is False, "A jutsu was cast with the Jutsu switch off"
                assert timer["off"] == 0 and timer["jutsuOff"] == 0 and len(timer["at"]) == 3 and all(9.8 <= b - a <= 10.4 for a, b in zip([0] + timer["at"], timer["at"])), \
                    f"Automatic jutsu: {timer}"
                assert timer["byHand"] == [6.0], f"A cast by hand must start the count of the automatic jutsu again: {timer}"
                assert timer["limits"] == [10, 3600, 0, 0] and timer["host"] == [30, 600, 0], f"Automatic jutsu settings: {timer}"
                assert no_clicks[0] == {"eye": "itachi-ms", "shocks": shocks, "run": False}, f"The picture reacted to the mouse with clicks off: {no_clicks[0]}"
                assert no_clicks[1]["run"] and no_clicks[2]["eye"] != "itachi-ms", f"J and Space must work with clicks off: {no_clicks}"
                assert hold["run"] is True and hold["eye"] == "itachi-ms", f"Holding the left button did not cast (or switched the eye): {hold}"
                assert tap["eye"] != "itachi-ms", f"A short click with the jutsu option on did not switch the eye: {tap}"
                assert dragged and dragged > 60, f"Dragging the Studio panel did not scroll it: {dragged} (spot {spot})"
                assert paged > 100 and tabbed == "EXPORT", f"Panel page button / section tab: {paged}, {tabbed}"
                assert rail_ok.get("stepped", 0) > 20 and rail_ok.get("end", 99) < 3, f"Playlist rail did not scroll the list: {rail_ok}"
                assert right_off is False, "Right-click cast a jutsu while the option is off"
                assert j_off["on"] is False and j_off["run"] is True and j_off["type"] in (2, 3, 12), f"J did not cast with the option off: {j_off}"
                assert not jfail, "Jutsu checks failed:\n" + "\n".join(jfail)
                assert cycle == [2, 3, 12, 2], f"Itachi should cycle Tsukuyomi, Amaterasu, Susanoo: {cycle}"
                assert not jerrors, "Errors or warnings while casting jutsu:\n" + "\n".join(jerrors[:10])
                notes.append(f"JUTSU OK: {len(jutsu_ids)} jutsu compile, show on screen and end cleanly | per-eye cycling | J always, long press by default, right-click only with its option, short click switches the eye, nothing by mouse with clicks off, automatic jutsu | panel tabs, page buttons, playlist rail and drag scroll | [C] only with keys | Jutsu switch | downloads and mic hidden in hosts")

            if "studio" in parts:
                # ---- Test J1: lists and color fields of the Studio inside the hosts ----
                notes.append(check_host_pickers(browser, studio_url))
                notes.append(check_rename_fix_mark(browser, studio_url))
                notes.append(check_screen_saver_exit(browser, studio_url))
                notes.append(check_old_browser(browser, studio_url))
                notes.append(check_kanji(browser, studio_url))
                notes.append(check_own_texts(browser, studio_url))

                # ---- Test J2: the same picture with and without float textures (noise table and per-cell values of jutsu) ----
                f_jobs = [["amaterasu", 3], ["byakugan", 5], ["kaiten", 15], ["tsukuyomi", 2], ["susanoo", 12], ["bloodmoon", 0]]
                f_shots: list[list] = []
                f_errors: list[str] = []
                for no_float in (False, True):
                    fctx = browser.new_context(viewport={"width": 640, "height": 360})
                    fctx.add_init_script("{ let s = 7; Math.random = () => { s = (s * 48271) % 2147483647; return s / 2147483647; }; }")
                    if no_float:
                        fctx.add_init_script("""{ const P = WebGL2RenderingContext.prototype, get = P.getExtension;
                      P.getExtension = function(n){ return n === 'EXT_color_buffer_float' ? null : get.call(this, n); }; }""")
                    fp = open_page(fctx, f"{studio_url}?manual=1&eye=itachi-ms", lambda p_: (
                        p_.on("pageerror", lambda e: f_errors.append(f"pageerror: {e}")),
                        p_.on("console", lambda m: f_errors.append(m.text) if m.type in ("error", "warning") else None)))
                    fp.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                    # Only the canvas is compared: messages come and go with the real clock
                    fp.evaluate("() => { for(const id of ['toast', 'hud', 'cfg-btn']) document.getElementById(id).style.display = 'none'; }")
                    shots = []
                    for f_name, f_id in f_jobs:
                        fp.evaluate("""async ([name, id]) => { const D = DOJUTSU; D.resetDefaults(); D.setEye('itachi-ms', true);
                      D.applyConfig(id ? {jutsuEnabled: true, jutsuOverride: id} : {atmosphere: name}); for(let i = 0; i < 20; i++) D.step(0.1);
                      if(id) D.castJutsu();
                      for(let i = 0; i < 2000 && D._stats().jutsu.waiting; i++){ D.step(1e-4); await new Promise(r => setTimeout(r, 5)); } }""", [f_name, f_id])
                        for _ in range(2 if f_id else 1):
                            fp.evaluate("(id) => { const D = DOJUTSU, n = id ? Math.round(D.state.jutsuDur * 0.3 * 20) : 2; for(let i = 0; i < n; i++) D.step(1 / 20); }", f_id)
                            with Image.open(io.BytesIO(fp.screenshot(type="png"))) as im:
                                shots.append((f_name, im.convert("RGB")))
                    f_shots.append(shots)
                    fctx.close()
                f_far = {}
                for (f_name, a_), (_, b_) in zip(*f_shots):
                    hist = ImageChops.difference(a_, b_).convert("L").histogram()
                    f_far[f_name] = max(f_far.get(f_name, 0.0), sum(hist[24:]) / sum(hist))
                assert max(f_far.values()) < 0.01, f"The picture differs without float textures (share of pixels): {f_far}"
                assert not f_errors, "Errors with or without float textures:\n" + "\n".join(f_errors[:10])
                notes.append(f"FLOAT TEXTURES OK: {', '.join(f_far)} look the same with and without them (at most {100 * max(f_far.values()):.2f} % of the pixels differ)")

            if "eyes" in parts:
                # ---- Test K: dual-eye mode (click waves, morph and jutsu of each eye, portrait layout) ----
                kctx, kp = k_page(1280, 720)
                # 1) A click's wave starts under the pointer in both halves
                waves = kp.evaluate("""() => [[333, 360], [947, 360], [640, 200], [1100, 500]].map(([x, y]) => {
              dual('sasuke-ems', 'sasuke-rinnegan'); DOJUTSU.click(x, y); return {x, y, eyes: frame().map(e => e.wave)}; })""")
                for w in waves:
                    assert len(w["eyes"]) == 2 and all(e and math.hypot(e[0] - w["x"], e[1] - w["y"]) < 2 for e in w["eyes"]), \
                        f"Dual-eye mode: the wave of a click does not start at the click: {w}"
                # 2) The right eye changes with its own morph; the left one is not touched; a mirrored eye morphs with the left one
                morph = kp.evaluate("""() => { const D = DOJUTSU, S = D.state, out = {};
              dual('sasuke-ems', 'sasuke-rinnegan', {clickMode: 'sequence', dualClickSplit: true});
              const ids = D.cfg.playlist.map(e => e.eye.id);
              D.click(947, 360); go(20);
              out.right = [S.right.morph, S.morph, S.curEntry.eye.id]; out.next = D.cfg.secondEye === ids[ids.indexOf('sasuke-rinnegan') + 1];
              go(60); out.done = S.right.morph;
              D.applyConfig({clickMode: 'single'}); const kept = D.cfg.secondEye; go(30); D.click(947, 360); out.single = D.cfg.secondEye === kept;
              dual('sasuke-ems', 'mirror', {clickMode: 'sequence'}); D.click(333, 360); go(20); out.mirror = [S.morph, S.right.morph];
              return out; }""")
                assert 0.2 < morph["right"][0] < 0.6 and morph["right"][1] == 1 and morph["right"][2] == "sasuke-ems", f"Right eye morph: {morph}"
                assert morph["done"] == 1 and morph["next"] and morph["single"], f"Right eye click order / single mode: {morph}"
                assert 0.2 < morph["mirror"][0] < 0.6 and abs(morph["mirror"][0] - morph["mirror"][1]) < 1e-6, f"Mirrored eye morph: {morph}"
                # 3) The eye that is pressed casts its own jutsu in its own color; J lets the eyes take turns
                casts = kp.evaluate("""() => { const D = DOJUTSU, seen = []; const off = D.on('jutsuCast', e => seen.push([e.eye, e.side]));
              dual('gojo-six-eyes', 'sukuna');
              D.castJutsu('right'); D.castJutsu('left'); D.castJutsu(); D.castJutsu();
              off(); return seen; }""")
                assert casts == [["sukuna", "right"], ["gojo-six-eyes", "left"], ["sukuna", "right"], ["gojo-six-eyes", "left"]], f"Dual-eye casting: {casts}"
                held = []
                for x in (947, 333):
                    kp.evaluate("""() => { dual('gojo-six-eyes', 'sukuna'); window.cast = null; DOJUTSU.on('jutsuCast', e => window.cast = [e.eye, e.side]); }""")
                    kp.mouse.move(x, 360); kp.mouse.down()
                    kp.wait_for_function("() => window.cast", timeout=5000 * SLOW)
                    held.append(kp.evaluate("() => window.cast")); kp.mouse.up()
                assert held == [["sukuna", "right"], ["gojo-six-eyes", "left"]], f"Holding the button on an eye: {held}"
                # Izanagi closes only the eye that casts it
                izanagi = kp.evaluate("""() => { dual('gojo-six-eyes', 'naka-ms'); const D = DOJUTSU;
              for(let i = 0; i < 3 && !D.state.izanagiT; i++) D.castJutsu('right');
              go(6); const side = D.state.izanagiSide; D.setEye('sukuna'); go(6); return [side, D.state.izanagiT > 0]; }""")
                assert izanagi == [1, True], f"Izanagi of the right eye (side, still running after the left eye changed): {izanagi}"
                wide = kp.evaluate("() => { dual('sasuke-ems', 'sasuke-rinnegan'); return frame(); }")
                # Combo click: a click changes both eyes to the next combo, also when the playlist does not have the left eye
                kp.evaluate("""() => { const D = DOJUTSU;
              window.shown = () => [D.state.curEntry.eye.id, D.cfg.secondEye];
              window.press = (x = 333) => { go(30); D.click(x, 360); return shown(); };
              window.pairs = (left, right, extra) => dual(left, right, Object.assign({clickMode: 'sequence', dualClickPairs: true}, extra)); }""")
                combo = kp.evaluate("""() => { const D = DOJUTSU, S = D.state, out = {};
              pairs('sasuke-ems', 'sasuke-rinnegan'); out.first = press(); go(20); out.morph = [S.morph, S.right.morph];
              const seen = [shown().join()]; for(let i = 0; i < 40 && shown().join() !== 'sasuke-ems,sasuke-rinnegan'; i++) seen.push(press(947).join());
              out.seen = seen;
              pairs('gojo-six-eyes', 'sukuna', {playlist: ['gojo-six-eyes', 'sukuna']}); out.outside = [press(), press(), press()];
              D.applyConfig({dualClickPairs: false}); out.resumed = press()[0];
              pairs('sasuke-ems', 'sasuke-rinnegan', {clickMode: 'single'}); out.single = press();
              pairs('sasuke-ems', 'sasuke-rinnegan', {clickMode: 'random'}); out.random = [press(), press(), press()].map(String);
              pairs('sasuke-ems', 'sasuke-rinnegan', {dualClickSplit: true}); out.split = [press(947), press(333)];
              pairs('sasuke-ems', 'sasuke-rinnegan', {autoEvolve: true, autoEvolveSeconds: 3}); go(60 * 12); out.auto = shown();
              return out; }""")
                builtin = builtin_combos()
                assert combo["first"] == ["obito-ms", "rinnegan"] and all(0.2 < m < 0.6 for m in combo["morph"]), f"Combo click: {combo['first']}, morph {combo['morph']}"
                assert combo["seen"] == builtin[1:] + builtin[:1], f"Combo click order: {combo['seen']}"
                assert combo["outside"] == [["kaneki", "kurapika"], ["geass", "geass"], ["sasuke-ems", "sasuke-rinnegan"]], f"Combos outside the playlist: {combo['outside']}"
                assert combo["resumed"] in ("gojo-six-eyes", "sukuna"), f"A click after combo click was turned off does not resume the playlist: {combo['resumed']}"
                assert combo["single"] == ["sasuke-ems", "sasuke-rinnegan"], f"Combo click in single mode: {combo['single']}"
                rnd = ["sasuke-ems,sasuke-rinnegan"] + combo["random"]
                assert all(p in builtin for p in rnd) and all(a != b for a, b in zip(rnd, rnd[1:])), f"Combo click in random mode: {rnd}"
                right, left = combo["split"]
                assert right[0] == "sasuke-ems" and right[1] != "sasuke-rinnegan" and left[0] != "sasuke-ems" and left[1] == right[1], f"Independent click with combo click on: {combo['split']}"
                assert combo["auto"] != ["sasuke-ems", "sasuke-rinnegan"] and ",".join(combo["auto"]) in builtin, f"Auto-evolve with combo click on: {combo['auto']}"
                keys = [kp.evaluate("() => { pairs('sasuke-ems', 'sasuke-rinnegan'); return shown(); }")]
                for key in ("ArrowRight", "ArrowRight", "ArrowLeft"):
                    kp.keyboard.press(key); keys.append(kp.evaluate("() => shown()"))
                assert [",".join(k) for k in keys] == [builtin[0], builtin[1], builtin[2], builtin[1]], f"Arrow keys with combo click on: {keys}"
                # The user's own combos: checked on import, used by the clicks after the built-in ones, added and deleted in the Studio
                own = kp.evaluate("""() => { const D = DOJUTSU;
              pairs('geass', 'geass', {dualPairs: [['kaneki', 'makima'], ['geass', 'geass'], ['no-such-eye', 'rinnegan'], 'x', ['itachi-ms', 'mirror'], ['kaneki', 'makima']]});
              const kept = D.cfg.dualPairs.map(p => [...p]); return {kept, clicks: [press(), press(), press()]}; }""")
                assert own["kept"] == [["kaneki", "makima"], ["itachi-ms", "mirror"]], f"Own combos after import: {own['kept']}"
                assert own["clicks"] == [["kaneki", "makima"], ["itachi-ms", "mirror"], ["sasuke-ems", "sasuke-rinnegan"]], f"Clicks through own combos: {own['clicks']}"
                studio = kp.evaluate("""() => { const D = DOJUTSU, q = (s) => document.querySelector(s), own = () => D.cfg.dualPairs.map(String), out = {};
              pairs('itachi-ms', 'shisui-ms'); D.openConfig(true);
              q('#btn-pair-add').click(); q('#btn-pair-add').click(); out.added = own(); out.label = q('#dual-own .scene-chip .btn').textContent;
              D.applyConfig({secondEye: 'rinnegan'}); D.setEye('madara-ems', true); q('#btn-pair-add').click(); out.builtin = own();
              q('#dual-own .scene-chip .btn').click(); out.shown = shown();
              q('#chk-dualsplit').click(); out.split = [D.cfg.dualClickSplit, D.cfg.dualClickPairs]; q('#chk-dualpairs').click(); out.pairs = [D.cfg.dualClickSplit, D.cfg.dualClickPairs];
              q('#dual-own .scene-del').click(); out.armed = own(); q('#dual-own .scene-del').click(); out.deleted = own();
              D.openConfig(false); return out; }""")
                assert studio == {"added": ["itachi-ms,shisui-ms"], "label": "Itachi + Shisui", "builtin": ["itachi-ms,shisui-ms"], "shown": ["itachi-ms", "shisui-ms"],
                                  "split": [True, False], "pairs": [False, True], "armed": ["itachi-ms,shisui-ms"], "deleted": []}, f"Own combos in the Studio: {studio}"
                # Own combos and the combo on show are kept after a restart, also when the playlist does not have the left eye
                kctx2 = browser.new_context(viewport={"width": 1280, "height": 720})
                kp2 = open_page(kctx2, studio_url, lambda p_: p_.on("pageerror", lambda e: kerrors.append(f"pageerror: {e}")))
                kp2.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                kp2.evaluate("""() => { const D = DOJUTSU; D.applyConfig({dualEye: true, dualClickPairs: true, playlist: ['gojo-six-eyes', 'sukuna'], secondEye: 'makima', dualPairs: [['geass', 'makima']]});
              D.openConfig(true); document.querySelector('#dual-own .scene-chip .btn').click(); }""")
                kp2.wait_for_timeout(700)
                kp2.reload(); kp2.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                saved = kp2.evaluate("() => [DOJUTSU.cfg.dualPairs.map(String), DOJUTSU.cfg.dualClickPairs, DOJUTSU.state.curEntry.eye.id, DOJUTSU.cfg.secondEye]")
                assert saved == [["geass,makima"], True, "geass", "makima"], f"Combos after a restart: {saved}"
                # Host panel: "Lock single eye" holds both eyes on a click, a combo preset is where the clicks start
                host = kp2.evaluate("""async () => { const D = DOJUTSU, out = {}, show = () => [D.state.curEntry.eye.id, D.cfg.secondEye].join();
              const press = async () => { const t = D.state.t; while(D.state.t < t + 0.5) await new Promise(r => setTimeout(r, 30)); D.click(333, 360); return show(); };
              D.openConfig(false);
              D._hostProp('singleEye', 0); D._hostProp('singleEye', 3); const locked = show(); out.lock = [await press() === locked, D.cfg.singleLock !== null];
              D._hostProp('singleEye', 0); out.free = await press() !== locked;
              D._hostProp('dualPreset', 0); D._hostProp('dualPreset', 7); out.preset = show(); out.next = await press();
              return out; }""")
                assert host == {"lock": [True, True], "free": True, "preset": builtin[6], "next": builtin[7]}, f"Combo click with the host panel's eye options: {host}"
                kctx2.close()
                # The title names both eyes, once when they are the same
                title_js = """() => { const D = DOJUTSU, t = () => ['ht', 'hs', 'hd'].map(id => document.getElementById(id).textContent), out = {};
              pairs('gojo-six-eyes', 'sukuna'); out.two = t(); press(); out.click = t().slice(0, 2);
              dual('itachi-ms', 'shisui-ms'); out.kind = t().slice(0, 2); dual('geass', 'geass'); out.same = t().slice(0, 2);
              dual('gojo-six-eyes', 'mirror'); out.mirror = t().slice(0, 2);
              dual('gojo-six-eyes', 'sukuna', {clickMode: 'sequence', dualClickSplit: true}); press(947); out.right = t()[1];
              dual('gojo-six-eyes', 'sukuna'); D.applyConfig({dualEye: false}); out.off = t().slice(0, 2); return out; }"""
                title = kp.evaluate(title_js)
                assert title == {"two": ["SIX EYES × KING OF CURSES", "GOJO SATORU × RYOMEN SUKUNA", "◇ ◇ ◇ ◇ ◇ ◇ ◆ ◇ ◇"], "click": ["KAKUGAN × SCARLET EYES", "KEN KANEKI × KURAPIKA"],
                                 "kind": ["MANGEKYO", "ITACHI × SHISUI"], "same": ["GEASS", "CODE GEASS · ABSOLUTE OBEDIENCE"],
                                 "mirror": ["SIX EYES", "JJK · LIMITLESS SIX EYES"], "right": "GOJO SATORU × LELOUCH GEASS",
                                 "off": ["SIX EYES", "JJK · LIMITLESS SIX EYES"]}, f"Title in dual-eye mode: {title}"
                kctx.close()
                # 4) Portrait screens: one eye above the other, larger, on the screen and apart at every spacing; clicks by half
                kctx, kp = k_page(720, 1280)
                tall = kp.evaluate("""() => { const D = DOJUTSU, out = {};
              dual('sasuke-ems', 'sasuke-rinnegan', {clickMode: 'sequence', dualClickSplit: true}); out.eyes = frame();
              D.click(360, 900); out.lower = [D.state.curEntry.eye.id, D.cfg.secondEye !== 'sasuke-rinnegan', frame().map(e => e.wave)];
              out.gaps = [25, 75].map(eyeGap => { D.applyConfig({eyeGap}); return frame(); });
              D.applyConfig({jutsuOverride: 5, eyeGap: 48}); D.castJutsu('right'); go(60); out.jutsu = [D.state.jutsuSide, D._stats().jutsu.running];
              return out; }""")
                a, b = tall["eyes"]
                assert abs(a["x"] - 360) < 1 and abs(b["x"] - 360) < 1 and a["y"] < 640 < b["y"] and a["scale"] > 1.5 * wide[0]["scale"] * 720 / 1280, \
                    f"Portrait dual-eye layout: {tall['eyes']}"
                assert tall["lower"][0] == "sasuke-ems" and tall["lower"][1] and all(math.hypot(w[0] - 360, w[1] - 900) < 2 for w in tall["lower"][2]), \
                    f"Click on the lower eye: {tall['lower']}"
                for a, b in tall["gaps"]:
                    half = 0.55 * a["scale"]
                    assert a["y"] - half > 0 and b["y"] + half < 1280 and b["y"] - a["y"] > 2 * half, f"Portrait spacing: {a} {b}"
                assert tall["jutsu"] == [1, True], f"Jutsu of the lower eye: {tall['jutsu']}"
                box = kp.evaluate("""() => { dual('madara-ems', 'rinne-sharingan'); const r = document.getElementById('hud').getBoundingClientRect(); return [r.left, r.right, innerWidth]; }""")
                assert box[0] >= 0 and box[1] <= box[2], f"The title of two eyes does not fit on a portrait screen: {box}"
                kctx.close()
                assert not kerrors, "Errors in dual-eye mode:\n" + "\n".join(kerrors[:10])
                notes.append("DUAL-EYE OK: click waves start at the pointer | right eye and mirrored eye morph | each eye casts its own jutsu (press, turns) | Izanagi per eye | portrait layout, spacing and clicks | combo click, own combos and a title for both eyes")

                # ---- Test K2: dual-eye mode, gaze, spacing, transitions and edge cases ----
                kctx, kp = k_page(1280, 720)
                k2 = kp.evaluate("""() => { const D = DOJUTSU, S = D.state, R = S.right, out = {};
              // Pointer: between the eyes they turn in only a little; an eye looks straight at a pointer on it
              const gaze = (x, y) => { dual('itachi-ms', 'sasuke-rinnegan'); for(let i = 0; i < 90; i++){ D.look(x, y); go(1); } return [S.yaw, R.yaw, S.pitch, R.pitch]; };
              out.gaze = {middle: gaze(640, 360), left: gaze(333, 360), farLeft: gaze(10, 360), farRight: gaze(1270, 360)};
              out.layout = [[48, 100], [25, 100], [35, 100], [60, 100], [75, 100], [48, 150], [25, 150], [75, 150], [48, 50]].map(([eyeGap, eyeScale]) => {
                dual('itachi-ms', 'sasuke-rinnegan', {eyeGap, eyeScale}); return {eyeGap, eyeScale, eyes: frame()}; });
              // Izanagi ends with the eye that cast it and does not pass to another eye
              const izanagi = (left, right, side) => { dual(left, right); for(let i = 0; i < 3 && !S.izanagiT; i++) D.castJutsu(side); go(20); return S.izanagiT > 0; };
              out.izanagi = [izanagi('gojo-six-eyes', 'naka-ms', 'right')]; D.applyConfig({dualEye: false}); go(3); out.izanagi.push(S.izanagiT > 0);
              out.izanagi.push(izanagi('naka-ms', 'mirror')); D.applyConfig({secondEye: 'gojo-six-eyes'}); go(3); out.izanagi.push(S.izanagiSide);
              // Random mode: a click always changes the eye
              dual('gojo-six-eyes', 'mirror', {clickMode: 'random', playlist: ['gojo-six-eyes', 'sukuna']}); out.stuck = 0;
              for(let i = 0; i < 300; i++){ const b = S.curEntry.eye.id; S.lastAdvance = -9; D.click(300, 300); if(S.curEntry.eye.id === b) out.stuck++; }
              // Combo click continues after the last combo, also when an eye was chosen by hand in between
              dual('sasuke-ems', 'sasuke-rinnegan', {clickMode: 'sequence', dualClickPairs: true}); D.openConfig(true);
              [...document.querySelectorAll('#dual-presets button')].find(b => b.textContent === 'Boruto').click(); D.openConfig(false);
              D.setEye('tenseigan', true); go(40); D.click(300, 300); out.place = [S.curEntry.eye.id, D.cfg.secondEye].join();
              // Auto-evolve with independent click changes both eyes in turn
              dual('sasuke-ems', 'sasuke-rinnegan', {clickMode: 'sequence', dualClickSplit: true, autoEvolve: true, autoEvolveSeconds: 3}); go(60 * 13);
              out.auto = [S.curEntry.eye.id !== 'sasuke-ems', D.cfg.secondEye !== 'sasuke-rinnegan'];
              // A jutsu beside the eye keeps its place when the size of the screen changes
              dual('sasuke-ems', 'sasuke-rinnegan', {jutsuOverride: 3}); D.castJutsu('left'); go(40); out.target = __uniforms.uJutsuTarget.map((v, i) => v / [innerWidth, innerHeight][i] / devicePixelRatio);
              return out; }""")
                kp.set_viewport_size({"width": 640, "height": 360}); kp.wait_for_function("() => innerWidth === 640 && document.querySelector('canvas').width === Math.round(640 * devicePixelRatio)")
                moved = kp.evaluate("() => { go(1); return __uniforms.uJutsuTarget.map((v, i) => v / [innerWidth, innerHeight][i] / devicePixelRatio); }")
                in_png = kp.evaluate("""() => { const seen = [__uniforms.uJutsuTarget]; Object.defineProperty(__uniforms, 'uJutsuTarget', {set: v => seen.push(v), get: () => seen[seen.length - 1]});
              DOJUTSU.capture4K(false); const v = seen.reduce((a, b) => b[0] > a[0] ? b : a); return [v[0] / 3840, v[1] / 2160]; }""")
                kctx.close()
                kctx, kp = k_page(720, 1280)
                tall = kp.evaluate("""() => { const D = DOJUTSU, S = D.state, gaze = (x, y) => { dual('itachi-ms', 'sasuke-rinnegan'); for(let i = 0; i < 90; i++){ D.look(x, y); go(1); } return [S.pitch, S.right.pitch]; };
              return {middle: gaze(360, 640), upper: gaze(360, 333)}; }""")
                kctx.close()
                # Live: turning the mode on and off changes the layout behind closed lids; no change waits for a shader on screen
                kctx, kp = k_page(1280, 720, "")
                live = kp.evaluate("""async () => { const D = DOJUTSU, S = D.state, P = WebGL2RenderingContext.prototype, out = {}, wait = (ms) => new Promise(r => setTimeout(r, ms));
              const until = async (f, ms = 8000) => { const t = performance.now(); while(!f() && performance.now() - t < ms) await wait(5); return f(); };
              // While held, a shader that was not linked before reports "not ready"; blocked = the page waited for one anyway
              const real = P.getProgramParameter, known = new WeakSet(), pending = new Map(); let held = false, blocked = 0;
              P.getProgramParameter = function(p, n){ const v = held && !known.has(p); if(v) pending.set(p, this); if(n === 0x91B1 && v) return false; if(n === this.LINK_STATUS && v) blocked++; if(!held) known.add(p); return real.call(this, p, n); };
              const ext = document.querySelector('canvas').getContext('webgl2').getExtension('KHR_parallel_shader_compile');
              D.applyConfig({atmosphere: 'none', clickMode: 'sequence'}); S.nextBlink = 1e9; await wait(1500);
              const change = async (cfg, isNew) => { __eyes.length = 0; await wait(100); D.applyConfig(cfg); await until(() => __eyes.some(isNew)); await wait(700); const i = __eyes.findIndex(isNew); return [__eyes[i - 1].blink, __eyes[i].blink, __eyes[__eyes.length - 1].blink].map(v => +v.toFixed(2)); };
              if(ext) held = true;
              D.applyConfig({dualEye: true, secondEye: 'momoshiki-gold'}); await wait(500); out.blockedOn = blocked; out.early = __eyes.some(e => e.flip === -1); held = false; await until(() => __eyes.some(e => e.flip === -1)); await wait(600);
              out.off = await change({dualEye: false}, (e, i, a) => i > 0 && e.flip === 1 && a[i - 1].flip === 1); out.on = await change({dualEye: true}, e => e.flip === -1);
              // A 4K PNG taken right after the switch shows the new layout with open eyes
              D.applyConfig({dualEye: false}); await wait(60); __eyes.length = 0; D.capture4K(false); out.png = [__eyes[0].flip, __eyes[0].blink]; D.applyConfig({dualEye: true}); await wait(900);
              // Both eyes of a combo start together; fast clicks keep the eye on screen until the next one is ready
              D.applyConfig({dualClickPairs: true, dualPairs: [['ulquiorra', 'soul-king'], ['ranmaru', 'shion']]}); D.setEye('geass', true); D.applyConfig({secondEye: 'geass'}); await wait(600);
              if(ext) held = true; blocked = 0; const shown = [S.shaderB, S.right.shaderB];
              D.click(333, 360); const t1 = S.t; await until(() => S.t > t1 + 0.5); D.click(333, 360); await wait(300); out.blocked = blocked; out.kept = [S.shaderA, S.right.shaderA].join() === shown.join() || !ext;
              // On a slow computer the two shaders are really ready at different times: wait for both
              await until(() => [...pending].every(([p, c]) => real.call(c, p, 0x91B1)), 30000); held = false; let first = null; await until(() => { if(S.morph > 0 || S.right.morph > 0){ first = [S.morph, S.right.morph]; return true; } return false; }); out.together = first;
              out.pair = [S.curEntry.eye.id, D.cfg.secondEye].join();
              // An eye that is ready does not wait long for the other one
              D.applyConfig({dualClickPairs: false, secondEye: 'kurama'}); D.setEye('geass', true); await wait(500); held = false;
              const link = P.linkProgram; let last = null; P.linkProgram = function(p){ last = p; return link.call(this, p); };
              D.applyConfig({secondEye: 'tenseigan'}); const slowProg = last; P.linkProgram = link;
              P.getProgramParameter = function(p, n){ return n === 0x91B1 && p === slowProg ? false : real.call(this, p, n); };
              D.setEye('gojo-six-eyes'); const t0 = performance.now(); await until(() => S.morph > 0, 3000); out.leftAfter = Math.round(performance.now() - t0); out.rightHeld = S.right.morph === 0 || !ext || !slowProg;
              P.getProgramParameter = real; return out; }""")
                kctx.close()
                g, lay = k2["gaze"], {(x["eyeGap"], x["eyeScale"]): x["eyes"] for x in k2["layout"]}
                half = {k: 0.98 * v[0]["scale"] for k, v in lay.items()}
                k2_checks = {
                    "gaze between the eyes": 0.05 < g["middle"][0] < 0.25 and -0.25 < g["middle"][1] < -0.05,
                    "gaze at the left eye": abs(g["left"][0]) < 0.06 and g["left"][1] < -0.35,
                    "gaze to the sides": max(g["farLeft"][:2]) < -0.35 and min(g["farRight"][:2]) > 0.35,
                    "gaze on a portrait screen": -0.2 < tall["middle"][0] < -0.04 and 0.04 < tall["middle"][1] < 0.2 and abs(tall["upper"][0]) < 0.06,
                    "default layout": abs(lay[48, 100][0]["x"] - 332.8) < 1 and abs(lay[48, 100][0]["scale"] - 1280 * 0.212 / 0.98) < 1,
                    "whole eyes at every spacing": all(v[0]["x"] - half[k] >= 0 and v[1]["x"] + half[k] <= 1280 for k, v in lay.items() if k[1] <= 100),
                    "eyes never cross the middle": all(v[0]["x"] + half[k] <= 641 and v[1]["x"] - half[k] >= 639 for k, v in lay.items()),
                    "Izanagi": k2["izanagi"] == [True, False, True, 0],
                    "random click": k2["stuck"] == 0,
                    "place in the combos": k2["place"] == "gojo-six-eyes,sukuna",
                    "auto-evolve with independent click": k2["auto"] == [True, True],
                    "jutsu target after a resize": all(abs(a - b) < 0.02 for a, b in zip(k2["target"], moved)),
                    "jutsu target in the 4K PNG": all(abs(a - b) < 0.02 for a, b in zip(k2["target"], in_png)),
                    "mode switch without waiting": live["blockedOn"] == 0 and not live["early"],
                    "mode switch behind closed lids": min(live["off"][:2] + live["on"][:2]) >= 0.98 and max(live["off"][2], live["on"][2]) == 0,
                    "4K PNG right after a mode switch": live["png"] == [1, 0],
                    "fast clicks without waiting": live["blocked"] == 0 and live["kept"],
                    "both eyes start together": bool(live["together"]) and abs(live["together"][0] - live["together"][1]) < 1e-6,
                    "fast combo clicks end on the last one": live["pair"] == "ranmaru,shion",
                    "an eye does not wait long for the other": live["leftAfter"] < 1500 * SLOW and live["rightHeld"],
                }
                k2_failed = [name for name, ok in k2_checks.items() if not ok]
                assert not k2_failed, f"Dual-eye mode: {k2_failed}\n{k2}\n{moved} {in_png} {tall} {live}"
                assert not kerrors, "Errors in dual-eye mode:\n" + "\n".join(kerrors[:10])
                notes.append(f"DUAL-EYE EDGE CASES OK: {len(k2_checks)} checks | " + " | ".join(k2_checks))

                # ---- Test L: audio and CPU / GPU reaction (any volume, steady sounds, silence, stalled feeds) ----
                kctx, kp = k_page(640, 360)
                # These checks read numbers only. Without this, the frames they step through queue up faster than software rendering
                # draws them, and the next page waits minutes for its turn (it timed out on GitHub)
                kp.evaluate("() => { for(const k of ['drawArrays', 'clear', 'generateMipmap']) WebGL2RenderingContext.prototype[k] = () => {}; }")
                kp.evaluate("""() => { const D = DOJUTSU, S = D.state;
              // The same random numbers in every run: a voice that happens to start with a silent reading gives one beat
              let seed = 7; Math.random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
              // The levels a host sends, src: 'lively' (raw FFT amplitudes, 20 per second) or 'we' (levels per channel, 30 per second)
              window.bins = (src, bass, mid) => { const a = new Array(128).fill(0), j = () => 1 + (Math.random() - 0.5) * 1e-3;   // no two readings of real sound are equal
                if(src === 'we') for(const c of [0, 64]){ for(let i = 0; i < 6; i++) a[c + i] = bass * j(); for(let i = 9; i < 37; i++) a[c + i] = mid * j(); }
                else { for(let i = 1; i < 7; i++) a[i] = bass * j(); for(let i = 10; i < 61; i++) a[i] = mid * j(); }
                return a; };
              window.kick = (t, period) => Math.max(0, 1 - (t % period) / 0.2);
              // Plays sound(t) -> [bass, mid] for sec seconds; returns the beats, the largest and the last level
              window.play = (src, sec, sound, fps = 60) => { const rate = src === 'we' ? 30 : 20, r = {beats: [], waves: [], bass: [], mid: [], steps: []}; let n = 0, last = S.lastBeat, spin = S.spin;
                for(let k = 0; k < sec * fps; k++){ const t = k / fps, w = new Set(S.shocks);
                  for(; n / rate <= t; n++){ const v = sound(n / rate); if(v) D._audio(Array.isArray(v[0]) ? v[0] : bins(src, v[0], v[1]), src); }
                  D.step(1 / fps); if(S.lastBeat !== last){ last = S.lastBeat; r.beats.push(+t.toFixed(2)); }
                  for(const s of S.shocks) if(!w.has(s)) r.waves.push(+t.toFixed(2));
                  r.bass.push(S.audioBass); r.mid.push(S.audioMid); }
                return r; };
              window.fresh = (cfg) => { D.resetDefaults(); D.applyConfig(Object.assign({audioReactive: true, clickMode: 'single'}, cfg)); D.step(0.05); for(let i = 0; i < 60; i++) D.step(0.1); };
              window.max = (a) => Math.max(...a); window.tail = (a, n) => a.slice(-n);
            }""")
                snd = kp.evaluate("""() => { const D = DOJUTSU, S = D.state, out = {beats: {}, levels: {}}, song = (v) => (t) => [v * kick(t, 0.5), v * 0.07];
              for(const src of ['lively', 'we']) for(const v of [6, 1, 0.1, 0.03]){ fresh(); const r = play(src, 8, song(v)); out.beats[src + ' ' + v] = r.beats.length; out.levels[src + ' ' + v] = max(r.bass); }
              fresh(); out.bassUnderKick = play('lively', 8, t => [0.6 + 0.8 * kick(t, 0.5), 0.07]).beats.length;
              fresh(); out.fast = play('lively', 8, t => [0.2 + kick(t, 60 / 174), 0.07]).beats.length;
              fresh(); out.fps15 = play('lively', 8, song(1), 15).beats.length;
              fresh(); let r = play('lively', 8, t => [2, 0.2]); out.steady = [r.beats.length, max(tail(r.bass, 60)) - Math.min(...tail(r.bass, 60)), tail(r.bass, 1)[0]];
              fresh(); r = play('we', 5, t => [0, 0]); out.silence = [r.beats.length, max(r.bass), max(r.mid)];
              fresh(); r = play('we', 5, t => [5e-5 * Math.random(), 5e-5 * Math.random()]); out.hiss = [r.beats.length, max(r.bass)];
              fresh(); r = play('lively', 8, t => [0.02 * Math.random(), 0.5 * Math.random()]); out.voice = [r.beats.length, max(tail(r.mid, 120)), max(tail(r.bass, 120))];
              fresh(); r = play('lively', 8, t => [kick(t, 0.5), 0.005]); out.drums = max(tail(r.mid, 120));
              fresh(); out.weTone = max(tail(play('we', 8, t => [1, 0.115 + Math.random() * 1e-4]).mid, 60)); // a pure bass tone, as measured in Wallpaper Engine
              fresh(); play('lively', 6, song(2)); r = play('lively', 12, song(0.2)); out.quieter = r.beats.filter(t => t >= 6).length;
              // The sound stops: Lively sends its last reading again and again, or the feed ends
              fresh(); play('lively', 4, song(1)); const held = bins('lively', 1, 0.3); r = play('lively', 2, () => [held]); out.held = tail(r.bass.concat(r.mid), 1)[0] + tail(r.bass, 1)[0];
              fresh(); play('lively', 4, song(1)); r = play('lively', 2, () => null); out.stopped = tail(r.bass, 1)[0] + tail(r.mid, 1)[0];
              // Broken readings
              fresh(); for(const a of [[NaN, 1, 'x', null, undefined, -5, Infinity], [], null, new Array(128).fill(NaN), new Float32Array(4)]){ D._audio(a, 'lively'); D._audio(a, 'we'); D.step(0.05); } out.broken = [S.audioBass, S.audioMid, S.spin].every(Number.isFinite);
              fresh(); D._audio(bins('lively', 1e30, 1e30), 'lively'); D.step(0.05); out.absurd = play('lively', 40, song(1)).beats.filter(t => t > 30).length;
              const lev = (audioSens) => { fresh({audioSens}); return max(tail(play('lively', 6, song(1)).bass, 60)); }; out.sens = [lev(50), lev(100), lev(200)]; D.applyConfig({audioSens: 9999}); out.sensRange = [D.cfg.audioSens]; D.applyConfig({audioSens: 1}); out.sensRange.push(D.cfg.audioSens);
              // Turned off in the middle of a loud beat: the level goes down, it does not jump
              fresh(); play('lively', 4.02, song(1)); const before = S.audioBass; D.applyConfig({audioReactive: false}); D.step(1 / 60); out.off = [before, S.audioBass]; for(let i = 0; i < 90; i++) D.step(1 / 60); out.off.push(S.audioBass);
              // Beat waves leave room for the wave of a click, which stays until it has faded
              fresh(); D.click(100, 100); D.step(1 / 60); const mine = S.shocks[S.shocks.length - 1]; r = play('lively', 1.9, t => [kick(t, 0.3), 0.2]); out.clickWave = S.shocks.includes(mine);
              fresh(); r = play('lively', 8, song(1)); out.waveGap = Math.min(...r.waves.slice(1).map((t, i) => t - r.waves[i])); out.waves = r.waves.length;
              // Nothing is left over from the time the wallpaper was paused
              fresh(); window.livelyWallpaperPlaybackChanged({IsPaused: true}); D._audio(bins('lively', 5, 5), 'lively'); window.livelyWallpaperPlaybackChanged({IsPaused: false}); D.step(1 / 60); out.paused = S.audioBass;
              return out; }""")
                good = {
                    "every beat at every volume": all(14 <= n <= 17 for n in snd["beats"].values()),
                    "same strength at every volume": min(snd["levels"].values()) > 0.7 and max(snd["levels"].values()) - min(snd["levels"].values()) < 0.25,
                    "beats over a steady bass": 14 <= snd["bassUnderKick"] <= 17,
                    "fast music": 19 <= snd["fast"] <= 24,
                    "same beats at 15 FPS": 14 <= snd["fps15"] <= 17,
                    "steady bass is no beat": snd["steady"][0] <= 1 and snd["steady"][1] < 0.02 and 0.2 < snd["steady"][2] < 0.8,
                    "silence": max(snd["silence"]) < 1e-6 and snd["hiss"][0] == 0 and snd["hiss"][1] < 0.1,
                    "voices move the mid level only": snd["voice"][0] == 0 and snd["voice"][1] > 0.4 and snd["voice"][2] < 0.25 and snd["drums"] < 0.25 and snd["weTone"] < 0.55,
                    "a quieter song": snd["quieter"] >= 10,
                    "sound that stopped": snd["held"] < 0.02 and snd["stopped"] < 0.02,
                    "broken readings": snd["broken"] and snd["absurd"] >= 18,
                    "sensitivity": snd["sens"][0] < snd["sens"][1] * 0.8 and snd["sens"][2] > snd["sens"][1] * 1.2 and snd["sensRange"] == [200, 25],
                    "turning it off is smooth": snd["off"][0] > 0.4 and snd["off"][1] > snd["off"][0] * 0.7 and snd["off"][2] < 0.01,
                    "beat waves": snd["clickWave"] and snd["waves"] >= 6 and snd["waveGap"] >= 0.7,
                    "pause": snd["paused"] < 1e-6,
                }
                load = kp.evaluate("""() => { const D = DOJUTSU, S = D.state, out = {};
              // One reading every 2 s (Lively needs 4 to 6 s); returns the load as it is applied, 20 values per second
              const run = (list) => { const r = []; for(const v of list){ if(v !== null) window.livelySystemInformation(typeof v === 'number' ? {CurrentCpu: v, CurrentGpu3D: 0} : v); for(let i = 0; i < 40; i++){ D.step(0.05); r.push(S.sysLoad); } } return r; };
              const n = (v, k) => new Array(k).fill(v), start = () => { D.resetDefaults(); D.step(0.05); D.applyConfig({systemStress: true}); for(let i = 0; i < 80; i++) D.step(0.1); run(n(5, 3)); }, jump = (r) => Math.max(...r.slice(1).map((v, i) => Math.abs(v - r[i])));
              start(); let r = run(n(100, 10)); out.rise = [r[1], r[r.length - 1], jump(r)]; r = run(n(5, 15)); out.fall = [r[1], r[r.length - 1], jump(r)];
              start(); out.spike = Math.max(...run([5, 100, 5, 5, 5]));
              D.resetDefaults(); D.step(0.05); D.applyConfig({systemStress: true}); r = run(n(48, 10)); out.constant = r[r.length - 1]; r = run(n(95, 10)); out.onTop = r[r.length - 1];
              // A weak graphics card is always busy with the wallpaper; a CPU at work for minutes stays visible
              const long = (v) => { start(); const r = run(n(v, 150)); return [Math.max(...r), r[r.length - 1]]; }; out.weakGpu = long({CurrentCpu: 5, CurrentGpu3D: 85}); out.longCpu = long(100);
              // The first reading comes seconds after the option is on, readings can pause, and a sleeping wallpaper uses the GPU less
              const busy = {CurrentCpu: 20, CurrentGpu3D: 89}; D.resetDefaults(); D.step(0.05); D.applyConfig({systemStress: true}); for(let i = 0; i < 100; i++) D.step(0.1);
              out.usual = [Math.max(...run(n(busy, 15)))]; run(n(null, 15)); out.usual.push(Math.max(...run(n(busy, 15))));
              for(let k = 0; k < 60; k++){ window.livelySystemInformation({CurrentCpu: 10, CurrentGpu3D: 55}); for(let i = 0; i < 20; i++){ S.asleep = true; D.step(0.1); } } out.usual.push(Math.max(...run(n(busy, 15))));
              start(); run(n(100, 8)); r = run(n(null, 20)); out.stopped = r[r.length - 1];
              start(); run(n(100, 8)); D.applyConfig({systemStress: false}); D.step(0.05); out.off = [S.sysLoad]; for(let i = 0; i < 300; i++) D.step(0.05); out.off.push(S.sysLoad); D.applyConfig({systemStress: true}); D.step(0.05); out.off.push(S.sysLoad);
              start(); r = run(n('{"CurrentCpu": 3.5, "CurrentGpu3D": 180}', 10)); out.gpuText = r[r.length - 1];
              start(); r = run([{CurrentCpu: 'NaN', CurrentGpu3D: 'NaN'}, {CurrentCpu: null}, {}, 'no json', '', null, [], {CurrentCpu: -40}, {CurrentCpu: Infinity}]); out.broken = [S.sysLoad, S.spin, S.aura].every(Number.isFinite) && Math.max(...r) < 0.05;
              start(); r = run([...n(100, 8), ...n({CurrentCpu: 'NaN', CurrentGpu3D: 100}, 4)]); out.oneBroken = r[r.length - 1];
              D.resetDefaults(); D.step(0.05); return out; }""")
                good.update({
                    "load rises and falls slowly": load["rise"][0] < 0.1 and load["rise"][1] > 0.85 and load["rise"][2] < 0.05 and load["fall"][0] > 0.8 and load["fall"][1] < 0.05 and load["fall"][2] < 0.05,
                    "one busy reading": load["spike"] < 0.05,
                    "constant load, such as the wallpaper itself": load["constant"] < 0.05 and load["onTop"] > 0.8,
                    "a graphics card that is always busy, a CPU busy for minutes": load["weakGpu"][1] < 0.05 and load["longCpu"][1] > 0.8,
                    "usual load: late first reading, after a pause of the readings, after sleep": max(load["usual"]) < 0.1,
                    "load feed that stopped": load["stopped"] < 0.05,
                    "turning load off and on": load["off"][0] > 0.8 and load["off"][1] < 0.01 and load["off"][2] < 0.05,
                    "GPU load as text, above 100": load["gpuText"] > 0.85,
                    "broken load readings": load["broken"] and load["oneBroken"] > 0.8,
                })
                kctx.close()
                kctx, kp = k_page(640, 360)
                kp.emulate_media(reduced_motion="reduce")
                calm = kp.evaluate("""() => { const D = DOJUTSU, S = D.state; D.applyConfig({audioReactive: true, clickMode: 'single'}); D.step(0.05); for(let i = 0; i < 30; i++) D.step(0.1);
              let waves = 0, boost = 0; for(let k = 0; k < 240; k++){ if(k % 3 === 0){ const a = new Array(128).fill(0); for(let i = 1; i < 9; i++) a[i] = Math.max(0, 1 - (k / 60 % 0.5) / 0.2) + Math.random() * 1e-3; D._audio(a, 'lively'); } D.step(1 / 60); waves += S.shocks.length; boost = Math.max(boost, S.spinBoost); }
              return [waves, boost]; }""")
                hint = kp.evaluate("""() => { const D = DOJUTSU, box = document.getElementById('chk-audio'), text = () => document.getElementById('toast').textContent; D.openConfig(true);
              const set = (on) => { document.getElementById('toast').textContent = ''; box.checked = on; box.onchange({target: box}); return text(); };
              const r = [set(true), set(false)]; window.livelyAudioListener(new Array(128).fill(0)); r.push(set(true)); return r; }""")
                meter = kp.evaluate("""() => { const D = DOJUTSU, row = document.getElementById('sound-row'), out = {}; if(!row) return null;
              const read = () => [document.getElementById('v-sound').textContent, ...['m-bass', 'm-mid'].map(id => +(document.getElementById(id).style.transform.match(/[0-9.]+/) || [0])[0])];
              const play = (sec, f) => { for(let k = 0; k < sec * 60; k++){ if(k % 3 === 0 && f){ const [b, m] = f(k / 60), a = new Array(128).fill(0), j = () => 1 + Math.random() * 1e-3; for(let i = 1; i < 7; i++) a[i] = b * j(); for(let i = 10; i < 61; i++) a[i] = m * j(); D._audio(a, 'lively'); } D.step(1 / 60); } return read(); };
              D.resetDefaults(); D.openConfig(true); [...document.querySelectorAll('.p-tab')].find(t => t.textContent === 'MORE').click(); D.step(0.05); out.off = row.offsetHeight; D.applyConfig({audioReactive: true}); out.none = play(3, null); out.shown = row.offsetHeight;
              out.silent = play(2, () => [0, 0]); out.melody = play(3, () => [0, 0.3]); out.bass = play(6, () => [0.5, 0.005]); out.ended = play(3, null);
              D.openConfig(false); play(2, () => [0, 0.3]); out.closed = read(); return out; }""")
                good["sound meter in the Studio"] = bool(meter) and meter["off"] == 0 and meter["shown"] > 0 and meter["none"] == ["no signal", 0, 0] \
                    and meter["silent"] == ["silent", 0, 0] and meter["melody"][0] == "playing" and meter["melody"][1] < 0.1 and meter["melody"][2] > 0.5 \
                    and meter["bass"][0] == "playing" and meter["bass"][1] > 0.3 and meter["bass"][2] < 0.1 and meter["ended"] == ["no signal", 0, 0] and meter["closed"] == meter["ended"]
                good["hint in a browser without a microphone"] = "MIC" in hint[0] and hint[1:] == ["", ""]
                good["reduced motion: no waves or spin kicks"] = calm[0] == 0 and calm[1] < 0.05
                assert all(good.values()), f"Audio / load reaction: {[k for k, v in good.items() if not v]}\n{snd}\n{load}\n{calm}\n{meter}"
                assert not kerrors, "Runtime errors in the audio / load test:\n" + "\n".join(kerrors)
                notes.append(f"AUDIO OK: {len(good)} checks | same beats from x0.03 to x6 volume | steady bass, silence, hiss, stalled and broken feeds | load smoothed, constant load ignored")
                kctx.close()

                # ---- Test M: RGB sync in the page (packets, status line, handing the lights back, file:// pages) ----
                kctx, kp = k_page(640, 360)
                rgb = kp.evaluate("""async () => { const D = DOJUTSU, S = D.state, calls = [], out = {}, wait = (ms) => new Promise(r => setTimeout(r, ms));
              let state = 'connected', down = false, late = 0; const real = window.fetch;
              window.fetch = (u, o) => { if(!o || !o.body) return real(u, o); calls.push(Object.assign({url: u, keep: !!o.keepalive}, JSON.parse(o.body)));
                if(late) return new Promise((ok, no) => { setTimeout(() => ok({ok: true, json: () => Promise.resolve({ok: true, stale: false, state})}), late); o.signal.addEventListener('abort', () => no(new DOMException('aborted', 'AbortError'))); });
                return down ? Promise.reject(new TypeError('refused')) : Promise.resolve({ok: true, json: () => Promise.resolve(state === null ? {ok: true, stale: false} : {ok: true, stale: false, state})}); };
              const run = async (n = 2) => { for(let i = 0; i < n; i++){ await wait(90); D.step(1 / 60); } await wait(5); }, last = () => calls[calls.length - 1];
              const row = document.getElementById('rgb-row'), hint = document.getElementById('rgb-hint'), text = () => row.offsetHeight ? document.getElementById('v-rgb').textContent : null;
              const url = 'http://127.0.0.1:17999/rgb'; D.resetDefaults(); D.openConfig(true); [...document.querySelectorAll('.p-tab')].find(t => t.textContent === 'MORE').click(); await run(); out.off = [calls.length, text()];
              D.applyConfig({rgbSync: true, rgbBridgeUrl: url, dualEye: true, secondEye: 'sasuke-rinnegan', atmosphere: 'none'}); D.step(0.05); await run(3); const p = out.packet = last(); out.on = text(); out.hintOn = hint.offsetHeight;
              for(const s of ['searching', 'other', 'preview', null]){ state = s; await run(3); (out.texts = out.texts || []).push([text(), hint.offsetHeight > 0]); }
              state = 'connected'; const slider = document.getElementById('rng-rgblevel'); slider.value = 40; slider.oninput({target: slider}); await run(3); out.level = [last().level, D.cfg.rgbBrightness, document.getElementById('v-rgblevel').textContent];
              const used = last().used; await wait(20); document.querySelector('canvas').dispatchEvent(new PointerEvent('pointerdown', {clientX: 5, clientY: 5, bubbles: true})); await run(3); out.used = last().used > used;
              S.flash = 1; D.pushRgbSync(); await wait(90); out.flash = calls.slice(-1)[0].flash;
              late = 3000; await run(); await wait(3000); late = 0; D.step(1 / 60); out.late = text(); await run(3);
              // Every way in which the wallpaper stops hands the lights back once, and colors follow when it goes on
              const pause = (v) => window.livelyWallpaperPlaybackChanged({IsPaused: v}); await run(); let n = calls.length; pause(true); await wait(5); out.pause = [calls.length - n, last().release, last().id === p.id, last().keep, last().url === url];
              n = calls.length; pause(true); await wait(5); out.pauseTwice = calls.length - n; pause(false); await run(3); out.goesOn = !last().release && last().main.length === 3;
              n = calls.length; D.applyConfig({rgbBridgeUrl: 'http://127.0.0.1:17998/rgb'}); await wait(5); out.moved = calls.slice(n).some(c => c.release && c.url === url); await run(3); out.movedOn = last().url;
              n = calls.length; const box = document.getElementById('chk-rgb'); box.checked = false; box.onchange({target: box}); await run(3); out.turnedOff = [calls.length - n, last().release, text()];
              D.applyConfig({rgbSync: true}); await run(3); n = calls.length; D.resetDefaults(); await run(2); out.reset = [calls.length - n, last().release, D.cfg.rgbSync]; D.applyConfig({rgbBridgeUrl: url});
              // Turned off before the bridge's first answer: it may have the colors already
              late = 900; await wait(90); n = calls.length; D.applyConfig({rgbSync: true}); D.step(1 / 60); const early = calls.length - n; D.applyConfig({rgbSync: false}); await wait(5); late = 0; out.early = [early, calls.length - n, last().release];
              // Without a bridge: the status says so, no release is sent, and it is found again within seconds
              down = true; D.applyConfig({rgbSync: true}); await run(3); out.down = [text(), hint.offsetHeight > 0]; n = calls.length; D.applyConfig({rgbSync: false}); await wait(5); out.downOff = calls.length - n;
              // The clock runs ahead here, so 30 s without a bridge take about a second
              const clock = performance.now.bind(performance); let ahead = 0; performance.now = () => clock() + ahead; const skip = async (ms) => { for(let k = 0; k < ms; k += 100){ ahead += 100; D.step(1 / 60); await wait(0); } };
              D.applyConfig({rgbSync: true}); let seen = calls.length, at = 0; out.gaps = []; for(let k = 0; k < 300; k++){ await skip(100); if(calls.length > seen){ out.gaps.push((k - at) / 10); at = k; seen = calls.length; } }
              down = false; await skip(5200); await run(3); out.back = text(); performance.now = clock;
              // Closing the page hands the lights back too
              n = calls.length; dispatchEvent(new Event('pagehide')); await wait(5); out.closed = [calls.length - n, last().release, last().keep]; window.fetch = real; return out; }""")
                kctx.close()
                kctx, kp = k_page(640, 360)
                kp.emulate_media(reduced_motion="reduce")
                calm = kp.evaluate("() => { const D = DOJUTSU; let pkt; D.on('rgbFrame', p => { pkt = p; }); D.state.flash = 1; D.state.lightning = 1; D.pushRgbSync(); return [pkt.flash, pkt.lightning]; }")
                kctx.close()
                # Pages opened from disk through the real bridge: a browser compares the allowed Origin letter by letter, and the
                # standalone window and the screen saver use a flag that changes this Origin
                files = {}
                for flag in ([], ["--allow-file-access-from-files"]):
                    own = p.chromium.launch(**{**launch_kwargs, "args": [*launch_kwargs.get("args", []), *flag]})
                    fp = own.new_page(viewport={"width": 640, "height": 360})
                    fp.goto((ROOT / "dojutsu-studio" / "index.html").as_uri())
                    fp.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                    files["flag" if flag else "plain"] = fp.evaluate("""async ([url, limit]) => { const D = DOJUTSU; D.applyConfig({rgbSync: true, rgbBridgeUrl: url}); const t = performance.now();
                  while(D._stats().rgbSent < 3 && performance.now() - t < limit) await new Promise(r => setTimeout(r, 50)); D.openConfig(true); const label = document.getElementById('v-rgb'); while(label.textContent !== 'connected' && performance.now() - t < 2 * limit) await new Promise(r => setTimeout(r, 50)); return [D._stats().rgbSent >= 3, label.textContent]; }""", [rgb_url, 8000 * SLOW])
                    own.close()
                pk = rgb["packet"]
                good = {
                    "off: no request, no status": rgb["off"] == [0, None],
                    "packet": len(pk["id"]) >= 8 and pk["used"] > 1e12 and pk["level"] == 1 and pk["rightDeep"] != pk["deep"] and pk["dual"] is True,
                    "status texts": rgb["on"] == "connected" and rgb["hintOn"] == 0 and rgb["texts"] == [["no RGB program found", True], ["set by another wallpaper", False], ["console preview only", False], ["connected", False]],
                    "brightness": rgb["level"] == [0.4, 40, "40%"],
                    "a click marks this wallpaper as used": rgb["used"],
                    "flash": rgb["flash"] > 0.5 and 0 < calm[0] <= 0.3 and 0 < calm[1] <= 0.3,
                    "pause hands the lights back once": rgb["pause"] == [1, True, True, True, True] and rgb["pauseTwice"] == 0 and rgb["goesOn"],
                    "another address": rgb["moved"] and rgb["movedOn"] == "http://127.0.0.1:17998/rgb",
                    "off hands the lights back": rgb["turnedOff"] == [1, True, None],
                    "an answer that takes 3 s counts": rgb["late"] == "connected",
                    "off before the first answer hands the lights back": rgb["early"] == [1, 2, True],
                    "resetting the settings hands the lights back": rgb["reset"] == [1, True, False],
                    "closing hands the lights back": rgb["closed"] == [1, True, True],
                    "no bridge": rgb["down"] == ["bridge not running", True] and rgb["downOff"] == 0 and len(rgb["gaps"]) >= 6 and 3 < max(rgb["gaps"]) < 5.6 and rgb["back"] == "connected",
                    "pages from disk": files == {"plain": [True, "connected"], "flag": [True, "connected"]},
                }
                assert all(good.values()), f"RGB sync in the page: {[k for k, v in good.items() if not v]}\n{rgb}\n{calm}\n{files}"
                assert not kerrors, f"Console errors during RGB sync: {kerrors}"
                notes.append(f"RGB SYNC OK: {len(good)} checks | status line | brightness | lights handed back on pause, off and another address | found again within 5 s | file:// pages with and without the launcher's flag")

            if "speed" in parts:
                # ---- Test N: performance settings (resolution, profiles, automatic resolution, calm FPS, battery) ----
                nerrors: list[str] = []
                nctx = browser.new_context(viewport={"width": 640, "height": 360})
                nctx.add_init_script(FAKE_CLOCK + """
              const rGet = WebGL2RenderingContext.prototype.getExtension;   // no timer: the virtual clock decides alone
              WebGL2RenderingContext.prototype.getExtension = function(n){ return n === 'EXT_disjoint_timer_query_webgl2' ? null : rGet.call(this, n); };
              window.__battery = {charging: false, onchargingchange: null};
              if(!location.search.includes('nobattery')) navigator.getBattery = () => Promise.resolve(window.__battery); else navigator.getBattery = undefined;
            """)
                np_ = open_page(nctx, studio_url + "?manual=1&eye=itachi-ms", lambda p_: p_.on("pageerror", lambda e: nerrors.append(f"pageerror: {e}")))
                np_.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                # The layout is the same at every resolution, and exports keep the full one
                scaled = np_.evaluate("""() => {
              const D = window.DOJUTSU, S = D.state, cv = document.getElementById('c'), out = {};
              const small = document.createElement('canvas'); small.width = 64; small.height = 36; const x = small.getContext('2d', {willReadFrequently: true});
              const shot = () => { D.step(0); x.imageSmoothingQuality = 'high'; x.drawImage(cv, 0, 0, 64, 36); return [...x.getImageData(0, 0, 64, 36).data]; };
              for(let i = 0; i < 20; i++) D.step(0.1);
              const full = shot(), size = [cv.width, cv.height], text = D.exportAscii('txt'); S.shake = 0;
              D.prop('renderScale', 50); const half = shot(); out.half = [cv.width / size[0], cv.height / size[1]];
              out.diff = full.reduce((a, v, i) => a + Math.abs(v - half[i]), 0) / full.length; out.light = full.reduce((a, v) => a + v, 0) / full.length;
              out.text = D.exportAscii('txt') === text;
              const url = D.capture4K(false), head = atob(url.slice(22, 22 + 64)); const be = (o) => [0, 1, 2, 3].reduce((a, k) => a * 256 + head.charCodeAt(o + k), 0);
              out.png = [be(16), be(20)]; D.step(0); out.after = cv.width / size[0];
              D.applyConfig({renderScale: 1, calmFps: 900, perfProfile: 'bogus', autoScale: 'abc'}); const c = D.cfg; out.range = [c.renderScale, c.calmFps, c.perfProfile, c.autoScale]; D.applyConfig({calmFps: 2}); out.range.push(c.calmFps); D.prop('calmFps', 1); out.range.push(c.calmFps); D.prop('calmFps', 0); out.range.push(c.calmFps);
              return out;
            }""")
                assert abs(scaled["half"][0] - 0.5) < 0.01 and abs(scaled["half"][1] - 0.5) < 0.01 and scaled["after"] == scaled["half"][0], f"Resolution 50 %: {scaled}"
                assert scaled["diff"] < 0.12 * scaled["light"], f"The picture moves or changes with the resolution: {scaled}"
                assert scaled["text"] and scaled["png"] == [3840, 2160], f"Exports must not depend on the resolution: {scaled}"
                assert scaled["range"] == [50, 30, "custom", False, 5, 5, 0], f"Range of the performance settings: {scaled['range']}"
                # A profile sets four values; changing one in the Studio keeps the others as the user's own
                prof = np_.evaluate("""() => {
              const D = window.DOJUTSU, get = (id) => document.getElementById(id), out = {};
              D.applyConfig({fps: 50, renderScale: 90, autoScale: false, calmFps: 0, perfProfile: 'custom'}); D.openConfig(true);
              const shown = () => [get('sel-perf').value, +get('rng-fps').value, +get('rng-rscale').value, get('chk-autoscale').checked, +get('rng-calm').value, D._stats().perf.scale];
              out.own = shown(); D.prop('perfProfile', 1); out.saver = shown(); D.prop('perfProfile', 3); out.quality = shown(); D.prop('perfProfile', 0); out.back = shown();
              get('sel-perf').value = 'saver'; get('sel-perf').onchange({target: get('sel-perf')});
              const r = get('rng-fps'); r.value = 45; r.oninput({target: r}); out.changed = shown(); D.openConfig(false); D.applyConfig({fps: 60, renderScale: 100, autoScale: false, calmFps: 0}); return out;
            }""")
                assert prof == {"own": ["custom", 50, 90, False, 0, 0.9], "saver": ["saver", 30, 75, True, 15, 0.75], "quality": ["quality", 144, 100, False, 0, 1],
                                "back": ["custom", 50, 90, False, 0, 0.9], "changed": ["custom", 45, 75, True, 15, 0.75]}, f"Performance profiles: {prof}"
                # Power saver on battery, and a browser that does not report the battery
                batt = np_.evaluate("""async () => {
              const D = window.DOJUTSU, b = window.__battery, now = () => [D._stats().perf.battery, D._stats().perf.scale], out = [now()], hint = () => document.getElementById('batt-hint').textContent;
              D.openConfig(true); D.applyConfig({batterySaver: true}); await new Promise(r => setTimeout(r, 50)); out.push(now(), hint());
              b.charging = true; b.onchargingchange(); out.push(now(), hint()); b.charging = false; b.onchargingchange(); D.applyConfig({batterySaver: false}); out.push(now()); return out;
            }""")
                assert batt[:5] == [["not asked", 1], ["in use", 0.75], "On battery now: Power saver is in use.", ["plugged in", 1], "Plugged in now: the settings above are in use."] and batt[5][1] == 1, f"Power saver on battery: {batt}"
                np_.goto(studio_url + "?manual=1&nobattery=1", wait_until="domcontentloaded")
                np_.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                nobatt = np_.evaluate("() => { const D = window.DOJUTSU; D.openConfig(true); D.applyConfig({batterySaver: true}); return [D._stats().perf.battery, D._stats().perf.scale, document.getElementById('batt-hint').textContent]; }")
                assert nobatt == ["not reported", 1, "This browser or app does not report the battery."], f"Battery that is not reported: {nobatt}"
                np_.goto(studio_url + "?embed=1&eye=itachi-ms", wait_until="domcontentloaded")
                np_.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                # A graphics card (or a CPU) of a given speed on the virtual clock of a 60 Hz monitor; the pictures are not drawn
                auto = np_.evaluate("""() => {
              const D = window.DOJUTSU, S = D.state, out = {}, proto = WebGL2RenderingContext.prototype, VS = 1000 / 60;
              const NOOP = ['generateMipmap', 'drawArrays', 'clear'], saved = Object.fromEntries(NOOP.map(k => [k, proto[k]]));
              let frames = 0; NOOP.forEach(k => { proto[k] = function(){}; }); proto.generateMipmap = function(){ frames++; };
              const scale = () => D._stats().perf.scale;
              const timers = (to) => { for(;;){ window.__timers.sort((a, b) => a[1] - b[1]); const t = window.__timers[0]; if(!t || t[1] > to) break; window.__timers.shift(); window.__now = t[1]; t[2](); } window.__now = to; };
              // gpu = ms per frame at full resolution, cpu = ms per frame whatever the resolution; frames wait for the monitor
              const run = (sec, gpu, cpu = 0) => { const end = window.__now + sec * 1000, seen = []; frames = 0;
                while(window.__now < end - 0.01){ const before = frames, q = (timers(window.__now), window.__q); window.__q = []; q.forEach(([, cb]) => cb(window.__now));
                  const cost = frames > before ? Math.max(cpu, gpu * scale() * scale()) : 0; timers(window.__now + VS * Math.max(1, Math.ceil(cost / VS - 0.001))); seen.push(scale()); }
                return {fps: Math.round(frames / sec), scale: scale(), least: Math.min(...seen)}; };
              const start = () => { D._setPaused(true); window.__fake = true; window.__q = []; window.__timers = []; window.__now = 1000; D._setPaused(false); };
              D.applyConfig({perfProfile: 'custom', fps: 60, renderScale: 100, autoScale: true, calmFps: 0, jutsuOn: false}); start();
              out.fast = run(5, 12); out.slow = run(4, 24); out.steady = run(4, 24); out.again = run(30, 8); out.busy = run(8, 5, 30); out.rest = run(30, 5, 30);
              // A jutsu starts at the resolution its last cast needed
              const cast = (gpu) => { S.jutsuType = 19; S.jutsuEye = S.curEntry.eye.id; S.jutsuWait = 0; S.jutsu = 1; S.jutsuUntil = S.t + 5; const a = (run(0.1, gpu), scale()), r = run(4.8, gpu); run(2, 5); return [a, r.scale]; };
              D.applyConfig({autoScale: false}); run(1, 5); out.off = run(3, 24); D.applyConfig({autoScale: true}); run(70, 5);
              out.casts = [cast(30), cast(30), cast(30), cast(30)]; out.between = scale();
              // Calm FPS: fewer frames 2 s after the last movement, all of them right after the next one
              D.applyConfig({autoScale: false, calmFps: 20}); D.look(100, 100); out.moved = run(1.5, 5).fps; run(2, 5); out.calm = run(5, 5).fps; const was = frames, at = window.__now;
              window.dispatchEvent(new PointerEvent('pointermove', {clientX: 200, clientY: 100})); while(frames === was && window.__now < at + 500) run(VS / 1000, 5), frames += was; out.woke = Math.round(window.__now - at); out.awake = run(1.5, 5).fps;
              // The wallpaper's clock keeps up with real time at the lowest rate
              D.applyConfig({calmFps: 5}); run(3, 5); const t0 = S.t; out.slowest = run(4, 5).fps; out.clock = (S.t - t0) / 4;
              D.applyConfig({sleepMode: true, sleepSeconds: 15}); run(17, 5); out.asleep = [S.asleep, run(4, 5).fps]; D.applyConfig({sleepMode: false, calmFps: 0}); run(1, 5);
              // The eye does not blink during a jutsu (flashing light), only afterwards; a blink that has begun ends without a second one
              const blinks = (sec) => { let n = 0, shut = false; for(const end = window.__now + sec * 1000; window.__now < end;){ run(VS / 1000, 5); const b = S.blink > 0.5; if(b && !shut) n++; shut = b; } return n; };
              const jutsu = () => { S.jutsuType = 19; S.jutsuEye = S.curEntry.eye.id; S.jutsuWait = 0; S.jutsu = 1; S.jutsuUntil = S.t + 4; };
              S.blinkT = -1; S.blink = 0; /* or a blink that has just begun stays half way and counts */ S.nextBlink = S.t + 0.5; jutsu(); out.blinks = [blinks(3.9)]; out.blinks.push(blinks(3) > 0);
              S.blinkT = S.t; S.dbl = true; jutsu(); out.blinks.push(blinks(3.9));
              D._setPaused(true); window.__fake = false; NOOP.forEach(k => { proto[k] = saved[k]; }); D.applyConfig({calmFps: 0, jutsuOn: true}); D._setPaused(false);
              return out;
            }""")
                fast, slow, steady, again, busy, rest = (auto[k] for k in ("fast", "slow", "steady", "again", "busy", "rest"))
                assert fast["least"] == 1 and fast["fps"] == 60, f"Automatic resolution lowers it without need: {auto}"
                assert 0.6 <= slow["scale"] <= 0.85 and steady["fps"] >= 55 and steady["scale"] >= 0.6, f"Automatic resolution on a slow graphics card: {auto}"
                assert again["scale"] == 1, f"The resolution does not come back: {auto}"
                assert rest["scale"] == 1 and rest["least"] >= 0.95, f"A busy CPU must not cost resolution for long: {auto}"
                assert auto["off"]["least"] == 1 and auto["off"]["fps"] == 30, f"The resolution changes although the option is off: {auto}"
                casts = auto["casts"]
                assert casts[0][0] == 1 and 0.5 <= casts[0][1] <= 0.75 and casts[1][0] == casts[0][1] and casts[3][1] >= 0.6 and auto["between"] == 1, f"Resolution of a jutsu and its next casts: {auto}"
                assert auto["moved"] >= 58 and 19 <= auto["calm"] <= 21 and auto["woke"] <= 35 and auto["awake"] >= 58, f"Calm FPS: {auto}"
                assert auto["slowest"] == 5 and abs(auto["clock"] - 1) < 0.06, f"At 5 FPS the animation must not run slower: {auto}"
                assert auto["asleep"] == [True, 5], f"Sleep mode must not raise a lower calm rate: {auto}"
                assert auto["blinks"] == [0, True, 1], f"The eye must not blink during a jutsu: {auto}"
                # A jutsu whose shader is not ready: the page goes on drawing, a change of the eye or a broken shader ends the wait
                np_.goto(studio_url + "?eye=itachi-ms", wait_until="domcontentloaded")
                np_.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                waits = np_.evaluate("""async () => {
              const D = window.DOJUTSU, S = D.state, P = WebGL2RenderingContext.prototype, out = {}, wait = (ms) => new Promise(r => setTimeout(r, ms));
              const until = async (f, ms = 30000) => { const t = performance.now(); while(!f() && performance.now() - t < ms) await wait(5); return f(); };
              const ext = document.getElementById('c').getContext('webgl2').getExtension('KHR_parallel_shader_compile'); if(!ext) return null;
              // While held, a shader that was not linked before reports "not ready"; blocked = the page waited for one anyway
              const real = P.getProgramParameter, known = new WeakSet(); let held = true, broken = false, blocked = 0;
              P.getProgramParameter = function(p, n){ const fresh = !known.has(p); if(held && fresh){ if(n === 0x91B1) return false; if(n === this.LINK_STATUS) blocked++; }
                if(broken && fresh) return n === 0x91B1; known.add(p); return real.call(this, p, n); };
              const cast = (id) => { D.applyConfig({jutsuEnabled: true, jutsuOverride: id}); D.castJutsu(); };
              cast(9); const t = S.t, type = S.jutsuType; await until(() => S.t > t + 1.5); out.held = [S.jutsuWait > 1, S.jutsu, blocked];
              held = false; await until(() => S.jutsu > 0); out.started = [S.jutsuType === type, S.jutsuWait, S.jutsu > 0]; await until(() => S.jutsu === 0);
              held = true; cast(5); await wait(200); out.waiting = S.jutsuWait > 0; D.setEye('geass'); await wait(300); out.changed = [S.jutsuWait, S.jutsu, blocked];
              held = false; broken = true; cast(4); await until(() => !S.jutsuWait, 5000); out.broken = [S.jutsuWait, S.jutsu]; broken = false; P.getProgramParameter = real; return out;
            }""")
                assert waits is None or waits == {"held": [True, 0, 0], "started": [True, 0, True], "waiting": True, "changed": [0, 0, 0], "broken": [0, 0]}, f"A jutsu that waits for its shader: {waits}"
                nctx.close()
                assert not nerrors, "Runtime errors in the performance tests:\n" + "\n".join(nerrors)
                notes.append(f"PERFORMANCE OK: same layout at 50 % | profiles | slow graphics card {steady['fps']} FPS at {round(steady['scale'] * 100)} %, back to 100 % | busy CPU keeps 100 % | "
                             f"next casts {', '.join(str(round(c[1] * 100)) for c in casts)} % | calm {auto['calm']} FPS, awake after {auto['woke']} ms | battery | a jutsu waits for its shader without a pause | no blink during a jutsu")

            if "phone" in parts:
                # ---- Test O: phones (layout, touch), full screen, screen lock, offline copy ----
                oerrors: list[str] = []
                watch = lambda p_: (p_.on("pageerror", lambda e: oerrors.append(f"pageerror: {e}")),
                                    p_.on("console", lambda m: oerrors.append(m.text) if m.type == "error" else None))
                octx = browser.new_context(viewport={"width": 390, "height": 664}, has_touch=True, is_mobile=True, device_scale_factor=1)
                octx.add_init_script("""
              window.__locks = [];
              Object.defineProperty(navigator, 'wakeLock', {value: {request: () => { const l = new EventTarget(); l.on = true;
                l.release = async () => { l.on = false; l.dispatchEvent(new Event('release')); }; window.__locks.push(l); return Promise.resolve(l); }}});""")
                op = open_page(octx, studio_url, watch)
                op.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                boxes = """() => { const q = (i) => { const r = document.getElementById(i).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
              return {hud: q('hud'), cfg: q('cfg-btn'), fs: q('fs-btn'), panel: q('panel'), pic: q('c'), label: document.getElementById('cfg-btn').textContent}; }"""
                shut = op.evaluate(boxes)
                assert shut["label"] == "CONFIG" and shut["hud"][1] >= shut["cfg"][3] and shut["cfg"][3] - shut["cfg"][1] >= 32, f"Title and button on a phone: {shut}"
                assert shut["fs"][2] <= shut["cfg"][0] and shut["fs"][2] > shut["fs"][0], f"Full-screen button: {shut}"
                # The whole eye is on the screen: half its width is 0.98 of its scale
                wide_eye = op.evaluate("() => { const e = window.DOJUTSU._eyeBox(); return [e.x - 0.98 * e.scale, e.x + 0.98 * e.scale, document.getElementById('c').width]; }")
                assert wide_eye[0] >= 0 and wide_eye[1] <= wide_eye[2], f"The eye does not fit on a phone: {wide_eye}"
                # Characters are smaller on a phone, so the pattern of the eye shows; a snapshot keeps its usual ones
                chars = op.evaluate("""() => { const D = window.DOJUTSU, n = () => D._stats().cols;
              const out = {cols: n()}; D.applyConfig({density: 20}); out.large = n(); D.applyConfig({density: 12}); return out; }""")
                assert 85 <= chars["cols"] <= 125 and 50 <= chars["large"] <= 75, f"Characters across a phone: {chars}"
                settled = "() => Math.abs(document.getElementById('panel').getBoundingClientRect().bottom - innerHeight) < 1.5 && !document.getAnimations().some(a => a.effect.target && a.effect.target.id === 'c')"
                op.touchscreen.tap((shut["cfg"][0] + shut["cfg"][2]) / 2, (shut["cfg"][1] + shut["cfg"][3]) / 2)
                op.wait_for_function(settled, timeout=5000 * SLOW)
                sheet = op.evaluate(boxes)
                mid = (sheet["pic"][1] + sheet["pic"][3]) / 2
                assert sheet["panel"][0] == 0 and sheet["panel"][2] == 390 and 60 < mid < sheet["panel"][1] - 60, f"The open Studio hides the eye on a phone: {sheet}"
                # A tap next to the open Studio counts where it is in the moved picture
                at = op.evaluate("""() => { const D = window.DOJUTSU, k = document.getElementById('c').height / innerHeight;
              document.getElementById('c').dispatchEvent(new PointerEvent('pointermove', {bubbles: true, clientX: 195, clientY: 100, pointerType: 'touch'}));
              return D._eyeBox().mouse.map(v => v / k); }""")
                assert abs(at[0] - 195) < 2 and abs(at[1] - (100 - sheet["pic"][1])) < 2, f"Pointer in the moved picture: {at} {sheet['pic']}"
                # The switch for taps in the Studio: a tap then changes nothing, also after a restart, until it is on again
                tapped = """() => window.DOJUTSU.state.curEntry.eye.id"""
                op.evaluate("() => document.getElementById('chk-click-on').click()")
                notes_shown = op.evaluate("() => [...document.querySelectorAll('.click-note')].map(n => getComputedStyle(n).display !== 'none')")
                op.evaluate("() => document.getElementById('p-close').click()")
                op.wait_for_function("() => { const s = JSON.parse(localStorage.getItem('dojutsu_studio_v1') || 'null'); return s && s.cfg.clickOn === false; }", timeout=5000 * SLOW)
                op.reload(wait_until="domcontentloaded")
                op.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                before = op.evaluate(tapped)
                op.touchscreen.tap(195, 400); op.wait_for_timeout(700 * SLOW)
                assert notes_shown == [True, True] and op.evaluate(tapped) == before, f"A tap changed the eye with taps off: {notes_shown} {before}"
                op.evaluate("() => document.getElementById('chk-click-on').click()")
                op.touchscreen.tap(195, 400)
                op.wait_for_function("(b) => window.DOJUTSU.state.curEntry.eye.id !== b", arg=before, timeout=5000 * SLOW)
                assert op.evaluate("() => [...document.querySelectorAll('.click-note')].every(n => getComputedStyle(n).display === 'none')")
                # Full screen by the button; the display stays on only during full screen
                assert op.evaluate("() => window.__locks.length") == 0, "The display must not be kept on without full screen"
                op.touchscreen.tap((shut["fs"][0] + shut["fs"][2]) / 2, (shut["fs"][1] + shut["fs"][3]) / 2)
                op.wait_for_function("() => document.fullscreenElement && window.__locks.length === 1 && window.__locks[0].on", timeout=5000 * SLOW)
                assert op.evaluate("() => document.getElementById('fs-btn').title") == "Leave full screen (F)"
                op.evaluate("() => document.getElementById('fs-btn').click()")
                op.wait_for_function("() => !document.fullscreenElement && !window.__locks[0].on", timeout=5000 * SLOW)
                assert op.evaluate("() => !document.querySelector('link[rel=manifest]') && navigator.serviceWorker.getRegistrations().then(r => r.length === 0)"), \
                    "A page on a local server must not install the offline copy by itself"
                octx.close()
                # Behind a phone's home screen (Android app): only the picture
                octx = browser.new_context(viewport={"width": 360, "height": 747}, has_touch=True, is_mobile=True)
                op = open_page(octx, studio_url + "?wallpaper=1", watch)
                op.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                assert op.evaluate("() => ['corner', 'hud', 'toast'].every(i => getComputedStyle(document.getElementById(i)).display === 'none')"), "?wallpaper=1 shows more than the picture"
                octx.close()
                # Narrow phone, opened from the home screen: nothing in the Studio is wider than the screen, no full-screen button
                octx = browser.new_context(viewport={"width": 360, "height": 747}, has_touch=True, is_mobile=True)
                octx.add_init_script("const real = window.matchMedia; window.matchMedia = (q) => q === '(display-mode: fullscreen)' ? real.call(window, 'all') : real.call(window, q);")
                op = open_page(octx, studio_url, watch)
                op.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                assert op.evaluate("() => document.getElementById('fs-btn').offsetWidth === 0 && document.getElementById('cfg-btn').offsetWidth > 0"), "The app from the home screen fills the screen already"
                op.evaluate("() => document.getElementById('cfg-btn').click()")
                wide = op.evaluate("""() => [...document.querySelectorAll('.p-tab')].map(t => { t.click(); const b = document.querySelector('.p-body');
              return [t.textContent.trim(), b.scrollWidth - b.clientWidth]; }).filter(r => r[1] > 0)""")
                assert not wide, f"Studio tabs wider than a phone (px): {wide}"
                octx.close()
                # "Desktop site" in a phone's browser ignores the viewport setting: 980 px shown on 360
                octx = browser.new_context(viewport={"width": 360, "height": 600}, has_touch=True, is_mobile=True, device_scale_factor=2)
                octx.route("**/index.html*", lambda r: r.fulfill(body=re.sub(r'<meta name="viewport"[^>]*>', "", r.fetch().text()), content_type="text/html; charset=utf-8"))
                op = open_page(octx, studio_url, watch)
                op.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                shut = op.evaluate(boxes)
                k = op.evaluate("() => visualViewport.scale")
                assert k < 0.5 and (shut["cfg"][3] - shut["cfg"][1]) * k >= 32 and shut["hud"][1] >= shut["cfg"][3], f"Buttons and title with 'desktop site': {k} {shut}"
                assert op.evaluate("() => document.getElementById('c').width") <= 722, "More pixels than the screen has"
                op.evaluate("() => document.getElementById('cfg-btn').click()")
                op.wait_for_function(settled, timeout=5000 * SLOW)
                sheet, height = op.evaluate(boxes), op.evaluate("() => innerHeight")
                mid = (sheet["pic"][1] + sheet["pic"][3]) / 2
                assert sheet["panel"][0] == 0 and 0.4 < sheet["panel"][1] / height < 0.5 and 0.2 < mid / height < 0.35, f"The Studio hides the eye with 'desktop site': {sheet}"
                octx.close()
                # Offline copy: starts without a server, keeps the address of a link, and shows a new version at once
                with tempfile.TemporaryDirectory() as td:
                    site = Path(td) / "s"
                    site.mkdir()
                    for f in STUDIO_DIR.iterdir():
                        if f.suffix != ".gif":
                            shutil.copy(f, site / f.name)   # new dates: browsers keep old files for a while without asking
                    down = threading.Event()

                    class Flaky(SilentHandler):
                        def do_GET(self) -> None:
                            if down.is_set():
                                self.close_connection = True
                                self.connection.close()
                                return
                            super().do_GET()

                    srv = QuietTCPServer(("127.0.0.1", 0), functools.partial(Flaky, directory=str(site.parent)))
                    srv.handle_error = lambda *a: None
                    threading.Thread(target=srv.serve_forever, daemon=True).start()
                    try:
                        sctx = browser.new_context(viewport={"width": 640, "height": 360})
                        app_url = f"http://127.0.0.1:{srv.server_address[1]}/s/index.html?app=1"
                        sp = open_page(sctx, app_url, lambda p_: p_.on("pageerror", lambda e: oerrors.append(f"pageerror: {e}")))
                        kept = sp.evaluate("""async () => { await navigator.serviceWorker.ready;
                      for(let i = 0; i < 100 && !navigator.serviceWorker.controller; i++) await new Promise(r => setTimeout(r, 50));
                      const c = await caches.open((await caches.keys())[0]); return (await c.keys()).length; }""")
                        down.set()
                        sp.goto(app_url + "&eye=geass", wait_until="domcontentloaded")
                        sp.wait_for_function("() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)")
                        offline_eye = sp.evaluate("() => window.DOJUTSU.state.curEntry.eye.id")
                        down.clear()
                        page_file = site / "index.html"
                        page_file.write_bytes(page_file.read_bytes().replace(b"<title>Dojutsu ASCII", b"<title>New Dojutsu ASCII"))
                        os.utime(page_file, (time.time() + 60,) * 2)   # HTTP dates count in seconds: a change within one would go unseen
                        sp.goto(app_url, wait_until="domcontentloaded")
                        assert kept == 7 and offline_eye == "geass" and sp.title().startswith("New"), f"Offline copy: {kept} files, eye {offline_eye}, title {sp.title()}"
                        sctx.close()
                    finally:
                        srv.shutdown()
                        srv.server_close()
                assert not oerrors, "Errors in the phone tests:\n" + "\n".join(oerrors[:8])
                notes.append("PHONE OK: title clear of the buttons | whole eye on a narrow screen | smaller characters | Studio as a sheet under the eye | pointer in the moved picture | full screen keeps the display on | no tab wider than the screen | 'desktop site' | offline copy starts without a server and takes updates")

                # ---- Test F: gallery.html ----
                gctx = browser.new_context(viewport={"width": 1280, "height": 800})
                gpage = gctx.new_page()
                gerrors: list[str] = []
                gpage.on("pageerror", lambda e: gerrors.append(f"gallery pageerror: {e}"))
                gpage.on("console", lambda m: gerrors.append(f"gallery console.{m.type}: {m.text}") if m.type == "error" else None)

                gpage.goto(f"{base_url}/gallery.html", wait_until="networkidle")
                card_count = gpage.locator(".card:visible").count()
                assert card_count == EXPECTED_EYES, f"gallery.html expected {EXPECTED_EYES} cards, found {card_count}"
                # Deep link (?eye=itachi-ms) must survive the first-run config.json seed (it used to reset to One Tomoe)
                gpage.wait_for_function("() => window.frames[0] && window.frames[0].DOJUTSU && window.frames[0].DOJUTSU.state.curEntry")
                gpage.wait_for_timeout(500 * SLOW)
                first_eye = gpage.frames[1].evaluate("() => window.DOJUTSU.state.curEntry.eye.id")
                assert first_eye == "itachi-ms", f"Gallery preview deep link lost to config.json seed: {first_eye}"
                gpage.locator(".card", has_text="Yhwach").click()
                gpage.locator("#b-jutsu").click()
                gpage.locator("#b-dual").click()
                gpage.locator("#b-moon").click()
                gpage.wait_for_timeout(200 * SLOW)
                gstate = gpage.frames[1].evaluate("""() => ({
              eye: window.DOJUTSU.state.curEntry.eye.id, dual: window.DOJUTSU.cfg.dualEye,
              atmo: window.DOJUTSU.cfg.atmosphere, stored: localStorage.getItem('dojutsu_studio_v1')
            })""")
                assert gstate["eye"] == "almighty" and gstate["dual"] is True and gstate["atmo"] == "bloodmoon", f"Gallery bridge failed: {gstate}"
                assert gstate["stored"] is None, "Gallery preview (embed=1) must not overwrite the user's saved Studio settings"
                # Reset inside the embedded preview must not delete the user's real (same-origin) settings either
                gpage.evaluate("() => localStorage.setItem('dojutsu_studio_v1', '{\"marker\":1}')")
                gpage.frames[1].evaluate("() => window.DOJUTSU.resetDefaults()")
                assert gpage.evaluate("() => localStorage.getItem('dojutsu_studio_v1')") == '{"marker":1}', "Embedded reset wiped the user's saved settings"
                gpage.evaluate("() => localStorage.removeItem('dojutsu_studio_v1')")
                # Test empty-search state + Clear Filter button in gallery.html
                gpage.fill("#q", "zzz-nonexistent")
                assert gpage.locator(".card:visible").count() == 0
                gpage.locator("#grid button", has_text="Clear Filter").click()
                assert gpage.locator(".card:visible").count() == EXPECTED_EYES
                # Every card shows its picture once it is on screen
                gpage.locator(".card img").last.scroll_into_view_if_needed()
                gpage.wait_for_function("() => { const i = [...document.querySelectorAll('.card img')].pop(); return i.complete && i.naturalWidth === 320 && i.naturalHeight === 180; }", timeout=10000 * SLOW)
                gpage.wait_for_timeout(250 * SLOW)
                assert not gerrors, f"Runtime errors detected in gallery.html:\n" + "\n".join(gerrors)
                notes.append(f"GALLERY OK: {EXPECTED_EYES} cards | deep link survives config seed | empty-search & Clear Filter | parent-only postMessage bridge | embed never persists")
                gctx.close()

            browser.close()
    finally:
        rgb_cleanup()
        httpd.shutdown()

    return notes


# Helpers for run_engine_checks: a small copy of the picture, read in the same task in which it was drawn. The frames in
# between move the time only and are not drawn, which is several times faster.
ENGINE_HELPERS = """() => {
  const D = window.DOJUTSU, gl = document.getElementById('c').getContext('webgl2'), small = document.createElement('canvas');
  small.width = 64; small.height = 36; const two = small.getContext('2d', {willReadFrequently: true});
  const P = WebGL2RenderingContext.prototype, draw = P.drawArrays; let skip = false;
  P.drawArrays = function(...a){ if(!skip) draw.apply(this, a); };
  window.pic = () => { D.step(1 / 30); D.step(1 / 30); two.drawImage(document.getElementById('c'), 0, 0, 64, 36);
    const d = two.getImageData(0, 0, 64, 36).data, out = new Float32Array(64 * 36);
    for(let i = 0; i < out.length; i++) out[i] = (d[i * 4] + d[i * 4 + 1] + d[i * 4 + 2]) / 3; return out; };
  window.go = (n) => { skip = true; for(let i = 0; i < n; i++) D.step(1 / 30); skip = false; };
  window.eyeCheck = (ids) => ids.map(id => { D.setEye(id, true); go(3); const p = pic(); return [id, Math.max(...p) > 12 && p.some(v => v < 8), gl.getError()]; })
    .filter(r => !r[1] || r[2]);
  window.jutsuCheck = async (ids) => { const out = []; for(const id of ids){ D.resetDefaults(); D.applyConfig({jutsuOverride: id, atmosphere: 'none'}); D.setEye('itachi-ms', true); go(10);
    const a = pic(); D.castJutsu(); for(let i = 0; i < 4000 && D._stats().jutsu.waiting; i++){ skip = true; D.step(1e-4); skip = false; await new Promise(r => setTimeout(r, 5)); }
    for(let i = 0; i < 30 && !D._stats().jutsu.running; i++) go(1);
    const s = D._stats().jutsu; go(Math.round(D.state.jutsuDur * 0.5 * 30)); const b = pic(); go(Math.round(D.state.jutsuDur * 0.55 * 30) + 30);
    out.push([id, s.running && s.type === id && s.programs[id] === 'ready', a.reduce((m, v, i) => m + Math.abs(v - b[i]), 0) / a.length, D.state.jutsu === 0, gl.getError()]); }
    return out.filter(r => !r[1] || r[2] < 1.5 || !r[3] || r[4]); };
}"""


class LostContext(AssertionError):
    """The graphics driver took the WebGL context away, as it does on a busy computer"""


def check_android_pages(browser, url: str) -> None:
    """The two pages of the Android app: ?app=1 (the Studio) and ?wallpaper=1 (behind the home screen)."""
    ctx = browser.new_context(viewport={"width": 360, "height": 780}, has_touch=True, is_mobile=True)
    # A page that fills the screen like an installed app, and a counter for "keep the display on"
    ctx.add_init_script("""(() => { const plain = window.matchMedia.bind(window); window.awake = 0;
      window.matchMedia = (q) => { const m = plain(q); if(q.includes('display-mode')) Object.defineProperty(m, 'matches', {get: () => true}); return m; };
      Object.defineProperty(Navigator.prototype, 'wakeLock', {configurable: true, get: () => ({request: async () => { window.awake++; return {addEventListener(){}, release: async () => {}}; }})}); })()""")

    def go(query: str):
        page = ctx.new_page()
        page.goto(url + query, wait_until="domcontentloaded")
        page.wait_for_function("() => window.DOJUTSU && DOJUTSU.state.curEntry")
        page.wait_for_timeout(300)
        return page

    p = go("")
    assert p.evaluate("() => window.awake") > 0, "The page from a phone's home screen keeps the display on: the check below sees nothing"
    p.close()
    studio, wall = go("?app=1"), go("?wallpaper=1")
    for page, name in ((studio, "Studio"), (wall, "wallpaper")):
        assert page.evaluate("() => window.awake") == 0, f"The {name} of the Android app keeps the phone's display on"
    eye = "(id) => window.DOJUTSU && DOJUTSU.state.curEntry && DOJUTSU.state.curEntry.eye.id === id"
    now = "() => DOJUTSU.state.curEntry.eye.id"
    # The Studio and the wallpaper follow each other, also when the same eye is chosen a second time
    studio.evaluate("() => DOJUTSU.setEye('rinnegan', true)")
    wall.wait_for_function(eye, arg="rinnegan", timeout=8000 * SLOW)
    wall.wait_for_timeout(500)
    wall.evaluate("() => DOJUTSU.homeTap(180, 390)")
    tapped = wall.evaluate(now)
    assert tapped != "rinnegan", "A tap on the home screen does not change the eye"
    studio.wait_for_function(eye, arg=tapped, timeout=8000 * SLOW)
    studio.wait_for_timeout(500)
    studio.evaluate("() => DOJUTSU.setEye('rinnegan', true)")
    wall.wait_for_function(eye, arg="rinnegan", timeout=8000 * SLOW)
    wall.wait_for_timeout(500)
    wall.evaluate("() => { DOJUTSU.cfg.clickOn = false; DOJUTSU.homeTap(180, 390); }")
    assert wall.evaluate(now) == "rinnegan", "A tap on the home screen changes the eye although clicks are off"
    # A hidden wallpaper rests, also with the clock on, and the clock goes on afterwards
    hide = """(hidden) => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => hidden}); document.dispatchEvent(new Event('visibilitychange')); }"""
    wall.evaluate("() => DOJUTSU.prop('showClock', true)")
    wall.wait_for_timeout(500)   # saved
    wall.evaluate(hide, True)
    wall.wait_for_timeout(1300)
    rest = wall.evaluate("() => [DOJUTSU._stats().running, DOJUTSU._stats().activeTimers]")
    wall.evaluate(hide, False)
    assert rest == [False, 0] and wall.evaluate("() => DOJUTSU._stats().running && DOJUTSU._stats().activeTimers > 0"), f"The hidden wallpaper still works: {rest}"
    # Holding a finger on the home screen casts the jutsu and opens the launcher's menu. The launcher reports a tap when the
    # finger is lifted and when the menu is closed: the eye stays until its jutsu is over. Two fingers cast without the menu.
    touch = """([type, id, dx = 0]) => document.getElementById('c').dispatchEvent(new PointerEvent(type, {bubbles: true, cancelable: true,
      pointerId: id, isPrimary: id === 1, pointerType: 'touch', button: 0, clientX: 100 + 80 * id + dx, clientY: 600}))"""
    shown = "() => { const S = DOJUTSU.state; return [S.curEntry.eye.id, S.jutsuWait > 0 || S.jutsuUntil > S.t]; }"
    wall.evaluate("() => { DOJUTSU.cfg.clickOn = true; DOJUTSU.setEye('itachi-ms', true); DOJUTSU.castJutsu(); }")
    wall.wait_for_function("() => DOJUTSU.state.jutsu > 0.5", timeout=30000 * SLOW)   # its shader is ready from here on
    wall.evaluate("() => DOJUTSU.setEye('rinnegan')")
    wall.wait_for_timeout(1500 * SLOW)
    left = wall.evaluate("() => DOJUTSU.state.jutsu")
    assert left < 0.05, f"The jutsu of an eye goes on over the next eye: {left:.2f} after 1.5 s"
    wall.evaluate("() => { DOJUTSU.cfg.jutsuOverride = 2; DOJUTSU.setEye('itachi-ms', true); }")
    wall.wait_for_function("() => DOJUTSU.state.jutsu === 0")
    for name, down, end, held in (("long press", [1], "pointercancel", 700), ("tap with two fingers", [1, 2], "pointerup", 60), ("two fingers, held", [1, 2], "pointerup", 900)):
        for finger in down:
            wall.evaluate(touch, ["pointerdown", finger])
        for finger in down[1:]:   # a hand is never quite still
            wall.evaluate(touch, ["pointermove", finger, 18])
        wall.wait_for_timeout(held)
        for finger in reversed(down):
            wall.evaluate(touch, [end, finger])
        got = [wall.evaluate(shown)]
        wall.wait_for_timeout(1700)   # longer than the page ignores every tap after a cast
        wall.evaluate("() => DOJUTSU.homeTap(180, 600)")
        got.append(wall.evaluate(shown))
        wall.evaluate(touch, ["pointerdown", 1]); wall.evaluate(touch, ["pointerup", 1])
        got.append(wall.evaluate(shown))
        assert got == [["itachi-ms", True]] * 3, f"Home screen, {name}: [eye, jutsu] after it, after a reported tap and after a touch: {got}"
        wall.wait_for_function("() => DOJUTSU.state.jutsu === 0 && DOJUTSU.state.jutsuUntil < DOJUTSU.state.t", timeout=12000 * SLOW)
    for apart in (30, 90):   # two fingers that move apart belong to the home screen (its edit view)
        for finger in (1, 2):
            wall.evaluate(touch, ["pointerdown", finger])
        wall.evaluate(touch, ["pointermove", 1, -apart]); wall.evaluate(touch, ["pointermove", 2, apart])
        wall.wait_for_timeout(600)
        for finger in (2, 1):
            wall.evaluate(touch, ["pointerup", finger])
        assert wall.evaluate(shown) == ["itachi-ms", False], f"Two fingers that move apart cast a jutsu: {wall.evaluate(shown)}"
    wall.evaluate("() => DOJUTSU.homeTap(180, 600)")
    assert wall.evaluate(now) != "itachi-ms", "After the jutsu a tap on the home screen does not change the eye any more"
    wall.evaluate("() => { DOJUTSU.cfg.jutsuOverride = 0; }")
    # What the app cannot do is not offered
    studio.evaluate("() => DOJUTSU.openConfig(true)")
    shown = studio.evaluate("""() => { const sel = '.app-hide, .host-hide, .we-hide, .lively-only';
      return [...document.querySelectorAll(sel)].filter(e => getComputedStyle(e).display !== 'none' && !e.parentElement.closest(sel)).map(e => e.id || e.textContent.trim().slice(0, 40)); }""")
    assert not shown, f"Shown in the Android app although it does not work there: {shown}"
    ctx.close()


def check_everyday_use(browser, url: str) -> None:
    """Links, scenes, reset, import, keys, a clip and window sizes, the way visitors use them."""
    ready = "() => Boolean(window.DOJUTSU && window.DOJUTSU._stats)"
    stored = "() => (JSON.parse(localStorage.getItem('dojutsu_studio_v1') || 'null') || {}).cfg || {}"
    eye = "() => window.DOJUTSU.state.curEntry.eye.id"
    ctx = browser.new_context(viewport={"width": 960, "height": 540}, accept_downloads=True)
    errors: list[str] = []

    def go(page, query: str = "", address: str = url):
        page.goto(address + query, wait_until="domcontentloaded")
        page.wait_for_function(ready)
        page.wait_for_function("() => !window.DOJUTSU._stats().configLoading", timeout=10000 * SLOW)
        return page

    p = ctx.new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    go(p, "?manual=1")
    mine = {"glow": 33, "density": 16, "atmosphere": "bloodmoon", "dayNightMode": True, "dayStartHour": 0, "nightStartHour": 0, "dayEye": "byakugan", "playlist": ["rinnegan", "gojo-six-eyes", "kurama"]}
    p.evaluate("(cfg) => localStorage.setItem('dojutsu_studio_v1', JSON.stringify({schemaVersion: 3, idx: 1, cfg}))", mine)
    # A link shows its eye also with the visitor's Day/Night schedule on, and neither that nor a click saves the link's look
    go(p, "?eye=geass&jutsu=1&dual=0&atmo=rain")
    assert p.evaluate(eye) == "geass", f"A link opened {p.evaluate(eye)} because of the Day/Night schedule"
    p.mouse.click(480, 270)
    p.wait_for_timeout(500 * SLOW)
    kept = p.evaluate(stored)
    assert p.evaluate(eye) in mine["playlist"], "A click after a link does not go on with the playlist"
    assert kept["atmosphere"] == "bloodmoon" and kept["glow"] == 33 and not kept.get("jutsuEnabled"), f"A click on a linked page saved its look: {kept}"
    p.evaluate("() => { const r = document.getElementById('rng-dens'); r.value = 14; r.dispatchEvent(new Event('input')); }")
    p.wait_for_timeout(500 * SLOW)
    kept = p.evaluate(stored)
    assert kept["density"] == 14 and kept["atmosphere"] == "rain", f"A change in the Studio did not save the linked look: {kept}"
    # The eye of a scene that the playlist does not have: it stays after a restart, and the next click goes on with the playlist
    p.evaluate("() => { DOJUTSU.applyConfig({dayNightMode: false}); DOJUTSU.applyScene('Night Itachi'); }")
    p.wait_for_timeout(500 * SLOW)
    go(p)
    assert p.evaluate(eye) == "itachi-ms", f"The eye of a scene is gone after a restart: {p.evaluate(eye)}"
    p.mouse.click(480, 270)
    assert p.evaluate(eye) in mine["playlist"], "A click after a scene does not go on with the playlist"
    # R loads the shipped config.json again, which has no favorites, combos and scenes: the user's own stay
    p.evaluate("() => DOJUTSU.applyConfig({favorites: ['kurama'], dualPairs: [['kurama', 'rinnegan']], customScenes: {Desk: {eye: 'kurama', glow: 30}}})")
    p.keyboard.press("r")
    p.wait_for_function("() => DOJUTSU.cfg.playlist.length > 40 && !DOJUTSU._stats().configLoading", timeout=10000 * SLOW)
    own = p.evaluate("() => [DOJUTSU.cfg.favorites.length, DOJUTSU.cfg.dualPairs.length, Object.keys(DOJUTSU.cfg.customScenes).length]")
    assert own == [1, 1, 1], f"R deleted favorites, combos or scenes: {own}"
    # Import: a JSON file without settings changes nothing
    before = p.evaluate("() => JSON.stringify([DOJUTSU.state.curEntry.eye.id, DOJUTSU.cfg.glow])")
    for text in ("null", "5", "[1, 2]", '{"name": "x"}', "{"):
        p.set_input_files("#file-in", {"name": "other.json", "mimeType": "application/json", "buffer": text.encode()})
        p.wait_for_function("() => /NO SETTINGS|INVALID/.test(document.getElementById('toast').textContent)", timeout=5000 * SLOW)
        assert p.evaluate("() => JSON.stringify([DOJUTSU.state.curEntry.eye.id, DOJUTSU.cfg.glow])") == before, f"Import accepted {text}"
        p.evaluate("() => { document.getElementById('toast').textContent = ''; }")
    p.set_input_files("#file-in", {"name": "mine.json", "mimeType": "application/json", "buffer": b'{"glow": 41}'})
    p.wait_for_function("() => Math.round(DOJUTSU.cfg.glow * 100) === 41", timeout=5000 * SLOW)
    # A letter typed in a list of the Studio chooses an entry; it is not a shortcut
    p.evaluate("() => { DOJUTSU.openConfig(true); [...document.querySelectorAll('.p-tab')].find(b => b.textContent === 'LOOK').click(); document.getElementById('sel-charset').focus(); }")
    assert p.evaluate("() => document.activeElement.id") == "sel-charset"
    p.keyboard.press("c")
    assert p.evaluate("() => document.getElementById('panel').classList.contains('open')"), "Typing c in a list closed the Studio"
    p.keyboard.press("Escape")
    # A key wakes a sleeping eye
    p.evaluate("() => { document.activeElement.blur(); DOJUTSU.applyConfig({sleepMode: true, sleepSeconds: 10}); DOJUTSU.state.asleep = true; }")
    p.keyboard.press("j")
    p.wait_for_timeout(120)
    assert p.evaluate("() => !DOJUTSU.state.asleep && DOJUTSU.state.jutsuType > 0"), "J does not wake a sleeping eye"
    # A change is stored at once when the page is hidden
    now = p.evaluate("""() => { DOJUTSU.prop('glow', 77); Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
      document.dispatchEvent(new Event('visibilitychange')); return JSON.parse(localStorage.getItem('dojutsu_studio_v1')).cfg.glow; }""")
    assert now == 77, f"A change just before the page was hidden is not stored: {now}"
    # A reset stays a reset although another open page saves something afterwards
    go(p); p2 = go(ctx.new_page())
    p.evaluate("() => DOJUTSU.resetDefaults()")
    p2.wait_for_timeout(200 * SLOW)
    p2.mouse.click(480, 270)
    p2.wait_for_function("() => localStorage.getItem('dojutsu_studio_v1') !== null", timeout=5000 * SLOW)
    kept = p.evaluate(stored)
    assert kept["glow"] == 65 and kept["density"] == 12 and not kept["favorites"], f"A second page brought the settings back after a reset: {kept}"
    p2.close()
    # The window changes during a 9:16 clip: the clip keeps its size, and the picture fits the new window afterwards
    size = "() => { const c = document.getElementById('c'); return [c.width, c.height]; }"
    go(p, "?eye=kurama")
    # The six seconds of a clip can be over before a slow runner gets to the check, so here it runs until it is stopped
    p.evaluate("() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 6000 ? 600000 : ms, ...a); }")
    p.evaluate("() => document.getElementById('btn-recm').click()")
    p.wait_for_timeout(400 * SLOW)
    if p.evaluate(size) == [1080, 1920]:
        p.set_viewport_size({"width": 700, "height": 450})
        p.evaluate("() => DOJUTSU.prop('density', 18)")
        p.wait_for_timeout(200)
        now = p.evaluate(size), p.evaluate("() => document.getElementById('btn-recm').textContent")
        assert now[0] == [1080, 1920], f"The size of a clip changed while it was recorded: {now}"
        p.evaluate("() => document.getElementById('btn-recm').click()")
        p.wait_for_function("() => document.getElementById('btn-recm').textContent.startsWith('6s')", timeout=15000 * SLOW)
        assert p.evaluate(size) == [round(700 * TEST_SCALE), round(450 * TEST_SCALE)], f"The picture does not fit the window after a clip: {p.evaluate(size)}"
    # The click order "No change on click" stops the click, but not Auto-evolve; a locked eye stops both
    go(p)
    order = p.evaluate("""() => { const D = DOJUTSU, now = () => D.state.curEntry.eye.id, run = (n) => { for(let i = 0; i < n; i++) D.step(1 / 60); }, out = {};
      D.applyConfig({clickMode: 'single', autoEvolve: false}); run(60); let a = now(); D.click(480, 270); run(60); out.click = now() !== a;
      D.applyConfig({autoEvolve: true, autoEvolveSeconds: 3}); a = now(); run(900); out.auto = now() !== a;
      D.applyConfig({dualEye: true, secondEye: 'sukuna', dualClickSplit: true}); run(60); const r = D.cfg.secondEye; D.click(800, 270); run(30); out.right = D.cfg.secondEye !== r;
      a = now(); run(1800); out.both = now() !== a && D.cfg.secondEye !== r;
      D.applyConfig({dualEye: false}); D.prop('singleEye', 7); run(60); a = now(); run(900); out.locked = now() === a && D.cfg.singleLock === a; return out; }""")
    assert order == {"click": False, "auto": True, "right": False, "both": True, "locked": True}, f"No change on click: {order}"
    # What a host cannot do is not offered there: the full screen button, downloads, the file picker and the microphone
    for host, call, marked in (("Lively", "livelyPropertyListener('glow', 65)", ".host-hide"),
                               ("Wallpaper Engine", "wallpaperPropertyListener.applyUserProperties({glow: {value: 65}})", ".host-hide, .we-hide")):
        go(p)
        p.evaluate("() => { " + call + "; DOJUTSU.openConfig(true); }")
        shown = p.evaluate("(marked) => [...document.querySelectorAll(marked)].filter(e => getComputedStyle(e).display !== 'none' && !e.parentElement.closest(marked)).map(e => e.id || e.textContent.trim().slice(0, 40))", marked)
        assert not shown, f"Shown in {host} although it does not work there: {shown}"
    go(p, "?eye=kurama")
    # The long title of two eyes stays clear of the buttons
    p.evaluate("() => { DOJUTSU.applyConfig({dualEye: true, secondEye: 'rinne-sharingan'}); DOJUTSU.setEye('sasuke-rinnegan', true); }")
    for width in (610, 700, 860, 1000, 1200):
        p.set_viewport_size({"width": width, "height": 450})
        clear = p.evaluate("""() => { const r = document.createRange(), c = document.getElementById('corner').getBoundingClientRect(); r.selectNodeContents(document.getElementById('hud'));
          const h = r.getBoundingClientRect(); return h.right <= c.left || h.top >= c.bottom; }""")
        assert clear, f"The title lies under the buttons at {width} px"
    # The address of the Android app is no address for others, and its Studio offers no exports
    go(p, "?app=1&eye=kurama", url.replace("127.0.0.1", "dojutsu.localhost"))
    app = p.evaluate("""() => { DOJUTSU.openConfig(true); document.getElementById('btn-share').click();
      [...document.querySelectorAll('.p-tab')].find(b => b.textContent === 'MORE').click(); const shown = id => document.getElementById(id).getClientRects().length > 0;
      return [document.getElementById('share-url').value, shown('btn-export'), shown('btn-import'), shown('btn-mic'), shown('btn-reset')]; }""")
    assert app[0].startswith("https://myasincavdar.github.io/") and app[1:] == [False, False, False, True], f"Studio of the Android app: {app}"
    ctx.close()
    assert not errors, f"Page errors in everyday use: {errors}"


def check_engine(name: str, part: str, url: str, jutsu_ids: list[int]) -> str:
    """One part of run_engine_checks in a browser of its own; returns the browser version."""
    from playwright.sync_api import sync_playwright

    errors: list[str] = []
    with sync_playwright() as p:
        # Without a graphics card Firefox on Linux has WebGL2 only in a window (without a screen: xvfb-run)
        browser = getattr(p, name).launch(headless=not (name == "firefox" and sys.platform.startswith("linux")))

        def open_studio(query: str, **ctx_args):
            ctx = browser.new_context(**ctx_args)
            ctx.set_default_timeout(30000 * SLOW)
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.goto(url + query, wait_until="domcontentloaded")
            pg.wait_for_function("() => (window.DOJUTSU && window.DOJUTSU._stats) || document.getElementById('err').getClientRects().length")
            shown = pg.evaluate("() => window.DOJUTSU && window.DOJUTSU._stats ? '' : document.getElementById('err').innerText")
            assert not shown, f"{name}: the page does not start: {shown}"
            return pg

        if part == "phone":   # tap = next eye, and the Studio opens as a sheet that leaves the eye in view
            phone = {"viewport": {"width": 390, "height": 664}, "has_touch": True, "device_scale_factor": 1}
            if name != "firefox":   # Playwright has no phone mode for Firefox
                phone["is_mobile"] = True
            pg = open_studio("", **phone)
            before = pg.evaluate("() => window.DOJUTSU.state.curEntry.eye.id")
            pg.touchscreen.tap(195, 400)
            pg.wait_for_function("(b) => window.DOJUTSU.state.curEntry.eye.id !== b", arg=before)
            pg.evaluate("() => document.getElementById('cfg-btn').click()")
            pg.wait_for_function("() => Math.abs(document.getElementById('panel').getBoundingClientRect().bottom - innerHeight) < 1.5", timeout=5000 * SLOW)
            sheet = pg.evaluate("() => ({top: document.getElementById('panel').getBoundingClientRect().top, width: document.getElementById('panel').offsetWidth})")
            assert sheet["width"] == 390 and 250 < sheet["top"] < 330, f"{name}: Studio on a phone: {sheet}"
        else:                 # the shaders compile, the picture is neither black nor plain, a jutsu shows and ends
            pg = open_studio("?manual=1", viewport={"width": 480, "height": 270})
            pg.evaluate(ENGINE_HELPERS)
            lost = lambda bad: any(r[-1] == 0x9242 for r in bad)   # CONTEXT_LOST_WEBGL
            if part == "eyes":
                ids = pg.evaluate("() => window.DOJUTSU.eyes.map(e => e.id)")
                bad = [r for i in range(0, len(ids), 9) for r in pg.evaluate("(a) => eyeCheck(a)", ids[i:i + 9])]
                if lost(bad):
                    raise LostContext(f"{name}: the WebGL context was lost: {bad}")
                assert len(ids) == EXPECTED_EYES and not bad, f"{name}: eyes that do not draw [id, visible, GL error]: {bad}"
            else:
                ids = jutsu_ids[int(part)::2]
                bad = [r for i in range(0, len(ids), 4) for r in pg.evaluate("(a) => jutsuCheck(a)", ids[i:i + 4])]
                if lost(bad):
                    raise LostContext(f"{name}: the WebGL context was lost: {bad}")
                assert not bad, f"{name}: jutsu [id, started, difference, ended, GL error]: {bad}"
        version = browser.version
        browser.close()
    assert not errors, f"{name}: errors in the page:\n" + "\n".join(errors[:8])
    return version


def run_engine_checks(engines: list[str], required: bool) -> list[str]:
    """The page in the engines of other browsers (Firefox, Safari's WebKit): every eye, every jutsu, phone size.

    The full suite runs in Chrome only. With required=False an engine that is not installed is skipped with a note.
    """
    from playwright.sync_api import sync_playwright

    notes: list[str] = []
    with sync_playwright() as p:
        present = [n for n in engines if required or Path(getattr(p, n).executable_path).exists()]
    notes += [f"ENGINE SKIPPED: {n} is not installed (python -m playwright install {n})" for n in engines if n not in present]
    jutsu_ids = [j for j in BUILD.parse_js_array((STUDIO_DIR / "index.html").read_text(encoding="utf-8"), "LIVELY_JUTSU_OVERRIDES", numeric=True) if j]
    httpd, port = start_http_server(ROOT)
    url = f"http://127.0.0.1:{port}/dojutsu-studio/index.html"

    def check(*part) -> str:
        try:
            return check_engine(*part)
        except LostContext as exc:   # once is the computer, twice is the page
            print(f"  [NOTE] {exc}\n         Trying again.")
            return check_engine(*part)

    try:
        # The parts don't depend on each other: each one gets a browser and a thread (Playwright needs one per thread)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
            jobs = {n: [pool.submit(check, n, part, url, jutsu_ids) for part in ("0", "1", "eyes", "phone")] for n in present}
            for n, parts in jobs.items():
                version = [f.result() for f in parts][0]
                notes.append(f"ENGINE OK: {n} {version} | {EXPECTED_EYES} eyes and {len(jutsu_ids)} jutsu draw | tap and Studio at phone size")
    finally:
        httpd.shutdown()
    return notes


def run_parts(jobs: int) -> tuple[list[str], list[str]]:
    """All RUNTIME_PARTS, each group in a process of its own. Returns the notes in the usual order and what failed."""
    assert sorted(",".join(SIDE_BY_SIDE + ALONE).split(",")) == sorted(RUNTIME_PARTS), "Every part must run exactly once"
    notes: dict[str, list[str]] = {}
    failed: list[str] = []

    def run(group: str) -> None:
        start = time.monotonic()
        res = subprocess.run([sys.executable, "-X", "utf8", __file__, "--parts", group], capture_output=True, text=True, encoding="utf-8", errors="replace")
        notes[group] = [line.split("[PASS] ", 1)[1] for line in res.stdout.splitlines() if "[PASS] " in line]
        print(f"  {'done  ' if res.returncode == 0 else 'FAILED'} {group} ({time.monotonic() - start:.0f} s)", flush=True)
        if res.returncode:
            failed.append(f"{group}:\n{(res.stderr or res.stdout)[-3000:]}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(run, SIDE_BY_SIDE))
    for group in ALONE:
        run(group)
    return [n for group in SIDE_BY_SIDE + ALONE for n in notes[group]], failed


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Dojutsu ASCII Wallpaper Studio")
    ap.add_argument("--static-only", action="store_true", help="Skip Playwright GPU runtime tests")
    ap.add_argument("--engines", metavar="NAMES", help="Only test the page in these browser engines (firefox,webkit,chromium), on any system")
    ap.add_argument("--parts", metavar="NAMES", help=f"Only these parts of the tests in Chrome: {','.join(RUNTIME_PARTS)}")
    ap.add_argument("--jobs", type=int, default=len(SIDE_BY_SIDE) if (os.cpu_count() or 1) >= 12 else 1,
                    help="How many groups of the tests in Chrome run side by side (default: 4 with 12 or more processors, else 1)")
    args = ap.parse_args()

    if args.parts:
        parts = tuple(args.parts.split(","))
        if not set(parts) <= set(RUNTIME_PARTS):
            ap.error(f"unknown part, choose from {','.join(RUNTIME_PARTS)}")
        for line in run_runtime_checks(parts):
            print("  [PASS]", line)
        print("=== PARTS PASSED ===")
        return 0

    if args.engines:
        for line in run_engine_checks(args.engines.split(","), required=True):
            print("  [PASS]", line)
        print("=== ENGINE CHECKS PASSED ===")
        return 0

    all_notes = run_static_checks()
    all_notes.extend(run_security_checks())
    all_notes.extend(run_rgb_bridge_checks())
    if not args.static_only:
        notes, failed = run_parts(max(1, args.jobs))
        if failed:
            print("\n=== FAILED ===\n" + "\n\n".join(failed))
            return 1
        all_notes.extend(notes)
        all_notes.extend(run_engine_checks(["firefox", "webkit"], required=False))

    print("\n=== DOJUTSU STUDIO VERIFICATION REPORT ===")
    for line in all_notes:
        print("  [PASS]", line)
    print("=== ALL CHECKS PASSED (0 ERRORS) ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
