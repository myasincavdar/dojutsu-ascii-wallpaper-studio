#!/usr/bin/env python3
"""Build the Android live wallpaper (android/) with the tools of the Android SDK alone: no Gradle, no libraries.

    python scripts/build_android.py --keystore KEY.jks --version 11.7

The password of the keystore is read from the environment variable DOJUTSU_KEYSTORE_PASSWORD. The page inside is
dojutsu-studio/index.html, unchanged. Needs a JDK (17 or newer) and build-tools and a platform of the Android SDK.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "android"
STUDIO = ROOT / "dojutsu-studio"
MIN_SDK, TARGET_SDK = 26, 36
# A phone draws the wallpaper on battery: 30 frames a second until the Studio says otherwise, and a lower resolution while
# its graphics chip cannot keep up with that
PHONE_CONFIG = {"fps": 30, "autoScale": True}
PASSWORD = "DOJUTSU_KEYSTORE_PASSWORD"


def newest(folder: Path) -> Path:
    named = [p for p in folder.glob("*") if p.is_dir() and re.fullmatch(r"(android-)?[\d.]+", p.name)]   # no previews
    found = sorted(named, key=lambda p: [int(n) for n in re.findall(r"\d+", p.name)])
    if not found:
        sys.exit(f"Nothing found in {folder}: install it with sdkmanager")
    return found[-1]


def sdk_root() -> Path:
    for place in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                  Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk", Path.home() / "Android" / "Sdk"):
        if place and (Path(place) / "build-tools").is_dir():
            return Path(place)
    sys.exit("Android SDK not found: set ANDROID_HOME")


def run(*command: object, **options) -> None:
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True, **options)
    if done.returncode:
        sys.exit(f"{Path(str(command[0])).name} failed:\n{done.stdout}{done.stderr}")


def version_code(version: str) -> int:
    """11.7 -> 110700, 11.7.2 -> 110702: goes up with every release by itself."""
    numbers = [int(n) for n in re.match(r"\d+(?:\.\d+){0,2}", version)[0].split(".")] + [0, 0]
    return numbers[0] * 10000 + numbers[1] * 100 + numbers[2]


def build(out: Path, keystore: Path, version: str, code: int) -> None:
    sdk = sdk_root()
    tools, jar = newest(sdk / "build-tools"), newest(sdk / "platforms") / "android.jar"
    windows = os.name == "nt"
    aapt2, zipalign = (tools / (n + (".exe" if windows else "")) for n in ("aapt2", "zipalign"))
    d8, apksigner = (tools / (n + (".bat" if windows else "")) for n in ("d8", "apksigner"))
    java_home = os.environ.get("JAVA_HOME")
    javac = shutil.which("javac", path=str(Path(java_home) / "bin") if java_home else None) or shutil.which("javac")
    if not javac:
        sys.exit("javac not found: install a JDK")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        assets, classes, gen = work / "assets", work / "classes", work / "gen"
        for path in (assets, classes, gen):
            path.mkdir()
        shutil.copyfile(STUDIO / "index.html", assets / "index.html")
        config = json.loads((STUDIO / "config.json").read_text(encoding="utf-8"))
        assert PHONE_CONFIG.keys() <= config.keys(), "config.json has no such setting"
        (assets / "config.json").write_text(json.dumps(config | PHONE_CONFIG, ensure_ascii=False), encoding="utf-8")
        for name in ("LICENSE", "NOTICE.md"):
            shutil.copyfile(ROOT / name, assets / name)
        run(aapt2, "compile", "--dir", APP / "res", "-o", work / "res.zip")
        run(aapt2, "link", "-o", work / "base.apk", "-I", jar, "--manifest", APP / "AndroidManifest.xml", "--java", gen,
            "-A", assets, "--min-sdk-version", MIN_SDK, "--target-sdk-version", TARGET_SDK,
            "--version-code", code, "--version-name", version, work / "res.zip")
        sources = [*APP.glob("src/**/*.java"), *gen.glob("**/*.java")]
        run(javac, "-nowarn", "-encoding", "utf-8", "-source", "8", "-target", "8", "-Xlint:-options", "-cp", jar, "-d", classes, *sources)
        run(d8, "--release", "--lib", jar, "--min-api", MIN_SDK, "--output", work, *classes.glob("**/*.class"))
        with zipfile.ZipFile(work / "base.apk", "a", zipfile.ZIP_DEFLATED) as apk:
            entry = zipfile.ZipInfo("classes.dex")   # with a fixed date, so the same source gives the same file
            entry.compress_type = zipfile.ZIP_DEFLATED
            apk.writestr(entry, (work / "classes.dex").read_bytes())
        run(zipalign, "-f", "-P", "16", "4", work / "base.apk", work / "aligned.apk")
        run(apksigner, "sign", "--v1-signing-enabled", "false", "--ks", keystore, "--ks-pass", f"env:{PASSWORD}", "--out", work / "signed.apk", work / "aligned.apk")
        run(apksigner, "verify", "--min-sdk-version", MIN_SDK, work / "signed.apk")
        shutil.copyfile(work / "signed.apk", out)
    print(f"  -> {out.name} ({out.stat().st_size:,} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keystore", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "DOJUTSU-STUDIO-Android.apk")
    parser.add_argument("--version", required=True, help="for example 11.7")
    a = parser.parse_args()
    if not re.match(r"\d", a.version):
        parser.error("--version starts with a number, for example 11.7")
    if not a.keystore.is_file():
        parser.error(f"no such keystore: {a.keystore}")
    if not os.environ.get(PASSWORD):
        parser.error(f"the environment variable {PASSWORD} is not set")
    build(a.out.resolve(), a.keystore.resolve(), a.version, version_code(a.version))


if __name__ == "__main__":
    main()
