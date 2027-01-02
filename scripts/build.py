#!/usr/bin/env python3
"""
Dojutsu ASCII Wallpaper Studio: build script

Reads the eye, theme, preset and Lively / Wallpaper Engine tables from `dojutsu-studio/index.html` and regenerates:
  - dojutsu-studio/config.json
  - dojutsu-studio/LivelyInfo.json
  - dojutsu-studio/LivelyProperties.json
  - wallpaper-engine/project.json (+ index.html, config.json, LICENSE, NOTICE.md)
  - gallery.html (/* EYES_DATA_START */ ... /* EYES_DATA_END */)
  - DOJUTSU-STUDIO-Lively.zip (flat-root, standard Lively edition = the dojutsu-studio folder)
  - DOJUTSU-STUDIO-Lively-Reactive.zip (flat-root, + system audio & CPU/GPU feeds)
  - DOJUTSU-STUDIO-WallpaperEngine.zip (flat-root)

Usage:
    python scripts/build.py

The square Wallpaper Engine Workshop preview (wallpaper-engine/preview.gif) is rendered separately with
`python scripts/render_previews.py` (needs Playwright and Pillow).
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import io
import json
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STUDIO_DIR = ROOT / "dojutsu-studio"
WE_DIR = ROOT / "wallpaper-engine"
INDEX_HTML = STUDIO_DIR / "index.html"
GALLERY_HTML = ROOT / "gallery.html"
VERSION = 11

# Public project page (GitHub repository URL). Shown as the "Contact" link in Lively; leave empty for none.
REPO_URL = "https://github.com/myasincavdar/dojutsu-ascii-wallpaper-studio"
# Wallpaper Engine writes "workshopid" into project.json on the first Workshop upload. Put that number here, or every
# rebuild drops it and the next upload from the editor creates a new Workshop item instead of updating this one.
WE_WORKSHOP_ID = "3859034786"
AUTHOR = "myasincavdar"  # GitHub username

# Lively editions. Lively keeps a service running for as long as a wallpaper that asked for it is shown, whether or not
# the page uses the data (measured on Lively 2.2.1, steady state: system audio ~0.5 CPU core, CPU/GPU monitor ~0.8 core,
# Now-Playing + pause events ~0). Both reactive features are off by default, so:
#  - standard edition: Type 1 (web) + Now-Playing (livelyCurrentTrack) + pause (livelyWallpaperPlaybackChanged) only
#  - Reactive edition: Type 2 (webaudio -> livelyAudioListener) + CPU/GPU load (livelySystemInformation) as well
LIVELY_TYPE_WEB = 1
LIVELY_TYPE_WEBAUDIO = 2
LIVELY_ARGUMENTS = "--system-nowplaying --pause-event true"
LIVELY_REACTIVE_ARGUMENTS = "--system-information --system-nowplaying --pause-event true"
LIVELY_REACTIVE_ONLY_PROPS = ("audioReactive", "audioSens", "systemStress")
LIVELY_ZIP = "DOJUTSU-STUDIO-Lively.zip"
LIVELY_REACTIVE_ZIP = "DOJUTSU-STUDIO-Lively-Reactive.zip"
WE_ZIP = "DOJUTSU-STUDIO-WallpaperEngine.zip"
WINDOWS_ZIP = "DOJUTSU-STUDIO-Windows.zip"
# Files of the Windows package (screen saver, standalone launcher, gallery, RGB bridge), as source -> path in the ZIP.
# DojutsuStudio.scr is built by windows-standalone\build-scr.bat, which only runs on Windows.
WINDOWS_ZIP_FILES = [
    ("windows-standalone/DojutsuStudio.scr", "windows-standalone/DojutsuStudio.scr"),
    ("windows-standalone/DojutsuStudio.cs", "windows-standalone/DojutsuStudio.cs"),
    ("windows-standalone/build-scr.bat", "windows-standalone/build-scr.bat"),
    ("windows-standalone/Install-ScreenSaver.bat", "windows-standalone/Install-ScreenSaver.bat"),
    ("windows-standalone/Launch-Dojutsu-Studio.bat", "windows-standalone/Launch-Dojutsu-Studio.bat"),
    ("windows-standalone/README-Windows.txt", "windows-standalone/README-Windows.txt"),
    ("dojutsu-studio/index.html", "dojutsu-studio/index.html"),
    ("dojutsu-studio/config.json", "dojutsu-studio/config.json"),
    ("rgb-bridge/dojutsu_rgb_bridge.py", "rgb-bridge/dojutsu_rgb_bridge.py"),
    ("rgb-bridge/Start-RGB-Bridge.bat", "rgb-bridge/Start-RGB-Bridge.bat"),
    ("rgb-bridge/start-rgb-bridge.sh", "rgb-bridge/start-rgb-bridge.sh"),
    ("rgb-bridge/Autostart-On.bat", "rgb-bridge/Autostart-On.bat"),
    ("rgb-bridge/Autostart-Off.bat", "rgb-bridge/Autostart-Off.bat"),
    ("rgb-bridge/README-RGB.md", "rgb-bridge/README-RGB.md"),
    ("gallery.html", "gallery.html"),
    ("LICENSE", "LICENSE"),
    ("NOTICE.md", "NOTICE.md"),
] + [(f"gallery/{p.name}", f"gallery/{p.name}") for p in sorted((ROOT / "gallery").glob("*.webp"))]   # pictures of the eyes

# The RGB bridge with its own Python, for users of Lively and Wallpaper Engine who have no Python
RGB_ZIP = "DOJUTSU-STUDIO-RGB-Bridge.zip"
RGB_ZIP_FILES = [
    ("rgb-bridge/Start-RGB-Bridge.bat", "Start-RGB-Bridge.bat"),
    ("rgb-bridge/start-rgb-bridge.sh", "start-rgb-bridge.sh"),   # Linux and macOS, with the Python of the system
    ("rgb-bridge/Autostart-On.bat", "Autostart-On.bat"),
    ("rgb-bridge/Autostart-Off.bat", "Autostart-Off.bat"),
    ("rgb-bridge/dojutsu_rgb_bridge.py", "dojutsu_rgb_bridge.py"),
    ("rgb-bridge/README-RGB.md", "README-RGB.md"),
    ("LICENSE", "LICENSE"),
    ("NOTICE.md", "NOTICE.md"),
]
# The rename fix for Lively. LivelyRenameFix.exe is built by lively-rename-fix\build.bat, which only runs on Windows.
RENAME_FIX_ZIP = "DOJUTSU-STUDIO-Lively-Rename-Fix.zip"
RENAME_FIX_ZIP_FILES = [
    ("lively-rename-fix/LivelyRenameFix.exe", "LivelyRenameFix.exe"),
    ("lively-rename-fix/README.txt", "README.txt"),
    ("lively-rename-fix/LivelyRenameFix.cs", "LivelyRenameFix.cs"),
    ("lively-rename-fix/LivelyRenameFix.manifest", "LivelyRenameFix.manifest"),
    ("lively-rename-fix/build.bat", "build.bat"),
    ("LICENSE", "LICENSE"),
]
# "Windows embeddable package (64-bit)" of python.org. Its files are signed by the Python Software Foundation and packed
# unchanged. To update it, copy the link and the SHA-256 from the release page of the new version.
PYTHON_EMBED_URL = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
PYTHON_EMBED_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"

# Wallpaper Engine Workshop preview: square GIF, <= 256x256, hard limit 1 MB (500 KB recommended)
WE_PREVIEW_NAME = "preview.gif"
WE_PREVIEW_MAX_BYTES = 1_000_000

# Wallpaper Engine display conditions: dependent options are only shown when their master toggle is on
WE_CONDITIONS = {
    "theme": "useEyeTheme.value == false",
    "customMainColor": "customColorEnabled.value == true",
    "customHotColor": "customColorEnabled.value == true",
    "dualPreset": "dualEye.value == true",
    "secondEye": "dualEye.value == true",
    "eyeGap": "dualEye.value == true",
    "dualClickSplit": "dualEye.value == true",
    "dualClickPairs": "dualEye.value == true",
    "clock12h": "showClock.value == true",
    "clockSeconds": "showClock.value == true",
    "clockDate": "showClock.value == true",
    "clockSize": "showClock.value == true",
    "ownTitle": "showHud.value == true",
    "ownSub": "showHud.value == true",
    "ownKanji": "titleKanji.value != 0",
    "ownChars": "charset.value == 9",
    "clockPos": "showClock.value == true",
    "hudPos": "showHud.value == true",
    "titleName": "showHud.value == true",
    "titleSub": "showHud.value == true",
    "titleCount": "showHud.value == true",
    "titleSize": "showHud.value == true",
    "kanjiSize": "titleKanji.value != 0",
    "jutsuHold": "jutsuOn.value == true",
    "jutsuOverride": "jutsuOn.value == true",
    "jutsuAuto": "jutsuOn.value == true",
    "dayStartHour": "dayNightMode.value == true",
    "nightStartHour": "dayNightMode.value == true",
    "sleepSeconds": "sleepMode.value == true",
    "audioSens": "audioReactive.value == true",
    "rgbBrightness": "rgbSync.value == true",
    "fps": "perfProfile.value == 0",
    "renderScale": "perfProfile.value == 0",
    "autoScale": "perfProfile.value == 0",
    "calmFps": "perfProfile.value == 0",
}

# Wallpaper Engine shows no help text, so a label says what it needs to: its own FPS setting is the upper limit
WE_TEXT = {"fps": "FPS limit (up to Wallpaper Engine's FPS)"}
LIVELY_ONLY_PROPS = {"resetDefaults", "showMedia", "mediaTheme", "systemStress"}

# Dropdown labels (an eye without an entry uses its `name`)
EYE_DROPDOWN_LABELS = {
    "one-tomoe": "One Tomoe",
    "two-tomoe": "Two Tomoe",
    "three-tomoe": "Three Tomoe",
    "itachi-ms": "Itachi - Mangekyo",
    "sasuke-ms": "Sasuke - Mangekyo",
    "obito-ms": "Obito / Kakashi - Kamui",
    "madara-ms": "Madara - Mangekyo",
    "izuna-ms": "Izuna - Mangekyo",
    "shisui-ms": "Shisui - Kotoamatsukami",
    "fugaku-ms": "Fugaku - Mangekyo",
    "shin-ms": "Shin - Mangekyo",
    "indra-ms": "Indra - Spiral Mangekyo",
    "sarada-ms": "Sarada - Sun Mangekyo",
    "naori-ms": "Naori - Izanami Mangekyo",
    "naka-ms": "Naka - Mangekyo",
    "baru-ms": "Baru - Mangekyo",
    "rai-ms": "Rai - Mangekyo",
    "hagoromo-ms": "Hagoromo - Mangekyo",
    "sasuke-ems": "Sasuke - Eternal Mangekyo",
    "madara-ems": "Madara - Eternal Mangekyo",
    "rinnegan": "Rinnegan - Samsara",
    "sasuke-rinnegan": "Sasuke - Six-Tomoe Rinnegan",
    "momoshiki-gold": "Momoshiki - Golden Rinnegan",
    "momoshiki-red": "Momoshiki - Red Rinnegan",
    "urashiki-blue": "Urashiki - Blue 6-Tomoe Rinnegan",
    "rinne-sharingan": "Rinne-Sharingan - Tsukuyomi",
    "byakugan": "Byakugan - Hyuga (Lavender)",
    "otsutsuki-byakugan": "Byakugan - Otsutsuki (Ice Blue)",
    "golden-byakugan": "Byakugan - Golden (Momoshiki)",
    "tenseigan": "Tenseigan - Toneri / Hamura",
    "jougan": "Jougan - Boruto",
    "kokugan": "Kokugan - Isshiki / Kawaki",
    "senrigan": "Senrigan - Eida",
    "ketsuryugan": "Ketsuryugan - Chinoike",
    "sage-mode": "Sage Mode - Toad",
    "snake-sage": "Snake Sage - Kabuto / Mitsuki",
    "orochimaru": "Orochimaru - Serpent",
    "kurama": "Kurama - Nine-Tails",
    "six-paths": "Six Paths - Sage + Kurama",
    "ranmaru": "Ranmaru - Crimson Mist",
    "shion": "Shion - Prophecy Eye",
    "kogan": "Kogan - Golden Clairvoyance",
    "gojo-six-eyes": "Gojo Satoru - Six Eyes (JJK)",
    "sukuna": "Ryomen Sukuna (JJK)",
    "geass": "Lelouch - Geass (Code Geass)",
    "kurapika": "Kurapika - Scarlet Eyes (HxH)",
    "kaneki": "Ken Kaneki - Kakugan (Tokyo Ghoul)",
    "makima": "Makima - Control Devil (CSM)",
    "almighty": "Yhwach - The Almighty (Bleach)",
    "eren-founding": "Eren - Founding Titan (AoT)",
    "ichigo-hollow": "Ichigo - Hollowfied / Vasto Lorde (Bleach)",
    "soul-king": "Soul King Adnyeus - 4-Pupil Almighty (Bleach)",
    "ulquiorra": "Ulquiorra - Segunda Etapa (Bleach)",
    "rukia-bankai": "Rukia - Hakka no Togame Bankai (Bleach)",
    "shukaku": "Shukaku - One-Tail",
    "kokushibo": "Kokushibo - Upper Moon One (Demon Slayer)",
    "jinwoo": "Sung Jinwoo - Shadow Monarch (Solo Leveling)",
    "shiki": "Shiki Ryougi - Mystic Eyes (Kara no Kyoukai)",
}

SECOND_EYE_LABELS = {
    "mirror": "Mirror Active Eye",
    "gojo-six-eyes": "Gojo Satoru - Six Eyes",
    "sukuna": "Ryomen Sukuna",
    "geass": "Lelouch - Geass",
    "kaneki": "Ken Kaneki - Kakugan",
    "makima": "Makima - Control Devil",
}

PRESET_LABELS = {
    None: "config.json (Custom)",
    "all": "All {n} Eyes (Naruto + Bonus Anime)",
    "naruto": "All {n} Naruto & Boruto Dojutsu",
    "sharingan": "All Sharingan & Mangekyo ({n})",
    "rinnegan": "All Rinnegan ({n})",
    "byakugan": "Byakugan / Tenseigan / Jougan ({n})",
    "otsutsuki": "Otsutsuki & Boruto ({n})",
    "sage": "Sage & Serpent / Bijuu ({n})",
    "special": "Special / Movie / Novel ({n})",
    "classic": "Classic Evolution ({n})",
    "sasuke": "Sasuke Path ({n})",
    "madara": "Madara Path ({n})",
    "bonus": "Bonus Anime Eyes ({n})",
}

# Labels of the host dropdowns, keyed by the ids in the matching LIVELY_* table of index.html
DUAL_PRESET_LABELS = {
    None: "Custom (Use Right Eye below)",
    ("sasuke-ems", "sasuke-rinnegan"): "Sasuke (EMS + 6-Tomoe Rinnegan)",
    ("obito-ms", "rinnegan"): "Obito (Kamui + Rinnegan)",
    ("kokugan", "otsutsuki-byakugan"): "Isshiki (Kokugan + Otsutsuki Byakugan)",
    ("madara-ems", "rinnegan"): "Madara (EMS + Rinnegan)",
    ("obito-ms", "three-tomoe"): "Kakashi (Kamui + 3-Tomoe)",
    ("jougan", "byakugan"): "Boruto (Jougan + Byakugan)",
    ("gojo-six-eyes", "sukuna"): "Gojo + Sukuna (Six Eyes + King of Curses)",
    ("kaneki", "kurapika"): "Kaneki + Kurapika (Kakugan + Scarlet Eyes)",
    ("geass", "geass"): "Lelouch (Geass in both eyes)",
}
CLICK_MODE_LABELS = {"sequence": "Sequence", "random": "Random", "single": "No change on click"}
BEHAVIOR_LABELS = {
    "normal": "Normal (Default)",
    "itachi": "Itachi (Calm / Half-Lidded)",
    "predator": "Predator (Kurama / Aggressive)",
    "hypnotic": "Hypnotic (Tsukuyomi Stare)",
}
ATMOSPHERE_LABELS = {
    "rain": "Classic Rain & Dust (Default)",
    "amegakure": "Amegakure Rain & Lightning",
    "bloodmoon": "Crimson Tsukuyomi Moon",
    "embers": "Ember & Ash Storm",
    "none": "None (Pure Black)",
}
PERF_LABELS = {
    "custom": "Own settings (Default)",
    "saver": "Power saver",
    "balanced": "Balanced",
    "quality": "Best quality",
}
KANJI_LABELS = {"off": "Off (Default)", "above": "Above the title", "right": "Upright, right edge", "left": "Upright, left edge"}
POSITION_LABELS = {
    "top-center": "Top center",
    "top-left": "Top left",
    "top-right": "Top right",
    "bottom-center": "Bottom center",
    "bottom-left": "Bottom left",
    "bottom-right": "Bottom right",
}
CHARSET_LABELS = {"ascii": "ASCII (Default)", "katakana": "Katakana", "braille": "Braille Dots", "binary": "Binary (01)",
                  "seals": "Hand seals (zodiac kanji)", "hiragana": "Hiragana", "runes": "Runes", "blocks": "Blocks", "dots": "Manga dots",
                  "own": "Own text / name of the eye"}
JUTSU_LABELS = {
    0: "Auto (each eye's own jutsu)",
    3: "Amaterasu (Black Flames)",
    2: "Tsukuyomi (Red Sky Genjutsu)",
    1: "Kamui (Space-Time Vortex)",
    4: "Shinra Tensei (Repulsion Wave)",
    5: "Byakugan (360° Vision)",
    7: "Kotoamatsukami (Shisui Genjutsu)",
    8: "Izanami (Time Loop)",
    9: "Daikokuten (Black Cubes)",
    10: "Omnipotence (Rewrite Wave)",
    11: "Tailed Beast Bomb (Kurama)",
    12: "Susanoo",
    13: "Chibaku Tensei (Gravity Sphere)",
    14: "Infinite Tsukuyomi (Rinne Moon)",
    15: "Eight Trigrams Palm Rotation (Kaiten)",
    16: "Truth-Seeking Balls",
    17: "Unlimited Void (Gojo)",
    18: "Malevolent Shrine (Sukuna)",
    19: "Geass (Lelouch)",
    20: "Getsuga Tensho (Ichigo)",
    21: "Cero Oscuras (Ulquiorra)",
    22: "Hakka no Togame (Rukia)",
    23: "Kagune (Kaneki)",
    24: "Chain Jail (Kurapika)",
    25: "Domination (Makima)",
    26: "The Almighty (Yhwach)",
    27: "The Paths (Eren)",
    28: "Sage Art: Rasenshuriken (Naruto)",
    29: "Genjutsu (Sharingan)",
    30: "Ohirume (Sarada)",
    31: "Object Manipulation (Shin)",
    32: "Blood Dragon Ascension (Chinoike)",
    33: "Dimensional Path (Boruto)",
    34: "Chakra Ghosts (Ranmaru)",
    35: "Shrine Seal (Shion)",
    36: "Clairvoyance (Kogan)",
    37: "Genjutsu (Ketsuryugan)",
    38: "Amenotejikara (Sasuke)",
    39: "Ninjutsu Absorption (Momoshiki)",
    40: "Chakra Fishing (Urashiki)",
    41: "Eight Branches (Orochimaru)",
    42: "Golden Wheel (Toneri)",
    43: "Amenominaka (Kaguya)",
    44: "White Rage (Kabuto)",
    45: "Moon Breathing (Kokushibo)",
    46: "Sand Burial (Shukaku)",
    47: "Arise (Sung Jinwoo)",
    48: "Lines of Death (Shiki)",
}
# Number of jutsu for descriptions: the override list (0 = Auto excluded) plus Izanagi (id 6), which is a state of the
# Izanagi eyes and has no entry in the list
# Seconds between two casts
JUTSU_AUTO_LABELS = {
    0: "Off",
    30: "Every 30 seconds",
    60: "Every minute",
    120: "Every 2 minutes",
    300: "Every 5 minutes",
    600: "Every 10 minutes",
}
N_JUTSU = len([k for k in JUTSU_LABELS if k]) + 1
# Expression of the computed "naruto" preset in index.html; build.py evaluates it in Python (see parse_index_html)
NARUTO_PRESET_JS = "EYES.filter(e => e.cat !== 'Bonus Anime').map(e => e.id)"


def check(condition: object, message: str) -> None:
    """Build validation that also runs under `python -O` (assert statements would be skipped there)."""
    if not condition:
        raise SystemExit(f"[BUILD ERROR] {message}")


def labels_for(ids: list, table: dict, table_name: str) -> list[str]:
    """Dropdown labels in the order of the JS table, matched by id, so a reordered or extended table can't shift them."""
    missing = [i for i in ids if i not in table]
    check(not missing, f"No label for {missing} in {table_name} (scripts/build.py)")
    return [table[i] for i in ids]


def hex_to_we_color(hex_str: str) -> str:
    h = hex_str.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    return f"{r:.3f} {g:.3f} {b:.3f}"


def extract_js_block(text: str, pattern: str, name: str) -> str:
    m = re.search(pattern, text, re.S)
    if not m:
        raise ValueError(f"Could not locate `{name}` in {INDEX_HTML}")
    return m.group(1)


def parse_string_array(arr_src: str) -> list[str | None]:
    items: list[str | None] = []
    for tok in re.findall(r"null|'([^']*)'|\"([^\"]*)\"", arr_src):
        if tok == ("", ""):
            items.append(None)
        else:
            items.append(tok[0] or tok[1])
    return items


def js_entries(src: str, name: str) -> list[str]:
    """Split a JS array of `{id:...}` object literals into one chunk per entry."""
    chunks = src.split("{id:")[1:]
    check(chunks, f"No entries found in {name}")
    return chunks


def js_field(chunk: str, field: str, pattern: str, name: str) -> str:
    m = re.search(rf"\b{field}:\s*{pattern}", chunk)
    entry = chunk.strip()[:60]
    check(m, f"{name} entry `{{id:{entry}...` has no readable `{field}`")
    return m.group(1)


def parse_js_array(html: str, name: str, numeric: bool = False) -> list:
    src = extract_js_block(html, rf"const {name}\s*=\s*\[(.*?)\];", name)
    if numeric:
        values = [int(x) for x in re.findall(r"-?\d+", src)]
        check(len(values) == src.count(",") + 1, f"{name} must contain plain integers only")
        return values
    values = parse_string_array(src)
    check(len(values) == src.count(",") + 1 - src.rstrip().endswith(","), f"{name} must contain plain strings or null only")
    return values


class JsExpression(str):
    """A DEFAULT_CONFIG value that is code, not a literal (handled explicitly in build_config_json)."""


def parse_default_config(html: str) -> dict:
    src = extract_js_block(html, r"const DEFAULT_CONFIG\s*=\s*\{(.*?)\n\};", "DEFAULT_CONFIG")
    out: dict = {}
    for raw in src.splitlines():
        line = raw.strip().rstrip(",")
        if not line or line.startswith("//"):
            continue
        m = re.fullmatch(r"([A-Za-z0-9_]+)\s*:\s*(.+)", line)
        check(m, f"Unreadable DEFAULT_CONFIG line: {line}")
        key, val = m.group(1), m.group(2).strip()
        if val in ("true", "false"):
            out[key] = val == "true"
        elif re.fullmatch(r"-?\d+", val):
            out[key] = int(val)
        elif re.fullmatch(r"-?\d*\.\d+", val):
            out[key] = float(val)
        elif re.fullmatch(r"'[^'\\]*'", val):
            out[key] = val[1:-1]
        elif val == "[]":
            out[key] = []
        else:
            out[key] = JsExpression(val)
    return out


def parse_index_html() -> dict:
    html = INDEX_HTML.read_text(encoding="utf-8")

    # 1. THEMES
    themes_src = extract_js_block(html, r"const THEMES\s*=\s*\[(.*?)\];", "THEMES")
    themes = []
    for chunk in js_entries(themes_src, "THEMES"):
        themes.append({
            "id": js_field("id:" + chunk, "id", r"'([^']+)'", "THEMES"),
            "name": js_field(chunk, "name", r"'([^']+)'", "THEMES"),
            "css": js_field(chunk, "css", r"'([^']+)'", "THEMES"),
        })
    theme_ids = [t["id"] for t in themes]
    check(len(theme_ids) == len(set(theme_ids)), f"Duplicate THEMES ids: {theme_ids}")

    # 2. EYES
    eyes_src = extract_js_block(html, r"const EYES\s*=\s*\[(.*?)\];", "EYES")
    eyes = []
    for chunk in js_entries(eyes_src, "EYES"):
        chunk = "id:" + chunk
        eyes.append({
            "id": js_field(chunk, "id", r"'([^']+)'", "EYES"),
            "shader": int(js_field(chunk, "shader", r"(\d+)", "EYES")),
            "cat": js_field(chunk, "cat", r"'([^']+)'", "EYES"),
            "title": js_field(chunk, "title", r"'([^']+)'", "EYES"),
            "name": js_field(chunk, "name", r"'([^']+)'", "EYES"),
            "sub": js_field(chunk, "sub", r"'([^']+)'", "EYES"),
            "theme": js_field(chunk, "theme", r"'([^']+)'", "EYES"),
        })
    eye_ids = [e["id"] for e in eyes]
    eye_map = {e["id"]: e for e in eyes}
    dupes = sorted({i for i in eye_ids if eye_ids.count(i) > 1})
    check(not dupes, f"Duplicate EYES ids: {dupes}")
    bad_themes = [e["id"] for e in eyes if e["theme"] not in theme_ids]
    check(not bad_themes, f"EYES with an unknown theme: {bad_themes}")

    # 3. DEFAULT_PRESETS (one `key: [...]` or computed expression per entry; entries may span lines)
    presets_src = extract_js_block(html, r"const DEFAULT_PRESETS\s*=\s*(?:dict\()?\{(.*?)\}\)?;", "DEFAULT_PRESETS")
    presets: dict[str, list[str]] = {}
    keys_in_src = re.findall(r"(?m)^\s*([A-Za-z0-9_]+)\s*:", presets_src)
    for m in re.finditer(r"(?ms)^\s*([A-Za-z0-9_]+)\s*:\s*(.*?)(?=^\s*[A-Za-z0-9_]+\s*:|\Z)", presets_src):
        key, rhs = m.group(1), m.group(2).strip().rstrip(",").strip()
        if key == "all":
            check(rhs == "EYES.map(e => e.id)", f"DEFAULT_PRESETS.all changed ({rhs}): update parse_index_html in build.py")
            presets[key] = list(eye_ids)
        elif key == "naruto":
            check(rhs == NARUTO_PRESET_JS, f"DEFAULT_PRESETS.naruto changed ({rhs}): update NARUTO_PRESET_JS and the rule in build.py")
            presets[key] = [e["id"] for e in eyes if e["cat"] != "Bonus Anime"]
        else:
            arr_m = re.fullmatch(r"\[(.*)\]", rhs, re.S)
            check(arr_m, f"DEFAULT_PRESETS.{key} must be an array of eye ids")
            ids = [x for x in parse_string_array(arr_m.group(1)) if x is not None]
            unknown = [x for x in ids if x not in eye_map]
            check(ids and not unknown, f"DEFAULT_PRESETS.{key} is empty or has unknown eyes: {unknown}")
            presets[key] = ids
    check(list(presets) == keys_in_src, f"Unreadable DEFAULT_PRESETS entries: {sorted(set(keys_in_src) - set(presets))}")

    # 4. LIVELY_* mappings (the index of each entry is the value a host dropdown sends)
    lively_preset_keys = parse_js_array(html, "LIVELY_PRESET_KEYS")
    lively_eye_order = [x for x in parse_js_array(html, "LIVELY_EYE_ORDER") if x is not None]
    lively_second_eyes = [x for x in parse_js_array(html, "LIVELY_SECOND_EYES") if x is not None]
    dual_src = extract_js_block(html, r"const LIVELY_DUAL_PRESETS\s*=\s*\[(.*?)\];", "LIVELY_DUAL_PRESETS")
    lively_dual_presets: list[tuple[str, str] | None] = [None] if dual_src.strip().startswith("null") else []
    for pm in re.finditer(r"\[\s*'([^']+)'\s*,\s*'([^']+)'\s*\]", dual_src):
        lively_dual_presets.append((pm.group(1), pm.group(2)))
    check(len(lively_dual_presets) == dual_src.count("null") + dual_src.count("["),
          "LIVELY_DUAL_PRESETS must contain null and ['left-eye', 'right-eye'] pairs only")

    # Canonical integrity checks
    check(set(lively_eye_order) == set(eye_ids) and len(lively_eye_order) == len(eyes),
          f"LIVELY_EYE_ORDER must list every eye once (missing: {sorted(set(eye_ids) - set(lively_eye_order))})")
    check(lively_preset_keys[-1] == "bonus", "The bonus preset must stay last in LIVELY_PRESET_KEYS")
    check(list(presets.keys())[-1] == "bonus", "The bonus preset must stay last in DEFAULT_PRESETS")
    for key in lively_preset_keys:
        if key is not None:
            check(key in presets, f"LIVELY_PRESET_KEYS entry '{key}' missing from DEFAULT_PRESETS")
    for sid in lively_second_eyes:
        check(sid == "mirror" or sid in eye_map, f"Unknown LIVELY_SECOND_EYES entry: {sid}")
    for pair in lively_dual_presets:
        if pair is not None:
            check(pair[0] in eye_map and pair[1] in eye_map, f"Unknown dual preset pair: {pair}")

    return {
        "themes": themes,
        "eyes": eyes,
        "eye_map": eye_map,
        "presets": presets,
        "defaults": parse_default_config(html),
        "lively_preset_keys": lively_preset_keys,
        "lively_eye_order": lively_eye_order,
        "lively_second_eyes": lively_second_eyes,
        "lively_dual_presets": lively_dual_presets,
        "lively_click_modes": parse_js_array(html, "LIVELY_CLICK_MODES"),
        "lively_charsets": parse_js_array(html, "LIVELY_CHARSETS"),
        "lively_behaviors": parse_js_array(html, "LIVELY_BEHAVIORS"),
        "lively_atmos": parse_js_array(html, "LIVELY_ATMOS"),
        "lively_positions": parse_js_array(html, "LIVELY_POSITIONS"),
        "lively_kanji": parse_js_array(html, "KANJI_MODES"),
        "lively_perf_profiles": parse_js_array(html, "LIVELY_PERF_PROFILES"),
        "lively_jutsu_overrides": parse_js_array(html, "LIVELY_JUTSU_OVERRIDES", numeric=True),
        "lively_jutsu_auto": parse_js_array(html, "LIVELY_JUTSU_AUTO", numeric=True),
    }


def build_config_json(data: dict) -> dict:
    """config.json = DEFAULT_CONFIG from index.html (same keys, same order, same values) plus a `_help` block."""
    cfg: dict = {}
    for key, val in data["defaults"].items():
        if key == "customScenes":
            check(val == "dict()", f"DEFAULT_CONFIG.customScenes changed ({val}): update build_config_json")
            cfg[key] = {}
        elif key == "playlist":
            check(val == "DEFAULT_PRESETS.all.slice()", f"DEFAULT_CONFIG.playlist changed ({val}): update build_config_json")
            cfg[key] = list(data["presets"]["all"])
        elif key == "presets":
            check(val == "DEFAULT_PRESETS", f"DEFAULT_CONFIG.presets changed ({val}): update build_config_json")
            cfg[key] = data["presets"]
        else:
            check(not isinstance(val, JsExpression), f"DEFAULT_CONFIG.{key} = {val} is not a plain value")
            cfg[key] = val
    cfg.update({
        "_help": {
            "titleName": "Lines of the title, each true or false: titleName (name), titleSub (second line), titleCount (counter). titleSize and kanjiSize are percent (50 to 180)",
            "ownChars": "For charset own: the text the picture is written with. Empty = Japanese name of each eye",
            "ownTitle": "Your own texts instead of the names: ownTitle, ownSub (second line) and ownKanji (in the place of the Japanese name). Empty = name of the eye",
            "clockSize": "Percent (50 to 400). clockSeconds and clockDate show the seconds and the date",
            "titleKanji": "Japanese name of the eye: off, above (the title), right or left (upright at that edge of the screen)",
            "glitchOn": "false = no glitch effect: not by itself, not when the eye changes, not after four quick clicks and not with G",
            "clickOn": "false = clicks, taps, long presses and right-clicks on the picture do nothing; keys and the Studio still work",
            "clickMode": "sequence | random | single (no change on click)",
            "secondEye": "'mirror' or any eye ID for heterochromia when dualEye is true",
            "dualClickPairs": "true = in dualEye mode a click changes both eyes to the next combo (not used while dualClickSplit is true)",
            "dualPairs": "Your own dual-eye combos, e.g. [[\"itachi-ms\", \"shisui-ms\"]]: [left eye, right eye or 'mirror']",
            "charset": "ascii | katakana | braille | binary",
            "atmosphere": "rain | amegakure | bloodmoon | embers | none",
            "behavior": "normal | itachi | predator | hypnotic",
            "dayStartHour": "0..23 hour when Day eye activates (when dayNightMode is true)",
            "nightStartHour": "0..23 hour when Night eye activates (when dayNightMode is true)",
            "clock12h": "true = 12-hour clock (9:41:05 PM), false = 24-hour clock (21:41:05)",
            "eyeGap": "25..75 spacing (%) between the eyes in dualEye mode (48 = default; higher for ultrawide/dual monitor)",
            "rgbBrightness": "10..100 brightness (%) of the RGB sync",
            "audioSens": "25..200 sensitivity (%) of the audio reaction (100 = default); the volume does not matter",
            "fps": "10..144 frames per second at most",
            "perfProfile": "custom | saver | balanced | quality; a profile sets fps, renderScale, autoScale and calmFps together, custom uses the values below",
            "renderScale": "50..100 resolution (%) at which the picture is drawn; the layout stays the same",
            "autoScale": "true = lower the resolution only while the graphics card cannot keep up",
            "calmFps": "0 = off, 5..30 frames per second while the mouse has not moved for 2 seconds and no jutsu runs",
            "jutsuAutoSeconds": "0 = off, 10..3600 = the eye casts its jutsu by itself every so many seconds",
            "batterySaver": "true = use the profile saver while the PC runs on battery",
            "sleepMode": "Auto-close eye and drop to 12 FPS after sleepSeconds of mouse inactivity",
            "availableEyes": [e["id"] for e in data["eyes"]],
            "availableThemes": [t["id"] for t in data["themes"]],
        },
    })
    return cfg


def store_description(host: str, reactive: bool = False) -> str:
    """Description shown in Lively's library and on the Wallpaper Engine Workshop page. No counts, so that adding an
    eye or a jutsu needs no change here."""
    lively = host == "lively"
    paras = []
    if reactive:
        paras.append(
            "Reactive edition: it also reacts to system audio and CPU / GPU load. Lively's audio capture and hardware "
            "monitor then run for as long as the wallpaper is shown (about one CPU core). If you don't need that, use "
            "the standard edition.")
    paras.append(
        "Animated anime eyes drawn live in ASCII characters with WebGL2: the Sharingan, Mangekyo, Rinnegan, Byakugan "
        "and other dojutsu from Naruto and Boruto, plus eyes from Jujutsu Kaisen, Bleach, Code Geass, Hunter x Hunter, "
        "Tokyo Ghoul, Chainsaw Man, Attack on Titan, Demon Slayer, Solo Leveling and Kara no Kyoukai. Each eye has "
        "its own pattern, colors and movement: it follows the mouse, blinks, and its pattern turns.")
    panel = "Lively's Customise panel" if lively else "Wallpaper Engine's properties"
    extras = "a desktop clock, the playing track, a day eye and a night eye" if lively else         "a desktop clock, a day eye and a night eye"
    if reactive:
        audio = "reaction to system audio and CPU / GPU load"
    elif lively:
        audio = "in the Reactive edition, reaction to system audio and CPU / GPU load"
    else:
        audio = "reaction to the audio playing on the PC"
    paras.append("\n".join([
        "- Click to switch to the next eye, with a short morph between the two.",
        "- Hold the left mouse button for half a second to cast the eye's jutsu: Amaterasu, Tsukuyomi, Susanoo, Kamui, "
        "Shinra Tensei, Unlimited Void, Malevolent Shrine and others. Each eye casts its own techniques in turn.",
        f"- Choose the eyes, colors, background, eye movement and character set in {panel}, or in the Studio panel "
        "inside the wallpaper, which adds playlists, favorites and saved scenes.",
        f"- Optional, off by default: two different eyes side by side, {extras}, a sleep mode, OLED care (a slow "
        f"pixel shift) and{',' if lively and not reactive else ''} {audio}.",
        "- 60 FPS by default; it runs on integrated graphics.",
    ]))
    if lively:
        paras.append(
            "To open the Studio, click the desktop once, move the mouse to the top-right corner and click CONFIG. To "
            "keep Studio changes after a restart, turn on Lively Settings > Wallpaper > Web browser > Disk cache.")
    else:
        paras.append(
            "Wallpaper Engine passes only the mouse to wallpapers: hold the left button for a jutsu, and open the Studio "
            "with CONFIG in the top-right corner. Mouse input for wallpapers must be on in Wallpaper Engine's settings.")
    if REPO_URL:
        more = "The source code is" if lively else "The Lively, browser and screen saver versions and the source code are"
        paras.append(f"RGB keyboard sync needs the small RGB bridge program from GitHub. {more} there too: {REPO_URL}")
    paras.append("Nothing is sent over the network. This is an unofficial fan project; names and characters belong to "
                 "their rights holders.")
    return "\n\n".join(paras)


def build_lively_info(data: dict, reactive: bool = False) -> dict:
    return {
        "AppVersion": "2.2.1.0",
        "Title": "Dojutsu ASCII Wallpaper Studio (Reactive)" if reactive else "Dojutsu ASCII Wallpaper Studio",
        "Thumbnail": "thumbnail.jpg",
        "Preview": "preview.gif",
        "Desc": store_description("lively", reactive),
        "Author": AUTHOR,
        "License": "GPL-3.0-or-later",
        "Contact": REPO_URL or None,
        "Type": LIVELY_TYPE_WEBAUDIO if reactive else LIVELY_TYPE_WEB,
        "FileName": "index.html",
        "Arguments": LIVELY_REACTIVE_ARGUMENTS if reactive else LIVELY_ARGUMENTS,
        "IsAbsolutePath": False,
        "Tags": ["ascii", "dojutsu", "sharingan", "rinnegan", "byakugan", "naruto", "anime"]
        + (["audio", "interactive"] if reactive else ["interactive"]),
        "Version": VERSION,
    }


def check_property_defaults(data: dict, props: dict) -> None:
    """Every host property that mirrors a DEFAULT_CONFIG key must start at the same value as the page itself."""
    d = data["defaults"]
    dropdowns = {
        "clickMode": data["lively_click_modes"],
        "charset": data["lively_charsets"],
        "behavior": data["lively_behaviors"],
        "atmosphere": data["lively_atmos"],
        "hudPos": data["lively_positions"],
        "titleKanji": data["lively_kanji"],
        "clockPos": data["lively_positions"],
        "jutsuOverride": data["lively_jutsu_overrides"],
        "secondEye": data["lively_second_eyes"],
        "theme": [t["id"] for t in data["themes"]],
        "perfProfile": data["lively_perf_profiles"],
    }
    for key, spec in props.items():
        if key not in d:
            continue
        if key in dropdowns:
            shown = dropdowns[key][spec["value"]]
        else:
            shown = spec["value"]
        check(shown == d[key], f"Host default of '{key}' is {shown!r} but DEFAULT_CONFIG has {d[key]!r}")


def standard_lively_properties(full_props: dict) -> dict:
    """The standard Lively edition gets no system audio / CPU data, so it does not offer controls that need them."""
    return {k: v for k, v in full_props.items() if k not in LIVELY_REACTIVE_ONLY_PROPS}


def build_lively_properties(data: dict) -> dict:
    eye_map = data["eye_map"]
    presets = data["presets"]

    preset_items = []
    for k in data["lively_preset_keys"]:
        if k is None:
            preset_items.append(PRESET_LABELS[None])
        else:
            tmpl = PRESET_LABELS.get(k, f"{k.title()} ({{n}})")
            preset_items.append(tmpl.format(n=len(presets[k])))

    single_eye_items = ["Auto (Use Playlist)"] + [
        EYE_DROPDOWN_LABELS.get(eid, eye_map[eid]["name"])
        for eid in data["lively_eye_order"]
    ]

    theme_items = [
        t["name"].replace(" · ", " - ").replace("Sage/Kokugan", "Sage / Kokugan")
        for t in data["themes"]
    ]

    second_eye_items = [
        SECOND_EYE_LABELS.get(sid, EYE_DROPDOWN_LABELS.get(sid, eye_map[sid]["name"] if sid in eye_map else sid))
        for sid in data["lively_second_eyes"]
    ]

    dual_preset_items = labels_for(data["lively_dual_presets"], DUAL_PRESET_LABELS, "DUAL_PRESET_LABELS")

    return {
        "preset": {
            "type": "dropdown",
            "text": "Click playlist preset",
            "help": "Which eyes a click cycles through (or the playlist from config.json)",
            "value": 0,
            "items": preset_items,
        },
        "singleEye": {
            "type": "dropdown",
            "text": "Lock single eye",
            "help": "Show one eye instead of the playlist (Auto = use the playlist)",
            "value": 0,
            "items": single_eye_items,
        },
        "clickOn": {
            "type": "checkbox",
            "text": "React to clicks and taps",
            "help": "When off, a click, a tap or a long press on the wallpaper does nothing: the eye stays and no jutsu is cast. The eye still follows the mouse, and the CONFIG button, keys and automatic changes still work (on by default).",
            "value": True,
        },
        "clickMode": {
            "type": "dropdown",
            "text": "Click order",
            "help": "How a click moves through the playlist",
            "value": 0,
            "items": labels_for(data["lively_click_modes"], CLICK_MODE_LABELS, "CLICK_MODE_LABELS"),
        },
        "useEyeTheme": {
            "type": "checkbox",
            "text": "Canonical eye colors",
            "help": "Use each eye's own colors",
            "value": True,
        },
        "theme": {
            "type": "dropdown",
            "text": "Override theme",
            "help": "Color theme used when eye colors are off",
            "value": 0,
            "items": theme_items,
        },
        "customColorEnabled": {
            "type": "checkbox",
            "text": "Use custom RGB colors",
            "help": "Use the two colors below instead of the eye and theme colors (off by default)",
            "value": False,
        },
        "customMainColor": {
            "type": "color",
            "text": "Custom main eye color",
            "help": "Main iris and glow color when custom colors are on",
            "value": "#ff242e",
        },
        "customHotColor": {
            "type": "color",
            "text": "Custom highlight / hot glow",
            "help": "Highlight color when custom colors are on",
            "value": "#ffb88c",
        },
        "offsetX": {"type": "slider", "text": "Eye position X (%)", "help": "Move the eye left or right, for example away from desktop icons", "value": 0, "min": -40, "max": 40, "step": 1},
        "offsetY": {"type": "slider", "text": "Eye position Y (%)", "help": "Move the eye up or down, for example away from the taskbar", "value": 0, "min": -40, "max": 40, "step": 1},
        "eyeScale": {"type": "slider", "text": "Eye size (%)", "help": "Size of the eye (100 = default)", "value": 100, "min": 50, "max": 150, "step": 5},
        "behavior": {
            "type": "dropdown",
            "text": "Eye personality",
            "help": "How the eye looks around, holds its eyelids and blinks",
            "value": 0,
            "items": labels_for(data["lively_behaviors"], BEHAVIOR_LABELS, "BEHAVIOR_LABELS"),
        },
        "atmosphere": {
            "type": "dropdown",
            "text": "Background atmosphere",
            "help": "Background behind the eye",
            "value": 0,
            "items": labels_for(data["lively_atmos"], ATMOSPHERE_LABELS, "ATMOSPHERE_LABELS"),
        },
        "dualEye": {
            "type": "checkbox",
            "text": "Dual-eye mode (Heterochromia)",
            "help": "Show a left and a right eye side by side, or one above the other on a portrait screen (off by default)",
            "value": False,
        },
        "dualPreset": {
            "type": "dropdown",
            "text": "Dual-eye combo preset",
            "help": "Left and right eye shown while dual-eye mode is on. Custom = use 'Right eye' below",
            "value": 0,
            "items": dual_preset_items,
        },
        "secondEye": {
            "type": "dropdown",
            "text": "Right eye (Dual-eye mode)",
            "help": "A mirror of the left eye, or a second eye (used when the combo preset is Custom)",
            "value": 0,
            "items": second_eye_items,
        },
        "eyeGap": {"type": "slider", "text": "Dual-eye spacing (%)", "help": "Distance between the two eyes (larger for ultrawide or dual monitors). Eyes that would not fit get smaller", "value": 48, "min": 25, "max": 75, "step": 1},
        "dualClickSplit": {
            "type": "checkbox",
            "text": "Dual-eye independent click",
            "help": "Click the left half to change the left eye and the right half to change the right eye; on a portrait screen the upper and the lower half (off by default)",
            "value": False,
        },
        "dualClickPairs": {
            "type": "checkbox",
            "text": "Dual-eye combo click",
            "help": "A click changes both eyes to the next combo; add your own combos in the Studio. Not used while independent click is on (off by default)",
            "value": False,
        },
        "charset": {
            "type": "dropdown",
            "text": "Character set",
            "help": "Characters used to draw the eye (ASCII is the default)",
            "value": 0,
            "items": labels_for(data["lively_charsets"], CHARSET_LABELS, "CHARSET_LABELS"),
        },
        "ownChars": {"type": "textbox", "text": "Own characters", "help": "For the character set Own text: the picture is written with this text, for example your name (empty = Japanese name of each eye)", "value": ""},
        "jutsuOn": {
            "type": "checkbox",
            "text": "Jutsu",
            "help": "Turns jutsu on or off. When off, no jutsu is cast: not by long press, right-click, J or the Cast Jutsu button.",
            "value": True,
        },
        "jutsuHold": {
            "type": "checkbox",
            "text": "Jutsu on long press",
            "help": f"Holding the left mouse button (or a finger) for half a second casts the current eye's jutsu; a short click still switches the eye (on by default). J and the Studio's Cast Jutsu button always cast. Each eye casts its own techniques in turn ({N_JUTSU} in total, for example Amaterasu, Tsukuyomi, Susanoo, Shinra Tensei and Unlimited Void).",
            "value": True,
        },
        "jutsuOverride": {
            "type": "dropdown",
            "text": "Signature Jutsu type",
            "help": "Auto uses each eye's own jutsu; or choose one jutsu for all eyes",
            "value": 0,
            "items": labels_for(data["lively_jutsu_overrides"], JUTSU_LABELS, "JUTSU_LABELS"),
        },
        "jutsuAuto": {
            "type": "dropdown",
            "text": "Automatic jutsu",
            "help": "The eye casts its jutsu by itself, without a click (off by default)",
            "value": 0,
            "items": labels_for(data["lively_jutsu_auto"], JUTSU_AUTO_LABELS, "JUTSU_AUTO_LABELS"),
        },
        "mangaFilter": {
            "type": "checkbox",
            "text": "Manga high-contrast filter",
            "help": "Only black, white and one accent color (off by default)",
            "value": False,
        },
        "glitchOn": {
            "type": "checkbox",
            "text": "Glitch effect",
            "help": "A short disturbance of the picture every few seconds, when the eye changes and after four quick clicks",
            "value": True,
        },
        "showClock": {
            "type": "checkbox",
            "text": "Show ASCII clock",
            "help": "Time and date near the bottom of the screen (off by default)",
            "value": False,
        },
        "clock12h": {
            "type": "checkbox",
            "text": "12-hour clock (AM/PM)",
            "help": "Show the clock as 9:41:05 PM instead of 21:41:05 (also used for the Day / Night hours in the Studio)",
            "value": False,
        },
        "clockSeconds": {"type": "checkbox", "text": "Clock: seconds", "help": "Show the seconds", "value": True},
        "clockDate": {"type": "checkbox", "text": "Clock: date", "help": "Show the day and the date under the time", "value": True},
        "clockSize": {"type": "slider", "text": "Clock size (%)", "help": "Size of the clock and the date", "value": 100, "min": 50, "max": 400, "step": 10},
        "clockPos": {
            "type": "dropdown",
            "text": "Clock position",
            "help": "Where the clock and the playing track are shown. The bottom row stays above the taskbar.",
            "value": 3,
            "items": [POSITION_LABELS[p] + (" (Default)" if p == "bottom-center" else "") for p in data["lively_positions"]],
        },
        "showMedia": {
            "type": "checkbox",
            "text": "Now Playing track (Spotify / YouTube)",
            "help": "Show the song that is playing, as reported by Lively (off by default)",
            "value": False,
        },
        "mediaTheme": {
            "type": "checkbox",
            "text": "Album art color sync",
            "help": "Tint the eye with the colors of the album cover (off by default)",
            "value": False,
        },
        "dayNightMode": {
            "type": "checkbox",
            "text": "Day / Night auto eye",
            "help": "Show the Day eye and the Night eye at the hours below (off by default)",
            "value": False,
        },
        "dayStartHour": {"type": "slider", "text": "Day start hour (0-23)", "help": "Hour when the Day eye starts", "value": 7, "min": 0, "max": 23, "step": 1},
        "nightStartHour": {"type": "slider", "text": "Night start hour (0-23)", "help": "Hour when the Night eye starts", "value": 20, "min": 0, "max": 23, "step": 1},
        "oledCare": {
            "type": "checkbox",
            "text": "OLED care (pixel shift, dimmer text)",
            "help": "Moves the picture a few pixels over time and dims the title and clock, against burn-in on OLED screens. A black background (Background atmosphere: None) helps too. Off by default.",
            "value": False,
        },
        "sleepMode": {
            "type": "checkbox",
            "text": "Smart sleep / power saver",
            "help": "Close the eye and drop to 12 FPS while the mouse is idle; it opens again when the mouse moves (off by default)",
            "value": False,
        },
        "sleepSeconds": {"type": "slider", "text": "Sleep idle delay (sec)", "help": "Seconds without mouse movement before the eye closes", "value": 45, "min": 15, "max": 300, "step": 5},
        "audioReactive": {
            "type": "checkbox",
            "text": "Audio reactive mode",
            "help": "The eyes follow the system audio at any volume: bass drives spin, glow and shock waves, voices and melody the flames (off by default)",
            "value": False,
        },
        "audioSens": {"type": "slider", "text": "Audio sensitivity (%)", "help": "How strongly the eyes follow the sound and how easily a beat counts. The volume does not matter", "value": 100, "min": 25, "max": 200, "step": 5},
        "systemStress": {
            "type": "checkbox",
            "text": "System CPU/GPU stress reactive",
            "help": "More veins, flames and spin when the PC is busier than usual (Lively, off by default)",
            "value": False,
        },
        "soundFx": {
            "type": "checkbox",
            "text": "Synthesized chakra sound FX",
            "help": "Short synthesized sounds for clicks and jutsu (off by default)",
            "value": False,
        },
        "rgbSync": {
            "type": "checkbox",
            "text": "RGB keyboard / LED sync (Local Bridge)",
            "help": "Send the eye colors to OpenRGB, Razer Chroma, SteelSeries GG or WLED through the local rgb-bridge (off by default)",
            "value": False,
        },
        "rgbBrightness": {"type": "slider", "text": "RGB brightness (%)", "help": "Brightness of the keyboard, mouse and LED colors", "value": 100, "min": 10, "max": 100, "step": 5},
        "density": {"type": "slider", "text": "Character size", "help": "Smaller means more characters and finer detail", "value": 12, "min": 8, "max": 20, "step": 1},
        "perfProfile": {
            "type": "dropdown",
            "text": "Performance profile",
            "help": "A profile sets the four settings below. Own settings uses their values.",
            "value": 0,
            "items": [PERF_LABELS[p] for p in data["lively_perf_profiles"]],
        },
        "fps": {"type": "slider", "text": "FPS limit", "help": "30 or lower saves power; more than 60 needs a monitor with a higher refresh rate", "value": 60, "min": 15, "max": 144, "step": 1},
        "renderScale": {"type": "slider", "text": "Resolution (%)", "help": "Lower values need much less graphics power and make the characters softer", "value": 100, "min": 50, "max": 100, "step": 5},
        "autoScale": {"type": "checkbox", "text": "Automatic resolution", "help": "Lowers the resolution only while the graphics card cannot keep up, for example during a heavy jutsu (off by default)", "value": False},
        "calmFps": {"type": "slider", "text": "Calm FPS (0 = off)", "help": "Fewer frames while the mouse has not moved for 2 seconds and no jutsu runs", "value": 0, "min": 0, "max": 30, "step": 5},
        "batterySaver": {"type": "checkbox", "text": "Power saver on battery", "help": "Uses the profile Power saver while the PC runs on battery (off by default)", "value": False},
        "glow": {"type": "slider", "text": "Glow", "help": "Soft glow behind the characters", "value": 65, "min": 0, "max": 100, "step": 1},
        "spinSpeed": {"type": "slider", "text": "Spin speed %", "help": "Rotation speed of the pattern (0 = still)", "value": 100, "min": 0, "max": 200, "step": 5},
        "autoEvolve": {"type": "checkbox", "text": "Auto-evolve when idle", "help": "Move to the next eye on its own while the mouse is idle", "value": False},
        "showHud": {"type": "checkbox", "text": "Show title", "help": "Name of the current eye at the top", "value": True},
        "hudPos": {
            "type": "dropdown",
            "text": "Title position",
            "help": "Where the name of the eye is shown",
            "value": 0,
            "items": [POSITION_LABELS[p] + (" (Default)" if p == "top-center" else "") for p in data["lively_positions"]],
        },
        "titleName": {"type": "checkbox", "text": "Title: name", "help": "The large line of the title, for example RINNEGAN", "value": True},
        "titleSub": {"type": "checkbox", "text": "Title: second line", "help": "The small line under it, for example SAMSARA · SIX PATHS", "value": True},
        "titleCount": {"type": "checkbox", "text": "Title: counter", "help": "The place of the eye in the playlist", "value": True},
        "ownTitle": {"type": "textbox", "text": "Own title", "help": "Your own text instead of the name (empty = name of the eye)", "value": ""},
        "ownSub": {"type": "textbox", "text": "Own second line", "help": "Your own text instead of the second line (empty = text of the eye)", "value": ""},
        "titleSize": {"type": "slider", "text": "Title size (%)", "help": "Size of the three lines of the title", "value": 100, "min": 50, "max": 180, "step": 5},
        "titleKanji": {
            "type": "dropdown",
            "text": "Japanese name",
            "help": "The name of the eye in Japanese, above the title or upright at an edge of the screen (off by default)",
            "value": 0,
            "items": labels_for(data["lively_kanji"], KANJI_LABELS, "KANJI_LABELS"),
        },
        "ownKanji": {"type": "textbox", "text": "Own text instead of the Japanese name", "help": "Up to 16 characters in the place of the Japanese name (empty = Japanese name)", "value": ""},
        "kanjiSize": {"type": "slider", "text": "Japanese name size (%)", "help": "Size of the Japanese name", "value": 100, "min": 50, "max": 180, "step": 5},
        "cfgOpacity": {"type": "slider", "text": "CONFIG button opacity", "help": "How visible the CONFIG button in the top-right corner is while the mouse is over the wallpaper (0 = only when the mouse is on the button)", "value": 38, "min": 0, "max": 100, "step": 1},
        "background": {"type": "checkbox", "text": "Background rain & dust", "help": "Faint falling characters behind the eye", "value": True},
        "resetDefaults": {"type": "button", "text": "Reset Studio settings", "value": "Reset Studio", "help": "Clears changes made in the CONFIG panel, the playlist, favorites and scenes. Use Lively's own 'Restore default' to reset the values on this page."},
    }


def build_we_project(data: dict, lively_props: dict) -> dict:
    # Wallpaper Engine's own scheme color (used when Windows' accent color follows the wallpaper): Sharingan red
    we_props: dict[str, dict] = {"schemecolor": {
        "order": 0, "text": "ui_browse_properties_scheme_color", "type": "color",
        "value": "0.7843137254901961 0.06274509803921569 0.1803921568627451",
    }}
    order = 100
    for key, spec in lively_props.items():
        if key in LIVELY_ONLY_PROPS:
            continue
        t = spec["type"]
        if t == "dropdown":
            we_props[key] = {
                "order": order,
                "text": spec["text"],
                "type": "combo",
                "value": spec["value"],
                "options": [{"label": lbl, "value": i} for i, lbl in enumerate(spec["items"])],
            }
        elif t == "checkbox":
            we_props[key] = {
                "order": order,
                "text": spec["text"],
                "type": "bool",
                "value": spec["value"],
            }
        elif t == "slider":
            we_props[key] = {
                "order": order,
                "text": spec["text"],
                "type": "slider",
                "value": spec["value"],
                "min": spec["min"],
                "max": spec["max"],
                "step": spec["step"],
                "fraction": False,
                "editable": True,
            }
        elif t == "textbox":
            we_props[key] = {
                "order": order,
                "text": spec["text"],
                "type": "textinput",
                "value": spec["value"],
            }
        elif t == "color":
            we_props[key] = {
                "order": order,
                "text": spec["text"],
                "type": "color",
                "value": hex_to_we_color(spec["value"]),
            }
        else:
            continue
        if key in WE_TEXT:
            we_props[key]["text"] = WE_TEXT[key]
        if key in WE_CONDITIONS:
            we_props[key]["condition"] = WE_CONDITIONS[key]
        order += 1
    for key, cond in WE_CONDITIONS.items():
        master = cond.split(".", 1)[0]
        check(key in we_props and master in we_props, f"WE condition references unknown property: {key} / {master}")

    return {
        "contentrating": "Everyone",
        "ratingsex": "none",
        "ratingviolence": "none",
        "description": store_description("we"),
        "file": "index.html",
        "general": {
            "properties": we_props,
            "supportsaudioprocessing": True,
        },
        "preview": WE_PREVIEW_NAME,
        "tags": ["Anime"],   # the Workshop keeps one genre
        "title": "Dojutsu ASCII Wallpaper Studio: Sharingan, Rinnegan, Byakugan",   # eye names help Workshop search
        "type": "web",
        "version": VERSION,
        **({"workshopid": WE_WORKSHOP_ID} if WE_WORKSHOP_ID else {}),
    }


# Names of the eye groups in the text of the gallery, where the category's own name says too little
GALLERY_GROUPS = {"Bonus Anime": "Other anime"}


def sync_gallery_html(data: dict) -> None:
    if not GALLERY_HTML.exists():
        return
    html = GALLERY_HTML.read_text(encoding="utf-8")
    # Build JS array lines from canonical EYES
    lines = ["const EYES = ["]
    for i, e in enumerate(data["eyes"]):
        comma = "," if i < len(data["eyes"]) - 1 else ""
        # Use json.dumps for safe JS string escaping
        row = f"  [{json.dumps(e['id'])}, {json.dumps(e['name'])}, {json.dumps(e['cat'])}, {json.dumps(e['sub'])}, {json.dumps(e['theme'])}]{comma}"
        lines.append(row)
    lines.append("];")
    block = "/* EYES_DATA_START */\n" + "\n".join(lines) + "\n/* EYES_DATA_END */"

    new_html, count = re.subn(
        r"/\*\s*EYES_DATA_START\s*\*/.*?/\*\s*EYES_DATA_END\s*\*/",
        lambda _: block,
        html,
        flags=re.S,
    )
    check(count == 1, f"Expected 1 EYES_DATA marker pair in {GALLERY_HTML}, found {count}")
    # The same eyes as text, for search engines and for readers without JavaScript
    groups: dict[str, list[str]] = {}
    for e in data["eyes"]:
        groups.setdefault(GALLERY_GROUPS.get(e["cat"], e["cat"]), []).append(e["name"])
    items = "\n".join(f"      <li><b>{html_lib.escape(cat)}:</b> {html_lib.escape(', '.join(names))}</li>" for cat, names in groups.items())
    new_html, count = re.subn(
        r"<!-- EYES_LIST_START -->.*?<!-- EYES_LIST_END -->",
        lambda _: f"<!-- EYES_LIST_START -->\n    <ul>\n{items}\n    </ul>\n    <!-- EYES_LIST_END -->",
        new_html,
        flags=re.S,
    )
    check(count == 1, f"Expected 1 EYES_LIST marker pair in {GALLERY_HTML}, found {count}")
    GALLERY_HTML.write_text(new_html, encoding="utf-8", newline="\n")


def check_we_preview(path: Path) -> tuple[int, int, int]:
    """Validate the Workshop preview (square GIF, <= 256 px, <= 1 MB) without third-party dependencies."""
    check(path.exists(), f"Missing {path} - run: python scripts/render_previews.py")
    raw = path.read_bytes()
    check(raw[:6] in (b"GIF87a", b"GIF89a"), f"{path} is not a GIF")
    w, h = int.from_bytes(raw[6:8], "little"), int.from_bytes(raw[8:10], "little")
    check(w == h and w <= 256, f"{path} must be square and <= 256x256 (got {w}x{h})")
    check(len(raw) <= WE_PREVIEW_MAX_BYTES, f"{path} is {len(raw):,} bytes (Workshop limit is 1 MB)")
    return w, h, len(raw)


def write_json(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def json_bytes(obj: dict) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def build_zip(zip_path: Path, files: list[tuple[Path | bytes, str]]) -> None:
    """Reproducible ZIP (fixed timestamps, order and "created on" field) so identical sources give byte-identical
    packages on any OS. A source is a file path or the bytes of a generated file."""
    tmp = zip_path.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, arcname in files:
            if isinstance(src, Path):
                check(src.exists(), f"Missing ZIP source file: {src}")
                payload = src.read_bytes()
            else:
                payload = src
            info = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0   # zipfile picks 0 on Windows and 3 elsewhere; fixed so the bytes don't depend on the OS
            info.external_attr = 0o644 << 16
            zf.writestr(info, payload, compresslevel=9)
    tmp.replace(zip_path)


def build_windows_zip() -> Path:
    scr = ROOT / "windows-standalone" / "DojutsuStudio.scr"
    check(scr.exists(), "windows-standalone/DojutsuStudio.scr is missing: run windows-standalone\\build-scr.bat first")
    zip_path = ROOT / WINDOWS_ZIP
    build_zip(zip_path, [(ROOT / src, arc) for src, arc in WINDOWS_ZIP_FILES])
    return zip_path


def build_rename_fix_zip() -> Path:
    exe = ROOT / "lively-rename-fix" / "LivelyRenameFix.exe"
    check(exe.exists(), "lively-rename-fix/LivelyRenameFix.exe is missing: run lively-rename-fix\\build.bat first")
    zip_path = ROOT / RENAME_FIX_ZIP
    build_zip(zip_path, [(ROOT / src, arc) for src, arc in RENAME_FIX_ZIP_FILES])
    return zip_path


def python_embed_files(payload: bytes) -> list[tuple[bytes, str]]:
    """The files of the embeddable Python, after a check that it is the expected download."""
    digest = hashlib.sha256(payload).hexdigest()
    check(digest == PYTHON_EMBED_SHA256, f"{PYTHON_EMBED_URL}: SHA-256 is {digest}, expected {PYTHON_EMBED_SHA256}")
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        return [(zf.read(name), f"python/{name}") for name in zf.namelist()]


def build_rgb_zip() -> Path:
    cached = ROOT / ".build-cache" / PYTHON_EMBED_URL.rsplit("/", 1)[1]
    if cached.exists():
        python_files = python_embed_files(cached.read_bytes())
    else:
        with urllib.request.urlopen(PYTHON_EMBED_URL, timeout=60) as res:
            payload = res.read()
        python_files = python_embed_files(payload)
        cached.parent.mkdir(exist_ok=True)
        cached.write_bytes(payload)
    zip_path = ROOT / RGB_ZIP
    build_zip(zip_path, [(ROOT / src, arc) for src, arc in RGB_ZIP_FILES] + python_files)
    return zip_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--windows-zip", action="store_true",
                    help=f"also package {WINDOWS_ZIP} (needs windows-standalone/DojutsuStudio.scr)")
    ap.add_argument("--rgb-zip", action="store_true",
                    help=f"also package {RGB_ZIP} (downloads the embeddable Python from python.org once)")
    ap.add_argument("--rename-fix-zip", action="store_true",
                    help=f"also package {RENAME_FIX_ZIP} (needs lively-rename-fix/LivelyRenameFix.exe)")
    args = ap.parse_args()

    data = parse_index_html()

    # 1. Regenerate studio manifests
    cfg = build_config_json(data)
    info = build_lively_info(data)
    reactive_info = build_lively_info(data, reactive=True)
    full_props = build_lively_properties(data)
    check_property_defaults(data, full_props)
    lively_props = standard_lively_properties(full_props)

    write_json(STUDIO_DIR / "config.json", cfg)
    # The studio folder itself is the standard Lively edition (it can be added to Lively as a folder as well)
    write_json(STUDIO_DIR / "LivelyInfo.json", info)
    write_json(STUDIO_DIR / "LivelyProperties.json", lively_props)

    # 2. Regenerate & sync Wallpaper Engine package (WE always has audio: it keeps the audio-reactive control)
    WE_DIR.mkdir(parents=True, exist_ok=True)
    we_proj = build_we_project(data, full_props)
    write_json(WE_DIR / "project.json", we_proj)
    shutil.copy2(STUDIO_DIR / "index.html", WE_DIR / "index.html")
    shutil.copy2(STUDIO_DIR / "config.json", WE_DIR / "config.json")
    shutil.copy2(ROOT / "LICENSE", WE_DIR / "LICENSE")
    shutil.copy2(ROOT / "NOTICE.md", WE_DIR / "NOTICE.md")
    check_we_preview(WE_DIR / WE_PREVIEW_NAME)
    stale = WE_DIR / "preview.jpg"  # pre-v11 16:9 still preview (Workshop previews must be square)
    if stale.exists():
        stale.unlink()

    # 3. Sync gallery.html eye catalog
    sync_gallery_html(data)

    # 4. Repackage the flat-root ZIPs (two Lively editions + Wallpaper Engine)
    shared_lively_files = [
        (STUDIO_DIR / "index.html", "index.html"),
        (STUDIO_DIR / "config.json", "config.json"),
        (STUDIO_DIR / "thumbnail.jpg", "thumbnail.jpg"),
        (STUDIO_DIR / "preview.gif", "preview.gif"),
        (ROOT / "LICENSE", "LICENSE"),
        (ROOT / "NOTICE.md", "NOTICE.md"),
    ]
    lively_zip = ROOT / LIVELY_ZIP
    build_zip(lively_zip, shared_lively_files[:2] + [
        (STUDIO_DIR / "LivelyInfo.json", "LivelyInfo.json"),
        (STUDIO_DIR / "LivelyProperties.json", "LivelyProperties.json"),
    ] + shared_lively_files[2:])
    lively_reactive_zip = ROOT / LIVELY_REACTIVE_ZIP
    build_zip(lively_reactive_zip, shared_lively_files[:2] + [
        (json_bytes(reactive_info), "LivelyInfo.json"),
        (json_bytes(full_props), "LivelyProperties.json"),
    ] + shared_lively_files[2:])

    we_zip = ROOT / WE_ZIP
    build_zip(we_zip, [
        (WE_DIR / "project.json", "project.json"),
        (WE_DIR / "index.html", "index.html"),
        (WE_DIR / "config.json", "config.json"),
        (WE_DIR / WE_PREVIEW_NAME, WE_PREVIEW_NAME),
        (WE_DIR / "LICENSE", "LICENSE"),
        (WE_DIR / "NOTICE.md", "NOTICE.md"),
    ])

    print(
        f"[BUILD OK] v{VERSION} | {len(data['eyes'])} eyes | {len(data['themes'])} themes | "
        f"{len(data['presets'])} presets (last={list(data['presets'])[-1]}) | "
        f"{len(lively_props)} Lively props ({len(full_props)} Reactive) | {len(we_proj['general']['properties'])} WE props"
    )
    print(f"  -> {lively_zip.name} ({lively_zip.stat().st_size:,} bytes)")
    print(f"  -> {lively_reactive_zip.name} ({lively_reactive_zip.stat().st_size:,} bytes)")
    print(f"  -> {we_zip.name} ({we_zip.stat().st_size:,} bytes)")
    if args.windows_zip:
        win_zip = build_windows_zip()
        print(f"  -> {win_zip.name} ({win_zip.stat().st_size:,} bytes)")
    if args.rgb_zip:
        rgb_zip = build_rgb_zip()
        print(f"  -> {rgb_zip.name} ({rgb_zip.stat().st_size:,} bytes)")
    if args.rename_fix_zip:
        fix_zip = build_rename_fix_zip()
        print(f"  -> {fix_zip.name} ({fix_zip.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
