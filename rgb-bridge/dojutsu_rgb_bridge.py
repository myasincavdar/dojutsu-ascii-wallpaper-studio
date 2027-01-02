#!/usr/bin/env python3
"""
Dojutsu ASCII Wallpaper Studio: RGB keyboard and LED bridge

Receives the eye colors from the wallpaper on 127.0.0.1:17420 and sends them to:
  - the OpenRGB SDK server (127.0.0.1:6742), which supports keyboards, mice, RAM, fans and LED strips of many brands
  - Razer Chroma's REST API (localhost:54235, Razer Synapse)
  - SteelSeries GameSense (SteelSeries GG; the address is read from its coreProps.json, loopback only)
  - OpenRazer on Linux (its daemon on the session bus, through its own Python library, if that is installed)
  - a WLED device on the local network (--wled http://<address>)
  - Hyperion or HyperHDR, the ambient light behind a screen (--hyperion http://<address>:8090)
  - lamps in Home Assistant (--home-assistant http://<address>:8123)
  - the console, as colored blocks (--backend preview)

The left eye goes to the left half of the keyboard and the right eye to the right half (using the key matrix when
OpenRGB reports one, and the 22 x 6 key grid of Razer Chroma and SteelSeries GG). Jutsu, click flashes, audio bass and
lightning briefly switch to the "hot" color, at most three times per second, and sleep mode dims the LEDs. When the
wallpaper pauses, closes or turns the sync off, the devices get their own lighting back. Only the Python standard
library is used, and the library of OpenRazer where it is installed.

Security:
  - Listens on 127.0.0.1 only and accepts requests only if they are addressed to a loopback host name (DNS
    rebinding) and come from the wallpaper itself (file://, Lively's *.localhost pages, loopback pages) through
    fetch(); form posts and page loads from other websites are refused. Web pages can't read anything from the
    bridge, only send colors. --allow-origin adds trusted pages; --strict-origin also refuses the "null" origin
    (which file:// hosts such as Wallpaper Engine need).
  - Talks to each device program on its own thread, limits the size and time of OpenRGB replies, uses no proxy and no redirects
    for HTTP devices, and prints only printable characters from requests.
  - Never searches the network: WLED, Hyperion and Home Assistant are only used with an address given on the command line.
    Their tokens are read from a file and are neither printed nor part of any answer.

Usage:
    python rgb-bridge/dojutsu_rgb_bridge.py
    python rgb-bridge/dojutsu_rgb_bridge.py --backend openrgb --openrgb-port 6742
    python rgb-bridge/dojutsu_rgb_bridge.py --backend razer
    python rgb-bridge/dojutsu_rgb_bridge.py --backend steelseries
    python rgb-bridge/dojutsu_rgb_bridge.py --backend openrazer
    python rgb-bridge/dojutsu_rgb_bridge.py --wled http://192.168.1.50
    python rgb-bridge/dojutsu_rgb_bridge.py --hyperion http://127.0.0.1:8090
    python rgb-bridge/dojutsu_rgb_bridge.py --home-assistant http://192.168.1.60:8123 --ha-token-file ha-token.txt --ha-lights light.desk,light.shelf
    python rgb-bridge/dojutsu_rgb_bridge.py --backend preview
    python rgb-bridge/dojutsu_rgb_bridge.py --autostart on      (start with Windows, without a window; "off" undoes it)
    python rgb-bridge/dojutsu_rgb_bridge.py --stop              (ends a bridge that runs without a window)
"""
from __future__ import annotations

import argparse
import base64
import errno
import http.server
import importlib.util
import json
import math
import os
import re
import select
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from typing import Any, Callable

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
LOOPBACK_HOST_HEADER = re.compile(r"(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?")


def printable(text: Any, limit: int = 48) -> str:
    """Printable characters only: text from a request can never carry terminal escape sequences to the console."""
    return "".join(ch for ch in text if ch.isprintable())[:limit] if isinstance(text, str) else ""


# Outbound HTTP (Razer Chroma, SteelSeries GameSense, WLED, Hyperion, Home Assistant): no proxy (not even the system
# proxy), no redirects and no file:/ftp:/data: URLs, so neither a device nor a local process posing as one can send the
# bridge anywhere else. A bare OpenerDirector (unlike urllib.request.urlopen / build_opener) has no ProxyHandler, so
# environment and Windows proxy settings are never used.
_HTTP = urllib.request.OpenerDirector()
for _handler in (urllib.request.UnknownHandler(), urllib.request.HTTPHandler(),
                 urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor()):
    _HTTP.add_handler(_handler)
if hasattr(urllib.request, "HTTPSHandler"):
    _HTTP.add_handler(urllib.request.HTTPSHandler())


def http_call(url: str, method: str, body: bytes | None = None, timeout: float = 0.35, limit: int = 65536,
              host: str | None = None, auth: str | None = None) -> bytes:
    """One small JSON request with a bounded reply. The timeout counts for every read, and the body has a deadline of its own."""
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if host:
        headers["Host"] = host
    if auth:
        headers["Authorization"] = auth
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    deadline = time.monotonic() + max(1.0, timeout * 3)
    with _HTTP.open(req, timeout=timeout) as res:
        read = getattr(res, "read1", None) or res.read
        out = bytearray()
        while len(out) < limit:
            if time.monotonic() > deadline:
                raise TimeoutError("reply too slow")
            chunk = read(min(16384, limit - len(out)))
            if not chunk:
                break
            out.extend(chunk)
        return bytes(out)


def slow_answer(exc: Exception) -> bool:
    """True if a device took the request but did not answer in time. A connection that timed out is a URLError instead."""
    return isinstance(exc, (TimeoutError, socket.timeout))


def hand_back_state(call: Callable[[], Any]) -> bool:
    """Runs the request that gives a device its own state back, once more after a short break if it failed at once."""
    for attempt in range(2):
        start = time.monotonic()
        try:
            call()
            return True
        except Exception as exc:
            if slow_answer(exc):
                return True
            if attempt or time.monotonic() - start > 1.0:
                return False
            time.sleep(0.5)
    return False


def via_ipv4_loopback(url: str) -> tuple[str, str | None]:
    """A localhost URL rewritten to 127.0.0.1, with the Host header to send. Windows tries ::1 first for "localhost",
    and a refused connection there costs up to 2 s per request when the server only listens on IPv4."""
    u = urllib.parse.urlsplit(url)
    if u.hostname != "localhost":
        return url, None
    netloc = "127.0.0.1" + (f":{u.port}" if u.port else "")
    return urllib.parse.urlunsplit((u.scheme, netloc, u.path, u.query, u.fragment)), u.netloc


def is_local_http_url(url: Any) -> bool:
    """http://localhost|127.0.0.1|[::1]:<port>/... only (the session URL Razer Synapse hands out)."""
    if not isinstance(url, str):
        return False
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError:
        return False
    return (u.scheme == "http" and (u.hostname or "") in ("localhost", "127.0.0.1", "::1") and port is not None
            and not u.username and not u.password)


def device_url(text: str) -> str | None:
    """The http(s) address the user typed for a device, without a trailing slash, or None if it is not one."""
    try:
        u = urllib.parse.urlsplit(text)
        u.port   # raises ValueError for a bad port
    except ValueError:
        return None
    if (u.scheme not in ("http", "https") or not u.hostname or u.username is not None or u.password is not None or u.query
            or u.fragment or any(ch.isspace() or not ch.isprintable() for ch in text)):
        return None
    return text.rstrip("/")


def read_token(path: str) -> str | None:
    """The token in a text file, or None. There is no option for the token itself, because every program of the user can
    see the options of a running program. A relative path may start at the folder of this script, too."""
    try:
        with open(token_path(path), "rb") as f:
            raw = f.read(16387)
        # Windows PowerShell 5.1 writes UTF-16 with >
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig").strip()
    except (OSError, ValueError):
        return None
    return text if re.fullmatch(r"[\x21-\x7e]{8,8192}", text) else None


def token_path(path: str) -> str:
    """The full path of a token file, looked for in the current folder and then in the folder of this script."""
    full = os.path.abspath(path)
    beside = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
    return beside if not os.path.isfile(full) and os.path.isfile(beside) else full


# ---------------- Colors and effects ----------------
def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = clamp(t, 0.0, 1.0)
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def scale_rgb(c: tuple[int, int, int], k: float) -> tuple[int, int, int]:
    k = clamp(k, 0.0, 1.0)
    return (int(round(c[0] * k)), int(round(c[1] * k)), int(round(c[2] * k)))


def parse_rgb(val: Any, default: tuple[int, int, int] = (255, 20, 28)) -> tuple[int, int, int]:
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        try:
            return (
                int(clamp(float(val[0]), 0, 255)),
                int(clamp(float(val[1]), 0, 255)),
                int(clamp(float(val[2]), 0, 255)),
            )
        except (TypeError, ValueError):
            pass
    return default


def number(val: Any, lo: float, hi: float, default: float = 0.0) -> float:
    """A number from a packet within lo..hi; anything else (text, NaN, true) gives the default."""
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
        return default
    return clamp(float(val), lo, hi)


class FlashLimiter:
    """Keeps the LEDs below four flashes per second (WCAG 2.3.1), however fast clicks, drums or lightning follow.

    limit() gets the share of the bright color (0..1). A rise after a fall starts a flash. While the last flash started
    less than MIN_GAP_S ago, the share may only rise by STEP, which is too little to count as a flash."""

    MIN_GAP_S = 0.36
    STEP = 0.05

    def __init__(self) -> None:
        self._low = 0.0        # lowest share since the last flash
        self._value = 0.0
        self._rising = False
        self._at = -math.inf   # start of the last flash

    def limit(self, share: float, now: float) -> float:
        if share < self._value:
            self._low = share if self._rising else min(self._low, share)
            self._rising = False
        elif share > self._low + self.STEP and not self._rising:
            if now - self._at >= self.MIN_GAP_S:
                self._at, self._rising = now, True
            else:
                share = self._low + self.STEP
        self._value = share
        return share


def compute_frame_colors(pkt: dict[str, Any], brightness: float = 1.0, limiter: FlashLimiter | None = None,
                         now: float = 0.0) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Compute final (left_rgb, right_rgb) from a Dojutsu Studio RGB packet."""
    dual = bool(pkt.get("dual"))
    main = parse_rgb(pkt.get("main"), (255, 20, 28))
    hot = parse_rgb(pkt.get("hot"), (255, 184, 140))
    deep = parse_rgb(pkt.get("deep"), (80, 0, 10))
    right = parse_rgb(pkt.get("rightMain"), main) if dual else main
    right_hot = parse_rgb(pkt.get("rightHot"), hot) if dual else hot
    right_deep = parse_rgb(pkt.get("rightDeep"), deep) if dual else deep
    brightness *= number(pkt.get("level"), 0.05, 1.0, 1.0)

    if pkt.get("asleep"):
        return scale_rgb(deep, 0.35 * brightness), scale_rgb(right_deep, 0.35 * brightness)

    flash = number(pkt.get("flash"), 0.0, 1.5)
    jutsu = number(pkt.get("jutsu"), 0.0, 1.0)
    bass = number(pkt.get("bass"), 0.0, 1.5)
    hot_mix = clamp(flash * 0.65 + jutsu * 0.45 + bass * 0.38, 0.0, 0.92)
    bolt_mix = number(pkt.get("lightning"), 0.0, 1.0) * 0.85
    share = 1.0 - (1.0 - hot_mix) * (1.0 - bolt_mix)
    if limiter is not None and share > 0.0:
        k = limiter.limit(share, now) / share
        hot_mix, bolt_mix = hot_mix * k, bolt_mix * k
    elif limiter is not None:
        limiter.limit(0.0, now)

    bolt = (210, 238, 255)
    left_c = lerp_rgb(lerp_rgb(main, hot, hot_mix), bolt, bolt_mix)
    right_c = lerp_rgb(lerp_rgb(right, right_hot, hot_mix), bolt, bolt_mix)
    return scale_rgb(left_c, brightness), scale_rgb(right_c, brightness)


def steady_colors(pkt: dict[str, Any], brightness: float) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """The colors without flashes, for lights that are slow or store every color they get."""
    return compute_frame_colors({**pkt, "flash": 0, "jutsu": 0, "bass": 0, "lightning": 0}, brightness)


RGB = "tuple[int, int, int]"


class Backend:
    """One device program. update() runs on the program's own thread with every new frame: it looks for the program (at
    most every RETRY_S) while it is not connected, then sends the frame. release() gives the devices their own lighting
    back until the next frame, close() does the same for good."""

    name = ""
    RETRY_S = 4.0
    KEEPALIVE_S = 5.0   # an unchanged frame is sent again after this long
    problem = ""        # why it does not work, for the console and local tools; fixed texts without data of the user
    _last_try = -math.inf

    @property
    def connected(self) -> bool:
        return False

    def connect(self) -> bool:
        return False

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        return False

    def update(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        if not self.connected:
            if time.monotonic() - self._last_try < self.RETRY_S:
                return False
            self._last_try = time.monotonic()
            if not self.connect():
                return False
        return self.send(left_rgb, right_rgb, pkt)

    def release(self) -> None:
        pass

    def hand_back(self) -> None:
        """release() for a wallpaper that stops: when it goes on, the program is looked for at once."""
        self.release()
        self._last_try = -math.inf

    def close(self) -> None:
        self.release()


def windows_service_stopped(name: str) -> bool:
    """True if Windows has this service and it is not running. Needs no administrator rights."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("advapi32")
        api.OpenSCManagerW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        api.OpenServiceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
        api.OpenSCManagerW.restype = api.OpenServiceW.restype = wintypes.HANDLE
        api.QueryServiceStatus.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        api.CloseServiceHandle.argtypes = [wintypes.HANDLE]
        manager = api.OpenSCManagerW(None, None, 0x0001)                      # SC_MANAGER_CONNECT
        service = api.OpenServiceW(manager, name, 0x0004) if manager else None   # SERVICE_QUERY_STATUS
        status = (wintypes.DWORD * 7)()                                       # SERVICE_STATUS: type, state, ...
        known = bool(service) and bool(api.QueryServiceStatus(service, status))
        for handle in (service, manager):
            if handle:
                api.CloseServiceHandle(handle)
        return known and status[1] == 1                                       # SERVICE_STOPPED
    except (OSError, AttributeError):
        return False


# ---------------- OpenRGB (binary TCP protocol) ----------------
class OpenRGBBackend(Backend):
    """OpenRGB SDK client (protocol v0..v3), standard library only. Before the first color it remembers the mode and the
    LED colors of every device; release() puts them back."""

    name = "openrgb"

    PKT_REQ_CONTROLLER_COUNT = 0
    PKT_REQ_CONTROLLER_DATA = 1
    PKT_REQ_PROTOCOL_VERSION = 40
    PKT_SET_CLIENT_NAME = 50
    PKT_UPDATE_LEDS = 1050
    PKT_SET_CUSTOM_MODE = 1100
    PKT_UPDATE_MODE = 1101
    MODE_COLORS_PER_LED = 1
    PKT_DEVICE_LIST_UPDATED = 100   # sent by the server after a hotplug, a rescan or a resume
    # A hostile or broken server on the SDK port must not exhaust memory or hang the bridge
    MAX_PKT_BYTES = 16 * 1024 * 1024    # real controller data is a few KB
    MAX_DEVICES = 1024
    CONNECT_DEADLINE_S = 15.0           # whole handshake, however slowly the server trickles its replies

    def __init__(self, host: str = "127.0.0.1", port: int = 6742, timeout: float = 1.5):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self.proto_ver = 0
        self.devices: list[dict[str, Any]] = []
        self._saved: dict[tuple, tuple[bytes, bytes | None]] = {}   # device -> its own mode and LED colors
        self._held = False             # the devices are in custom mode and show our colors
        self._last: tuple | None = None
        self._last_at = 0.0
        self._deadline: float | None = None
        self._lock = threading.RLock()

    @property
    def connected(self) -> bool:
        return self.sock is not None

    def _send_pkt(self, dev_idx: int, pkt_id: int, payload: bytes = b"") -> None:
        assert self.sock is not None
        hdr = struct.pack("<4sIII", b"ORGB", dev_idx, pkt_id, len(payload))
        self.sock.sendall(hdr + payload)

    def _recv_exact(self, n: int) -> bytes:
        assert self.sock is not None
        buf = bytearray()
        while len(buf) < n:
            if self._deadline is not None:
                left = self._deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError("OpenRGB handshake took too long")
                self.sock.settimeout(min(self.timeout, left))
            chunk = self.sock.recv(min(65536, n - len(buf)))   # the buffer grows only with data actually received
            if not chunk:
                raise ConnectionError("OpenRGB socket closed")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_pkt(self) -> tuple[int, int, bytes]:
        hdr = self._recv_exact(16)
        magic, dev_idx, pkt_id, length = struct.unpack("<4sIII", hdr)
        if magic != b"ORGB":
            raise ValueError(f"Invalid OpenRGB magic: {magic!r}")
        if length > self.MAX_PKT_BYTES:
            raise ValueError("OpenRGB packet too large")
        data = self._recv_exact(length) if length else b""
        return dev_idx, pkt_id, data

    @staticmethod
    def _read_str(buf: bytes, off: int) -> tuple[str, int]:
        (n,) = struct.unpack_from("<H", buf, off)
        off += 2
        raw = buf[off : off + n]
        return raw.rstrip(b"\x00").decode("utf-8", errors="replace"), off + n

    def _parse_controller(self, dev_idx: int, data: bytes) -> dict[str, Any]:
        """Parse OpenRGB RGBController data: name, LEDs, the side of each LED, and the device's own mode and colors."""
        off = 4  # total_size (uint32)
        if off + 4 > len(data):
            return {"index": dev_idx, "name": f"Device {dev_idx}", "leds": 1}
        (_dev_type,) = struct.unpack_from("<i", data, off)
        off += 4
        name, off = self._read_str(data, off)
        if self.proto_ver >= 1:
            _vendor, off = self._read_str(data, off)
        _desc, off = self._read_str(data, off)
        _ver, off = self._read_str(data, off)
        serial, off = self._read_str(data, off)
        loc, off = self._read_str(data, off)

        # Skip modes safely across protocol versions
        (num_modes,) = struct.unpack_from("<H", data, off)
        off += 2
        (active_mode,) = struct.unpack_from("<i", data, off)
        off += 4
        own_mode: bytes | None = None
        per_led = False
        for m in range(num_modes):
            m_start = off
            _mname, off = self._read_str(data, off)
            # value, flags, speed_min, speed_max, [brightness_min, brightness_max if v>=3],
            # colors_min, colors_max, speed, [brightness if v>=3], direction, color_mode
            if self.proto_ver >= 3:
                off += 12 * 4
            else:
                off += 9 * 4
            (color_mode,) = struct.unpack_from("<I", data, off - 4)
            (m_colors,) = struct.unpack_from("<H", data, off)
            off += 2 + m_colors * 4
            if m == active_mode and off <= len(data):
                # An UPDATEMODE packet is its own size, the index of the mode and this block unchanged
                own_mode = struct.pack("<Ii", 8 + off - m_start, m) + data[m_start:off]
                per_led = color_mode == self.MODE_COLORS_PER_LED

        # Zones: LED count + optional key matrix (height, width, zone-local LED index per cell, 0xFFFFFFFF = empty)
        (num_zones,) = struct.unpack_from("<H", data, off)
        off += 2
        zones: list[tuple[int, list[list[int]] | None]] = []
        for _ in range(num_zones):
            _zname, off = self._read_str(data, off)
            _ztype, _lmin, _lmax, lcount = struct.unpack_from("<iIII", data, off)
            off += 4 * 4
            (mat_len,) = struct.unpack_from("<H", data, off)
            off += 2
            matrix = None
            if mat_len >= 8:
                rows, cols = struct.unpack_from("<II", data, off)
                if rows and cols and 8 + rows * cols * 4 <= mat_len:
                    flat = struct.unpack_from(f"<{rows * cols}I", data, off + 8)
                    matrix = [list(flat[r * cols:(r + 1) * cols]) for r in range(rows)]
            off += mat_len
            zones.append((int(lcount), matrix))

        (num_leds,) = struct.unpack_from("<H", data, off)
        n = max(1, int(num_leds))
        own_leds = None
        if per_led:
            try:
                off += 2
                for _ in range(num_leds):
                    _lname, off = self._read_str(data, off)
                    off += 4
                (n_colors,) = struct.unpack_from("<H", data, off)
                colors = data[off + 2:off + 2 + n_colors * 4]
                if n_colors and len(colors) == n_colors * 4:
                    own_leds = struct.pack("<IH", 6 + len(colors), n_colors) + colors
            except struct.error:
                pass
        return {
            "index": dev_idx,
            "name": name or f"Device {dev_idx}",
            "leds": n,
            "sides": self._led_sides(n, zones),
            "key": (name, serial, loc),
            "own": (own_mode, own_leds) if own_mode else None,
        }

    @staticmethod
    def _led_sides(n: int, zones: list[tuple[int, list[list[int]] | None]]) -> bytes:
        """0 = left eye, 1 = right eye for every device LED.

        Zones with a key matrix are split by physical column (true left/right keyboard halves); zones without one
        (LED strips, fans, RAM) are split along their own LED order; LEDs outside any zone use the device order."""
        sides = bytearray(1 if i >= n // 2 else 0 for i in range(n))
        start = 0
        for lcount, matrix in zones:
            if lcount <= 0:
                continue
            covered = set()
            if matrix:
                cols = len(matrix[0])
                for row in matrix:
                    for c, idx in enumerate(row):
                        if idx != 0xFFFFFFFF and idx < lcount and start + idx < n:
                            sides[start + idx] = 0 if (c + 0.5) < cols / 2 else 1
                            covered.add(idx)
            for i in range(max(0, min(lcount, n - start))):   # only LEDs the device really has
                if i not in covered:
                    sides[start + i] = 0 if i < lcount / 2 else 1
            start += lcount
        return bytes(sides)

    def _answer(self, wanted: int) -> bytes | None:
        """The answer to a request, or None if the device list changed before it came: what was read so far is then wrong."""
        while True:
            _, pkt_id, data = self._recv_pkt()
            if pkt_id == self.PKT_DEVICE_LIST_UPDATED:
                return None
            if pkt_id == wanted:
                return data

    def _read_devices(self) -> list[dict[str, Any]] | None:
        self._send_pkt(0, self.PKT_REQ_CONTROLLER_COUNT)
        cdata = self._answer(self.PKT_REQ_CONTROLLER_COUNT)
        if cdata is None:
            return None
        (count,) = struct.unpack("<I", cdata[:4])
        devices: list[dict[str, Any]] = []
        for idx in range(min(count, self.MAX_DEVICES)):
            self._send_pkt(idx, self.PKT_REQ_CONTROLLER_DATA, struct.pack("<I", self.proto_ver) if self.proto_ver >= 1 else b"")
            ddata = self._answer(self.PKT_REQ_CONTROLLER_DATA)
            if ddata is None:
                return None
            try:
                info = self._parse_controller(idx, ddata)
            except Exception:
                info = {"index": idx, "name": f"OpenRGB Device {idx}", "leds": 1, "sides": b"\x00"}
            twins = sum(1 for d in devices if d.get("key", ())[:3] == info.get("key"))
            if info.get("key"):
                info["key"] = (*info["key"], twins)   # two equal devices without a serial number
            devices.append(info)
        return devices

    def connect(self, force: bool = False) -> bool:
        with self._lock:
            if self.sock and not force:
                return True
            self._drop()
            self._deadline = time.monotonic() + self.CONNECT_DEADLINE_S
            try:
                # A listening loopback port accepts at once; a closed one would make Windows retry for about 2 s
                loopback = self.host in ("127.0.0.1", "localhost", "::1")
                s = socket.create_connection((self.host, self.port), timeout=0.3 if loopback else self.timeout)
                s.settimeout(self.timeout)
                self.sock = s
                # Negotiate protocol version (try v3, fallback to v0 if older)
                try:
                    self._send_pkt(0, self.PKT_REQ_PROTOCOL_VERSION, struct.pack("<I", 3))
                    pid, pdata = -1, b""
                    while pid != self.PKT_REQ_PROTOCOL_VERSION:
                        _, pid, pdata = self._recv_pkt()
                    if len(pdata) >= 4:
                        self.proto_ver = min(3, struct.unpack("<I", pdata[:4])[0])
                except Exception:
                    self.proto_ver = 0

                self._send_pkt(0, self.PKT_SET_CLIENT_NAME, b"Dojutsu ASCII Wallpaper Studio\x00")
                devices = None
                while devices is None:   # until CONNECT_DEADLINE_S
                    devices = self._read_devices()
                self.devices = devices
                self._held, self._last = False, None
                return True
            except Exception:
                self._drop()
                return False
            finally:
                self._deadline = None
                if self.sock:
                    self.sock.settimeout(self.timeout)

    def _take(self) -> None:
        """Puts the devices in custom mode. What they showed before is remembered once: after a reconnect they may still
        show our colors."""
        for dev in self.devices:
            if dev.get("own") and dev["key"] not in self._saved:
                self._saved[dev["key"]] = dev["own"]
        for dev in self.devices:
            self._send_pkt(dev["index"], self.PKT_SET_CUSTOM_MODE)
        self._held = True

    def release(self) -> None:
        with self._lock:
            if self.sock and self._held:
                try:
                    for dev in self.devices:
                        mode, leds = self._saved.get(dev.get("key"), (None, None))
                        if mode:
                            self._send_pkt(dev["index"], self.PKT_UPDATE_MODE, mode)
                        if leds:
                            self._send_pkt(dev["index"], self.PKT_UPDATE_LEDS, leds)
                    self._finish()
                except Exception:
                    pass
            self._saved.clear()
            self._held, self._last = False, None
            self._drop()   # the next color connects again and reads what the devices show then

    def _finish(self) -> None:
        """Lets the server read everything before the connection ends. Closing it with an unread message from the server
        (a changed device list) would reset it, and the last packets could get lost."""
        assert self.sock is not None
        self.sock.shutdown(socket.SHUT_WR)
        self.sock.settimeout(0.3)
        end = time.monotonic() + 0.5
        while time.monotonic() < end and self.sock.recv(65536):
            pass

    def _drop(self) -> None:
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def close(self) -> None:
        self.release()

    def device_names(self) -> list[str]:
        return [d["name"] for d in self.devices] if self.sock else []   # without the lock: a handshake holds it for seconds

    def _device_list_changed(self) -> bool:
        """Reads packets the server sent on its own; True if the device list changed (LED counts or indexes moved)."""
        changed = False
        while self.sock is not None:
            readable, _, _ = select.select([self.sock], [], [], 0)
            if not readable:
                break
            _, pkt_id, _ = self._recv_pkt()
            changed = changed or pkt_id == self.PKT_DEVICE_LIST_UPDATED
        return changed

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        with self._lock:
            if not self.sock:
                return False
            try:
                if self._device_list_changed() and not self.connect(force=True):
                    return False
            except Exception:
                self._drop()
                return False
            now = time.monotonic()
            if (left_rgb, right_rgb) == self._last and now - self._last_at < self.KEEPALIVE_S:
                return True
            lr, lg, lb = left_rgb
            rr, rg, rb = right_rgb
            l_bytes = struct.pack("<BBBB", lr, lg, lb, 0)
            r_bytes = struct.pack("<BBBB", rr, rg, rb, 0)
            try:
                if not self._held:
                    self._take()
                for dev in self.devices:
                    n = dev["leds"]
                    if left_rgb == right_rgb or n < 2:
                        colors = l_bytes * n
                    else:
                        sides = dev.get("sides") or bytes(1 if i >= n // 2 else 0 for i in range(n))
                        colors = b"".join(r_bytes if side else l_bytes for side in sides[:n])
                    payload = struct.pack("<IH", 6 + n * 4, n) + colors
                    self._send_pkt(dev["index"], self.PKT_UPDATE_LEDS, payload)
                self._last, self._last_at = (left_rgb, right_rgb), now
                return True
            except Exception:
                self._drop()
                return False


# ---------------- Razer Chroma (REST) ----------------
class RazerChromaBackend(Backend):
    """Razer Chroma SDK REST client (Razer Synapse, localhost:54235).

    Keyboards and mice are split into a left and a right half; the other device types get the main color. A session keeps
    Synapse's own lighting off, so it is opened with the first color and deleted by release()."""

    name = "razer"
    ENDPOINT = "http://localhost:54235/razer/chromasdk"
    DEVICES = ("keyboard", "mouse", "mousepad", "headset", "keypad", "chromalink")
    MISSING_S = 10.0   # a device type that answered with an error is left out for this long
    SERVICE = "Razer Chroma SDK Service"   # chooses the program that may set the colors; Synapse 4 does not always start it
    SERVICE_CHECK_S = 10.0

    def __init__(self, endpoint: str | None = None):
        self.endpoint = endpoint or self.ENDPOINT
        self.uri: str | None = None
        self._ipv4 = False   # localhost answered on 127.0.0.1
        self._last_hb = 0.0
        self._fresh = False   # no request has gone through on this session yet
        self._shown: dict[str, tuple] = {}      # device type -> the colors it has and when they were sent
        self._missing: dict[str, float] = {}    # device type -> when it answered with an error
        self._service_at = -math.inf            # when the service was looked at
        self._lock = threading.RLock()

    @property
    def connected(self) -> bool:
        return self.uri is not None

    def connect(self) -> bool:
        with self._lock:
            if self.uri:
                return True
            self._shown.clear()
            self._missing.clear()
            body = json.dumps({
                "title": "Dojutsu ASCII Wallpaper Studio",
                "description": "Real-time Dojutsu ASCII wallpaper RGB sync",
                "author": {"name": "Dojutsu Studio", "contact": "localhost"},
                "device_supported": list(self.DEVICES),
                "category": "application",
            }).encode("utf-8")
            data = None
            for url, host in (via_ipv4_loopback(self.endpoint), (self.endpoint, None)):
                try:
                    data = json.loads(http_call(url, "POST", body, timeout=1.0, host=host).decode("utf-8"))
                    self._ipv4 = host is not None
                    break
                except Exception:
                    data = None
            try:
                uri = data.get("uri") if isinstance(data, dict) else None
                # Accept only a local http session URL: whoever answers on the SDK port can't send us elsewhere
                self.uri = uri.rstrip("/") if is_local_http_url(uri) else None
                self._last_hb = time.monotonic()
                self._fresh = True
                self._service_at = -math.inf
                if not self.uri:
                    self.problem = ""   # Synapse is closed: its service does not matter
                return bool(self.uri)
            except Exception:
                self.uri = None
                return False

    def _check_service(self, now: float) -> None:
        """Without its service Synapse answers every color with "result 0" and shows none of them."""
        if now - self._service_at >= self.SERVICE_CHECK_S:
            self._service_at = now
            self.problem = (f'Synapse takes the colors but does not show them: the Windows service "{self.SERVICE}" is not '
                            'running. Start it in the Windows program "Services".') if windows_service_stopped(self.SERVICE) else ""

    def _call(self, url: str, method: str, body: bytes | None, timeout: float = 0.35) -> bytes:
        target, host = via_ipv4_loopback(url) if self._ipv4 else (url, None)
        return http_call(target, method, body, timeout=timeout, host=host)

    @staticmethod
    def _effect(dev: str, left_rgb: RGB, right_rgb: RGB) -> dict[str, Any]:
        left, right = (c[0] | (c[1] << 8) | (c[2] << 16) for c in (left_rgb, right_rgb))   # BGR numbers
        if left != right and dev == "keyboard":   # 6 rows x 22 columns
            return {"effect": "CHROMA_CUSTOM", "param": [[left] * 11 + [right] * 11 for _ in range(6)]}
        if left != right and dev == "mouse":
            # 9 rows x 7 columns: the outer columns are the side strips; the wheel (row 2) and the logo (row 7) are in the
            # middle one, so on a mouse without strips the wheel shows the left eye and the logo the right one
            return {"effect": "CHROMA_CUSTOM2",
                    "param": [[left] * 3 + [left if row < 5 else right] + [right] * 3 for row in range(9)]}
        return {"effect": "CHROMA_STATIC", "param": {"color": left}}

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        with self._lock:
            if not self.uri:
                return False
            now = time.monotonic()
            self._check_service(now)
            try:
                frame = (left_rgb, right_rgb)
                for dev in self.DEVICES:
                    shown, sent_at = self._shown.get(dev, (None, 0.0))
                    if (now - self._missing.get(dev, -math.inf) < self.MISSING_S
                            or (shown == frame and now - sent_at < self.KEEPALIVE_S)):
                        continue
                    body = json.dumps(self._effect(dev, left_rgb, right_rgb)).encode("utf-8")
                    # Synapse 4 takes about 0.5 s to answer the first request of a new session; later ones take a few ms
                    reply = json.loads(self._call(f"{self.uri}/{dev}", "PUT", body, timeout=1.5 if self._fresh else 0.35) or b"{}")
                    self._fresh = False
                    # Errors come with HTTP status 200 and a Windows error code, for example 1168 (not found)
                    if isinstance(reply, dict) and reply.get("result", 0) != 0:
                        self._missing[dev] = now
                        self._shown.pop(dev, None)
                    else:
                        self._missing.pop(dev, None)
                        self._shown[dev] = (frame, now)
                if not self._shown:
                    self.release()   # no device type takes colors: the session is of no use, try a new one later
                    return False
                if now - self._last_hb > 5.0:
                    self._call(f"{self.uri}/heartbeat", "PUT", b"{}")
                    self._last_hb = now
                return True
            except Exception:
                self.uri = None
                return False

    def release(self) -> None:
        with self._lock:
            if self.uri:
                try:
                    self._call(self.uri, "DELETE", None, timeout=0.5)
                except Exception:
                    pass
                self.uri = None


# ---------------- SteelSeries GameSense (SteelSeries GG) ----------------
def gamesense_props_path() -> str | None:
    """Where SteelSeries GG (and the older SteelSeries Engine 3) writes the address of its GameSense server."""
    if os.name == "nt":
        return os.path.join(os.environ.get("PROGRAMDATA") or r"C:\ProgramData", "SteelSeries", "SteelSeries Engine 3",
                            "coreProps.json")
    if sys.platform == "darwin":
        return "/Library/Application Support/SteelSeries Engine 3/coreProps.json"
    return None


def gamesense_base_url(address: Any) -> str | None:
    """The plain-HTTP "address" from coreProps.json ("127.0.0.1:<port>") as a base URL, or None. Only a loopback host
    with an explicit port is accepted, so whoever can change that file can't send the bridge to another machine."""
    if not isinstance(address, str) or not 0 < len(address) <= 64 or not address.isascii() or not address.isprintable():
        return None
    try:
        u = urllib.parse.urlsplit("http://" + address.strip())
        port = u.port
    except ValueError:
        return None
    if u.username is not None or u.password is not None or u.path or u.query or u.fragment or not port:
        return None
    host = (u.hostname or "").lower()
    if host in ("127.0.0.1", "localhost"):
        return f"http://127.0.0.1:{port}"   # GG listens on IPv4; Windows would try ::1 first for "localhost"
    if host == "::1":
        return f"http://[::1]:{port}"
    return None


def gamesense_url(props_path: str | None = None) -> str | None:
    """GameSense base URL from coreProps.json (props_path, or GG's usual location), or None."""
    path = props_path or gamesense_props_path()
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            raw = f.read(65537)
        if len(raw) > 65536:
            return None
        data = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None
    return gamesense_base_url(data.get("address")) if isinstance(data, dict) else None


class SteelSeriesBackend(Backend):
    """SteelSeries GameSense client (SteelSeries GG), plain HTTP on the loopback address GG writes to coreProps.json.

    One event drives all devices: keyboards with per-key RGB get a 22 x 6 bitmap (left 11 columns = left eye, right
    11 columns = right eye); mice, headsets, mousepads and keyboards with a few lighting zones get the main color on
    each zone. release() stops the game, so GG shows its own lighting; close() also removes it from GG."""

    name = "steelseries"
    GAME = "DOJUTSU_STUDIO"   # GameSense names allow A-Z, 0-9, "-" and "_" only
    EVENT = "EYE_COLORS"
    COLS, ROWS = 22, 6        # GameSense maps this grid to the nearest keys; cells without a key are ignored
    ZONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
    DEINIT_MS = 15000         # GG takes the lighting back after this long without an event (wallpaper paused or closed)
    REPLY_LIMIT = 16384       # GG answers with a few bytes of JSON

    def __init__(self, props_path: str | None = None):
        self.props_path = props_path
        self.base: str | None = None        # set while registered and reachable
        self._registered = False            # the game exists in GG and is removed again by close()
        self._last_frame: tuple | None = None
        self._last_event = 0.0
        self._lock = threading.RLock()

    @property
    def connected(self) -> bool:
        return self.base is not None

    def _post(self, base: str, path: str, obj: dict[str, Any], timeout: float = 0.5) -> bytes:
        body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return http_call(base + path, "POST", body, timeout=timeout, limit=self.REPLY_LIMIT)

    @staticmethod
    def _port_open(base: str) -> bool:
        """Quick check that GG listens: a stale port in coreProps.json (GG closed) would otherwise cost about 2 s per
        attempt on Windows, which retries refused loopback connections."""
        u = urllib.parse.urlsplit(base)
        try:
            with socket.create_connection((u.hostname, u.port), timeout=0.3):
                return True
        except (OSError, ValueError):
            return False

    def _bind_body(self) -> dict[str, Any]:
        handlers: list[dict[str, Any]] = [{"device-type": "rgb-per-key-zones", "mode": "bitmap"}]
        handlers += [{"device-type": "rgb-zoned-device", "zone": z, "mode": "context-color",
                      "context-frame-key": "main-color"} for z in self.ZONES]
        # value_optional: GG runs the handlers for every event, not only when a numeric value changes
        return {"game": self.GAME, "event": self.EVENT, "min_value": 0, "max_value": 100, "icon_id": 0,
                "value_optional": True, "handlers": handlers}

    def connect(self) -> bool:
        with self._lock:
            if self.base:
                return True
            base = gamesense_url(self.props_path)
            if not base or not self._port_open(base):
                return False
            try:
                self._post(base, "/game_metadata", {
                    "game": self.GAME,
                    "game_display_name": "Dojutsu ASCII Wallpaper Studio",
                    "developer": "Dojutsu Studio",
                    "deinitialize_timer_length_ms": self.DEINIT_MS,
                }, timeout=1.0)
                self._registered = True
                self._post(base, "/bind_game_event", self._bind_body(), timeout=1.0)
            except Exception:
                return False
            self.base = base
            self._last_frame = None
            return True

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        with self._lock:
            if not self.base:
                return False
            now = time.monotonic()
            frame = (left_rgb, right_rgb)
            if frame == self._last_frame and now - self._last_event < self.KEEPALIVE_S:
                return True
            left, right = list(left_rgb), list(right_rgb)
            half = self.COLS // 2
            data = {"frame": {
                "bitmap": ([left] * half + [right] * (self.COLS - half)) * self.ROWS,
                "main-color": {"red": left[0], "green": left[1], "blue": left[2]},
            }}
            try:
                self._post(self.base, "/game_event", {"game": self.GAME, "event": self.EVENT, "data": data})
            except Exception:
                self.base = None   # GG closed or restarted (maybe on a new port): register again on the next attempt
                return False
            self._last_frame, self._last_event = frame, now
            return True

    def release(self) -> None:
        with self._lock:
            if self.base and self._last_frame is not None:
                try:
                    self._post(self.base, "/stop_game", {"game": self.GAME}, timeout=2.0)
                except Exception:
                    self.base = None
            self._last_frame = None

    def close(self) -> None:
        """Removes the game, so GG returns to its own lighting at once instead of after DEINIT_MS."""
        with self._lock:
            if not self._registered:
                return
            base = self.base or gamesense_url(self.props_path)
            self.base = None
            self._registered = False
            if not base:
                return
            # GG takes about 0.6 s to answer the first of these two calls, so they get a longer timeout
            for path in ("/stop_game", "/remove_game"):
                try:
                    self._post(base, path, {"game": self.GAME}, timeout=2.0)
                except Exception:
                    pass


# ---------------- OpenRazer (Linux) ----------------
class OpenRazerBackend(Backend):
    """Razer devices on Linux: OpenRazer's own Python library, which talks to the openrazer-daemon over the session bus.

    Devices with an LED matrix get whole frames, split like OpenRGB matrices. A frame does not change the effect that the
    daemon remembers for a device, so release() only asks for that effect again. The other devices only know effects, and
    the driver tells them to store each one. They get the steady color of the eye without flashes, once it has not changed
    for SETTLE_S, and release() sets the effect that was read before the first color."""

    name = "openrazer"
    MISSING_S = 10.0    # a device that failed, such as a wireless mouse that sleeps, is left out for this long
    RESCAN_S = 30.0     # the library lists the devices only once, so a new list is read for devices plugged in later
    SETTLE_S = 1.0
    MAX_DEVICES = 64
    MAX_LEDS = 4096
    # The LEDs a device without a matrix can have: capability, attribute of fx.misc, side (as on the mice of Razer Chroma)
    ZONES = (("scroll_static", "scroll_wheel", 0), ("logo_static", "logo", 1), ("left_static", "left", 0),
             ("right_static", "right", 1), ("backlight_static", "backlight", 0))
    # Name of an effect in the daemon -> method of the library, how many color values it takes, what follows them
    EFFECTS = {
        "none": ("none", 0, ""), "on": ("on", 0, ""), "spectrum": ("spectrum", 0, ""), "static": ("static", 3, ""),
        "blinking": ("blinking", 3, ""), "pulsate": ("pulsate", 3, ""), "reactive": ("reactive", 3, "speed"),
        "wave": ("wave", 0, "wave_dir"), "wheel": ("wheel", 0, "wave_dir"),
        "breathRandom": ("breath_random", 0, ""), "breathMono": ("breath_mono", 0, ""), "breathSingle": ("breath_single", 3, ""),
        "breathDual": ("breath_dual", 6, ""), "breathTriple": ("breath_triple", 9, ""),
        "starlightRandom": ("starlight_random", 0, "speed"), "starlightSingle": ("starlight_single", 3, "speed"),
        "starlightDual": ("starlight_dual", 6, "speed"),
        "ripple": ("ripple", 3, ""), "rippleRandomColour": ("ripple_random", 0, ""),
    }

    def __init__(self, brightness: float = 1.0):
        self._brightness = brightness
        self._manager: Any = None
        self._devices: list[dict[str, Any]] = []
        self._scanned = 0.0
        self._unusable = False          # the library is broken, so it is not loaded again
        self._own: dict[str, list] = {}         # serial number -> the effects it had before our first color
        self._sync = False              # effect sync was on before our first color
        self._sync_off = False          # ... and is off in this daemon now
        self._shown: dict[str, tuple] = {}      # serial number -> the colors it has and when they were sent
        self._missing: dict[str, float] = {}    # serial number -> when it failed
        self._steady: tuple | None = None
        self._steady_at = 0.0

    @staticmethod
    def installed() -> bool:
        """True on Linux with OpenRazer's Python library. Nothing is loaded or contacted."""
        if not sys.platform.startswith("linux"):
            return False
        try:
            return importlib.util.find_spec("openrazer") is not None
        except (ImportError, ValueError):
            return False

    @staticmethod
    def _open() -> Any:
        """A new connection to the daemon. The session bus starts the daemon if it is installed and not running."""
        from openrazer.client import DeviceManager

        return DeviceManager()

    @property
    def connected(self) -> bool:
        return self._manager is not None

    def device_names(self) -> list[str]:
        return [d["name"] for d in self._devices] if self._manager is not None else []

    def connect(self) -> bool:
        if self._unusable:
            return False
        try:
            self._missing.clear()
            self._shown.clear()
            if self._scan():
                self.problem = ""
                return True
            self.problem = "OpenRazer runs, but it has no device with lighting."
        except ImportError:
            self._unusable = True
            self.problem = "The Python library of OpenRazer cannot be loaded. Install the package python3-openrazer again."
        except Exception:
            self.problem = "OpenRazer does not answer. Is openrazer-daemon installed, and are you in the group plugdev?"
        self._drop()
        return False

    def _drop(self) -> None:
        self._manager, self._devices, self._sync_off = None, [], False

    def _scan(self) -> bool:
        """Reads the list of devices; False if there is none with lighting. Raises an error if the daemon is gone."""
        manager = self._open()
        devices = []
        for dev in list(manager.devices)[:self.MAX_DEVICES]:
            try:
                info = self._describe(dev)
            except Exception:
                continue
            if info:
                devices.append(info)
        self._manager, self._devices, self._scanned = manager, devices, time.monotonic()
        self._sync_off = False   # it may be another daemon
        return bool(devices)

    def _describe(self, dev: Any) -> dict[str, Any] | None:
        fx = dev.fx
        info = {"serial": str(dev.serial), "name": printable(str(dev.name)) or "Razer device", "fx": fx, "matrix": None}
        matrix = fx.advanced
        if matrix is not None:
            rows, cols = int(matrix.rows), int(matrix.cols)
            if rows < 1 or not 1 <= cols <= 256 or rows * cols > self.MAX_LEDS:
                return None
            info["matrix"] = matrix
            info["cells"] = [(r, c, 1 if cols > 1 and (c + 0.5) >= cols / 2 else 0) for r in range(rows) for c in range(cols)]
            return info
        zones = [(fx, 0)] if fx.has("static") else []
        for capability, attr, side in self.ZONES:
            # "backlight" is another name for the LEDs of fx itself
            if fx.has(capability) and not (attr == "backlight" and zones and zones[0][0] is fx):
                zones.append((getattr(fx.misc, attr), side))
        info["zones"] = zones
        return info if zones else None

    @staticmethod
    def _read_effect(fx: Any) -> tuple[str, list[int], int, int]:
        return str(fx.effect), [int(v) for v in fx.colors][:9], int(fx.speed), int(fx.wave_dir)

    @classmethod
    def _write_effect(cls, fx: Any, own: tuple[str, list[int], int, int]) -> None:
        effect, colors, speed, wave_dir = own
        method, values, more = cls.EFFECTS.get(effect, cls.EFFECTS["spectrum"])
        try:   # an effect that the device does not have: False up to version 3.11, an error since 3.12
            done = getattr(fx, method)(*colors[:values], *([speed] if more == "speed" else [wave_dir] if more else []))
        except Exception:
            done = False
        if done is False:
            fx.spectrum()   # the daemon does the same with an effect it cannot restore

    def _take(self, dev: dict[str, Any]) -> None:
        """Before the first color of a device: remembers its effects once. After a restart of the daemon it may already
        show our color, so what was read first stays."""
        if not self._sync_off:
            # With effect sync the daemon would repeat every change on all other devices
            if self._manager.sync_effects:
                self._sync = True
                self._manager.sync_effects = False
            self._sync_off = True
        if dev["serial"] in self._own:
            return
        if dev["matrix"] is None:
            self._own[dev["serial"]] = [self._read_effect(zone) for zone, _ in dev["zones"]]
            return
        own = []
        try:
            effect = self._read_effect(dev["fx"])
            if effect[0].startswith("ripple"):   # drawn by the daemon itself, which does not start it again on its own
                own.append(effect)
        except Exception:
            pass   # mice with a matrix have no effect for the device as a whole; the daemon knows those of their LEDs
        self._own[dev["serial"]] = own

    @staticmethod
    def _draw(dev: dict[str, Any], frame: tuple[RGB, RGB]) -> None:
        matrix = dev["matrix"]
        if matrix is None:
            for zone, side in dev["zones"]:
                zone.static(*frame[side])
            return
        for row, col, side in dev["cells"]:
            matrix.matrix[row, col] = frame[side]
        matrix.draw()

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        now = time.monotonic()
        try:
            if now - self._scanned > self.RESCAN_S and not self._scan():
                self._drop()
                return False
        except Exception:
            self._drop()
            return False
        steady = steady_colors(pkt, self._brightness)
        if steady != self._steady:
            self._steady, self._steady_at = steady, now
        settled = now - self._steady_at >= self.SETTLE_S
        for dev in self._devices:
            serial = dev["serial"]
            shown, sent_at = self._shown.get(serial, (None, 0.0))
            if dev["matrix"] is not None:
                frame = (left_rgb, right_rgb)
                due = frame != shown or now - sent_at >= self.KEEPALIVE_S
            else:
                frame = steady
                due = settled and frame != shown
            if not due or now - self._missing.get(serial, -math.inf) < self.MISSING_S:
                continue
            try:
                self._take(dev)
                self._draw(dev, frame)
                self._shown[serial] = (frame, now)
                self._missing.pop(serial, None)
            except Exception:
                self._missing[serial] = now
                self._shown.pop(serial, None)
        if all(d["serial"] in self._missing for d in self._devices):
            self._drop()   # the daemon ended or was restarted: connect again
            return False
        return True

    def release(self) -> None:
        if not self._own and not self._sync:
            self._drop()   # the next color reads the list of devices again
            return
        try:
            self._scan()   # after a restart of the daemon the old connection is dead, and the last color may be older than that
        except Exception:
            pass
        for dev in self._devices:
            own = self._own.get(dev["serial"])
            if own is None:
                continue
            try:
                if dev["matrix"] is not None:
                    dev["matrix"].restore()
                for zone, effect in zip([dev["fx"]] if dev["matrix"] is not None else [z for z, _ in dev["zones"]], own):
                    self._write_effect(zone, effect)
            except Exception:
                pass
        if self._sync and self._manager is not None:
            try:
                self._manager.sync_effects = True
            except Exception:
                pass
        self._own.clear()
        self._shown.clear()
        self._sync = False
        self._drop()


# ---------------- WLED (JSON API) ----------------
class WLEDBackend(Backend):
    """WLED JSON API client for a device on the local network (set with --wled). Its state is read before the first color
    and put back by release()."""

    name = "wled"

    def __init__(self, base_url: str):
        self.url = base_url.rstrip("/") + "/json/state"
        self._up = False
        self._saved: dict[str, Any] | None = None
        self._last: tuple | None = None
        self._last_at = 0.0

    @property
    def connected(self) -> bool:
        return self._up

    def connect(self) -> bool:
        try:
            state = json.loads(http_call(self.url, "GET", timeout=1.0))
        except Exception:
            return False
        if self._saved is None and isinstance(state, dict):
            self._saved = state
        self._up, self._last = True, None
        return True

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        now = time.monotonic()
        if (left_rgb, right_rgb) == self._last and now - self._last_at < self.KEEPALIVE_S:
            return True
        # tt: transition of this one call, in tenths of a second
        self._up = self._post({"on": True, "tt": 2, "seg": [{"col": [list(left_rgb), list(right_rgb)]}]})
        self._last, self._last_at = (left_rgb, right_rgb), now
        return self._up

    def _post(self, obj: dict[str, Any]) -> bool:
        try:
            http_call(self.url, "POST", json.dumps(obj).encode("utf-8"), timeout=1.0)
            return True
        except Exception:
            return False

    def release(self) -> None:
        old, self._last = self._saved, None
        if old is None:
            return
        self._up = False   # the state is read again before the next color
        body = json.dumps(self._own_state(old)).encode("utf-8")
        if hand_back_state(lambda: http_call(self.url, "POST", body, timeout=1.0)):
            self._saved = None   # otherwise it still shows our colors, and the next release() tries again

    @staticmethod
    def _own_state(old: dict[str, Any]) -> dict[str, Any]:
        preset, seg = old.get("ps"), old.get("seg")
        if old.get("on") and isinstance(preset, int) and preset > 0:
            return {"ps": preset}
        back: dict[str, Any] = {"on": bool(old.get("on")), "tt": 2}
        if isinstance(seg, list) and seg and isinstance(seg[0], dict) and "col" in seg[0]:
            back["seg"] = [{"id": seg[0].get("id", 0), "col": seg[0]["col"]}]
        return back


class JsonServiceBackend(Backend):
    """A program with a JSON interface at an address the user typed, and a token if it wants one."""

    title = ""
    TOKEN_KIND = "Bearer"

    def __init__(self, base_url: str, token: str = "", brightness: float = 1.0):
        # Only plain HTTP: a certificate is made out to the name
        self._base, self._host = via_ipv4_loopback(base_url) if base_url.startswith("http://") else (base_url, None)
        self._auth = f"{self.TOKEN_KIND} {token}" if token else None
        self._brightness = brightness
        self._up = False

    @property
    def connected(self) -> bool:
        return self._up

    def _call(self, path: str, obj: dict[str, Any] | None = None, timeout: float = 1.0) -> bytes:
        body = None if obj is None else json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return http_call(self._base + path, "GET" if obj is None else "POST", body, timeout=timeout, host=self._host, auth=self._auth)

    def _failed(self, exc: Exception) -> None:
        self._up = False
        code = exc.code if isinstance(exc, urllib.error.HTTPError) else 0
        self.problem = (f"{self.title} refuses the token." if code in (401, 403) else
                        f"{self.title} answers with HTTP status {code}." if code else
                        f"{self.title} does not answer as expected. Check the address.")


# ---------------- Hyperion and HyperHDR (JSON API) ----------------
def two_color_png(left_rgb: RGB, right_rgb: RGB, width: int = 32, height: int = 18) -> bytes:
    """A small PNG with the left color on its left half and the right color on its right half."""
    row = b"\0" + bytes(left_rgb) * (width // 2) + bytes(right_rgb) * (width - width // 2)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


class HyperionBackend(JsonServiceBackend):
    """JSON API client for Hyperion.ng and HyperHDR, the ambient light behind a screen (set with --hyperion).

    Both show the source with the lowest priority number. The colors are one more source: release() removes it and the
    source that was shown before comes back. If the bridge ends without release(), the source ends after DURATION_MS."""

    name = "hyperion"
    title = "Hyperion"
    TOKEN_KIND = "token"
    PRIORITY = 60        # 2..99 is meant for remote control; the apps use 50, so a color picked in one of them wins
    DURATION_MS = 15000

    def __init__(self, base_url: str, token: str = "", brightness: float = 1.0):
        super().__init__(base_url, token, brightness)
        self._held = False
        self._last: tuple | None = None
        self._last_at = 0.0

    def connect(self) -> bool:
        self._last = None
        return True   # the first color shows whether it answers

    def _command(self, obj: dict[str, Any], timeout: float = 1.0) -> None:
        reply = json.loads(self._call("/json-rpc", {**obj, "priority": self.PRIORITY}, timeout))
        if not isinstance(reply, dict) or reply.get("success") is not True:   # errors come with HTTP status 200
            refused = isinstance(reply, dict) and reply.get("error") == "No Authorization"
            raise PermissionError if refused else ValueError

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        now, frame = time.monotonic(), (left_rgb, right_rgb)
        if frame == self._last and now - self._last_at < self.KEEPALIVE_S:
            return True
        source: dict[str, Any] = {"command": "color", "color": list(left_rgb)}
        if left_rgb != right_rgb:   # Hyperion knows where each LED is, so an image splits them by their place
            source = {"command": "image", "format": "auto", "imagedata": base64.b64encode(two_color_png(*frame)).decode("ascii")}
        self._held = True   # even if the answer gets lost
        try:
            self._command({**source, "duration": self.DURATION_MS, "origin": "Dojutsu Studio"})
        except PermissionError:
            self._up = False
            self.problem = "Hyperion wants a token (--hyperion-token-file)." if self._auth is None else "Hyperion refuses the token."
            return False
        except Exception as exc:
            self._failed(exc)
            return False
        self._up, self.problem = True, ""
        self._last, self._last_at = frame, now
        return True

    def release(self) -> None:
        held, self._held, self._up = self._held, False, False
        if held:
            try:
                self._command({"command": "clear"})
            except Exception:
                pass


# ---------------- Home Assistant (REST API) ----------------
class HomeAssistantBackend(JsonServiceBackend):
    """REST API client for the lamps of a Home Assistant (set with --home-assistant, --ha-lights and --ha-token-file).

    The first half of the lamps shows the left eye and the second half the right eye. Lamps in a room are slow, so they get
    the steady color without flashes, at most once in GAP_S. Their state is read before the first color, and release()
    applies it again as a scene."""

    name = "homeassistant"
    title = "Home Assistant"
    GAP_S = 1.0
    MAX_LIGHTS = 32
    LIGHT_ID = re.compile(r"light\.[a-z0-9_]{1,120}")
    KEPT = ("brightness", "effect", "color_mode", "hs_color", "rgb_color", "rgbw_color", "rgbww_color", "xy_color", "color_temp_kelvin")

    def __init__(self, base_url: str, token: str, lights: list[str], brightness: float = 1.0):
        super().__init__(base_url, token, brightness)
        self._lights = lights
        self._sides: tuple[list[str], list[str]] = ([], [])   # the lamps that are there
        self._saved: dict[str, dict[str, Any]] = {}           # lamp -> its state before our first color
        self._last: list[RGB | None] = [None, None]
        self._last_at = -math.inf

    @classmethod
    def light_list(cls, text: str) -> list[str] | None:
        """The names of lamps from the command line, or None if one of them is not the name of a light entity."""
        lights = list(dict.fromkeys(x.strip() for x in text.split(",") if x.strip()))
        return lights if 0 < len(lights) <= cls.MAX_LIGHTS and all(cls.LIGHT_ID.fullmatch(x) for x in lights) else None

    def _read(self, light: str) -> dict[str, Any] | None:
        """The state of a lamp for scene.apply, or None if there is no such lamp or it is out of reach."""
        try:
            info = json.loads(self._call(f"/api/states/{light}"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise
        if info["state"] not in ("on", "off"):
            return None
        return {"state": info["state"], **{k: v for k, v in info["attributes"].items() if k in self.KEPT and v is not None}}

    def connect(self) -> bool:
        try:
            now = {light: self._read(light) for light in self._lights}
        except Exception as exc:
            self._failed(exc)
            return False
        there = [light for light in self._lights if now[light] is not None]
        if not there:
            self.problem = "Home Assistant has none of the lamps in --ha-lights, or they are out of reach."
            return False
        for light in there:
            self._saved.setdefault(light, now[light])   # after an interruption the lamps still show our colors
        half = (len(self._lights) + 1) // 2
        self._sides = ([x for x in there if x in self._lights[:half]], [x for x in there if x in self._lights[half:]])
        self._last, self._up, self.problem = [None, None], True, ""
        return True

    def send(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        now, steady = time.monotonic(), steady_colors(pkt, self._brightness)
        if list(steady) == self._last or now - self._last_at < self.GAP_S:
            return True
        self._last_at = now
        for side, lights in enumerate(self._sides):
            color, level = steady[side], max(steady[side])
            if lights and color != self._last[side]:
                try:
                    self._call("/api/services/light/turn_on", {
                        "entity_id": lights, "brightness": max(1, level), "transition": 1,
                        "rgb_color": [round(v * 255 / level) for v in color] if level else [255, 255, 255]}, timeout=3.0)
                except Exception as exc:
                    # It answers when the lamps are done, and finishes a slow lamp after our time is over
                    if not slow_answer(exc):
                        self._failed(exc)
                        return False
            self._last[side] = color
        return True

    def release(self) -> None:
        saved, self._up = self._saved, False
        if saved and hand_back_state(lambda: self._call("/api/services/scene/apply", {"entities": saved, "transition": 1}, timeout=3.0)):
            self._saved = {}   # otherwise the lamps still show our colors, and the next release() tries again


class DeviceWorker:
    """Runs one backend on its own thread with the newest frame, so a slow or unreachable program (a WLED name that takes
    seconds to resolve, a GG that is starting) never delays the others."""

    def __init__(self, name: str, update: Callable[..., Any], release: Callable[[], None], close: Callable[[], None]):
        self._update, self._release, self._close = update, release, close
        self._cond = threading.Condition()
        self._frame: tuple | None = None
        self._letting_go = False
        self._busy = False
        self._closing = False
        self.last_ok = False
        self._thread = threading.Thread(target=self._run, name=f"dojutsu-rgb-{name}", daemon=True)
        self._thread.start()

    def post(self, *frame: Any) -> None:
        with self._cond:
            self._frame = frame   # an older frame that was not sent yet is simply replaced
            self._cond.notify_all()

    def release(self) -> None:
        with self._cond:
            self._frame, self._letting_go = None, True
            self._cond.notify_all()

    def wait_idle(self, until: float) -> None:
        with self._cond:
            while (self._busy or self._frame is not None) and not self._closing:
                left = until - time.monotonic()
                if left <= 0:
                    return
                self._cond.wait(left)

    def _run(self) -> None:
        while True:
            with self._cond:
                self._busy = False
                self._cond.notify_all()
                while self._frame is None and not self._letting_go and not self._closing:
                    self._cond.wait()
                if self._closing:
                    break
                letting_go, self._letting_go = self._letting_go, False
                frame, self._frame = self._frame, None
                self._busy = True
            try:
                if letting_go:
                    self.last_ok = False
                    self._release()
                if frame is not None:
                    self.last_ok = bool(self._update(*frame))
            except Exception:
                self.last_ok = False
        try:
            self._close()
        except Exception:
            pass

    def close(self) -> None:
        with self._cond:
            self._closing = True
            self._cond.notify_all()

    def join(self, timeout: float) -> None:
        self._thread.join(timeout)


# ---------------- Bridge state and HTTP server ----------------
class RGBBridgeState:
    # A frame older than the newest one by up to this much is out of order and dropped; a bigger jump back means the
    # sender's clock changed (or a bogus timestamp was sent), so the bridge resynchronises instead of freezing.
    STALE_WINDOW_MS = 5000.0
    HW_WAIT_S = 0.5         # how long a request of a local tool waits for its frame to reach the devices ("hw" field)
    SOURCE_HOLD_S = 3.0     # another wallpaper may take over when the current one has been silent for this long
    IDLE_RELEASE_S = 10.0   # no color for this long (wallpaper killed, page crashed): the lights are handed back

    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.brightness = clamp(args.brightness, 0.05, 1.0)
        self.packets = 0
        self.dropped_stale = 0
        self.last_eye = ""
        self.last_rgb: tuple[RGB, RGB] = ((0, 0, 0), (0, 0, 0))
        self._last_ts = -math.inf
        self._limiter = FlashLimiter()
        # The wallpaper that controls the lights: its id, when it was last used (its own clock) and last heard
        self._source: str | None = None
        self._source_used = 0.0
        self._source_seen: float | None = None   # None: the lights are handed back
        # The lock guards these fields only; it is never held during device I/O
        self._lock = threading.Lock()
        self._closing = threading.Event()

        b = args.backend
        self.openrgb = OpenRGBBackend(args.openrgb_host, args.openrgb_port) if b in ("auto", "openrgb") else None
        self.razer = RazerChromaBackend() if b in ("auto", "razer") else None
        self.steelseries = SteelSeriesBackend() if b in ("auto", "steelseries") else None
        self.openrazer = OpenRazerBackend(self.brightness) if b == "openrazer" or b == "auto" and OpenRazerBackend.installed() else None
        self.wled = WLEDBackend(args.wled) if args.wled else None
        self.hyperion = HyperionBackend(args.hyperion, args.hyperion_token) if args.hyperion else None
        self.homeassistant = (HomeAssistantBackend(args.home_assistant, args.ha_token, args.ha_lights, self.brightness)
                              if args.home_assistant else None)
        # auto: OpenRGB alone if its SDK server runs, because it drives the devices of all brands; otherwise Razer Synapse,
        # SteelSeries GG and OpenRazer, every one that runs, because they drive different devices. All of them are looked
        # for as long as colors arrive, so they can be opened and closed in any order. The others have an address from the
        # command line and are always used.
        self._openrgb_tried = threading.Event()
        if not self.openrgb:
            self._openrgb_tried.set()
        self._vendor = [x for x in (self.razer, self.steelseries, self.openrazer) if x]
        self._backends = [x for x in (self.openrgb, *self._vendor, self.wled, self.hyperion, self.homeassistant) if x]
        self._told: set[str] = set()   # problems that were printed
        self._workers = [DeviceWorker(x.name, self._updater(x), x.hand_back, x.close) for x in self._backends]
        # The console has its own thread too: selecting text in a console window stops programs that write to it
        if not args.quiet and (args.preview or b in ("preview", "auto", "openrazer") or self.hyperion or self.homeassistant):
            self._workers.append(DeviceWorker("console", self._print_frame, lambda: None, lambda: None))
        self._watch = threading.Thread(target=self._watch_idle, name="dojutsu-rgb-watch", daemon=True)
        self._watch.start()

    def _updater(self, backend: Backend) -> Callable[..., bool]:
        if backend is self.openrgb:
            def update(*frame: Any) -> bool:
                try:
                    return backend.update(*frame)
                finally:
                    self._openrgb_tried.set()
            return update
        if backend not in self._vendor:
            return backend.update

        def update_vendor(*frame: Any) -> bool:
            self._openrgb_tried.wait(2.0)
            if self.openrgb and self.openrgb.connected:
                backend.release()
                return False
            return backend.update(*frame)
        return update_vendor

    @property
    def backend_name(self) -> str:
        alone = self.openrgb is not None and self.openrgb.connected
        on = [b.name for b in self._backends if b.connected and not (alone and b in self._vendor)]
        return " + ".join(on) or (f"{self.args.backend} (waiting)" if self._backends else "preview")

    def _state(self) -> str:
        """What the page may know: whether a program takes the colors, not which one."""
        return "preview" if not self._backends else "connected" if any(b.connected for b in self._backends) else "searching"

    def _reply(self, **more: Any) -> dict[str, Any]:
        return {"ok": True, "stale": False, "state": self._state(), "backend": self.backend_name, "packets": self.packets,
                "droppedStale": self.dropped_stale, **more}

    def handle_packet(self, pkt: dict[str, Any], wait_hw: bool = True) -> dict[str, Any]:
        source = printable(pkt.get("id"), 16)
        used = number(pkt.get("used"), 0.0, time.time() * 1000)   # a time in the future gives no lasting right
        ts = number(pkt.get("ts"), 0.0, math.inf)
        now = time.monotonic()
        with self._lock:
            if source != self._source:
                heard = self._source_seen is not None and now - self._source_seen < self.SOURCE_HOLD_S
                if pkt.get("release") or (heard and used <= self._source_used):
                    return self._reply(state="other" if heard else "released")
                self._source, self._last_ts = source, -math.inf
            # Drop out-of-order stale frames arriving from concurrent HTTP threads
            if ts > 0:
                if self._last_ts - self.STALE_WINDOW_MS <= ts < self._last_ts:
                    self.dropped_stale += 1
                    return self._reply(stale=True)
                self._last_ts = ts
            self._source_used = used
            if pkt.get("release"):
                self._let_go()
                return self._reply(state="released")
            self._source_seen = now
            left_rgb, right_rgb = compute_frame_colors(pkt, self.brightness, self._limiter, now)
            self.packets += 1
            self.last_eye = printable(pkt.get("eye"))
            self.last_rgb = (left_rgb, right_rgb)
            for w in self._workers:
                w.post(left_rgb, right_rgb, pkt)
        # Local tools get the device result ("hw"); browsers only learn the state, so they never wait for devices
        if wait_hw:
            deadline = time.monotonic() + self.HW_WAIT_S
            for w in self._workers:
                w.wait_idle(deadline)
        with self._lock:
            return self._reply(hw=any(w.last_ok for w in self._workers), left=list(left_rgb), right=list(right_rgb))

    def _let_go(self) -> None:
        self._source_seen = None
        if self.openrgb:
            self._openrgb_tried.clear()
        for w in self._workers:
            w.release()

    def _watch_idle(self) -> None:
        step = min(1.0, self.IDLE_RELEASE_S / 4)
        last = time.monotonic()
        while not self._closing.wait(step):
            now = time.monotonic()
            with self._lock:
                if self._source_seen is not None:
                    if now - last > step + 5.0:
                        self._source_seen = now   # the PC slept: give the wallpaper time to go on
                    elif now - self._source_seen > self.IDLE_RELEASE_S:
                        self._let_go()
            last = now

    def _problems(self) -> list[str]:
        alone = self.openrgb is not None and self.openrgb.connected
        return [b.problem for b in self._backends if b.problem and not (alone and b in self._vendor)]

    def _print_frame(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        if sys.stdout is None:
            return False
        try:
            for text in self._problems():
                if text not in self._told:
                    self._told.add(text)
                    sys.stdout.write(f"\n[DOJUTSU RGB] {text}\n")
        except (OSError, ValueError):
            pass
        if not (self.args.preview or not any(b.connected for b in self._backends)):
            return False
        lr, lg, lb = left_rgb
        rr, rg, rb = right_rgb
        lbar = f"\x1b[48;2;{lr};{lg};{lb}m      \x1b[0m"
        rbar = f"\x1b[48;2;{rr};{rg};{rb}m      \x1b[0m"
        try:
            sys.stdout.write(f"\r[DOJUTSU RGB] L:{lbar} R:{rbar} | {printable(pkt.get('eye')):<18} | {self.backend_name:<24}")
            sys.stdout.flush()
        except (OSError, ValueError):
            pass
        return False

    def health(self) -> dict[str, Any]:
        devices = [name for b in (self.openrgb, self.openrazer) if b for name in b.device_names()]
        with self._lock:
            return {
                "ok": True,
                "backend": self.backend_name,
                "devices": devices,
                "problems": self._problems(),
                "packets": self.packets,
                "droppedStale": self.dropped_stale,
                "lastEye": self.last_eye,
                "left": list(self.last_rgb[0]),
                "right": list(self.last_rgb[1]),
            }

    def close(self) -> None:
        """Hands the lights back and ends the threads. Windows gives a closing console window about 5 s, so all programs
        are told at the same time."""
        self._closing.set()
        for w in self._workers:
            w.close()
        end = time.monotonic() + 6.0
        for w in self._workers:
            w.join(max(0.1, end - time.monotonic()))


def is_loopback_host_header(host: str | None) -> bool:
    """DNS-rebinding guard: the request must be addressed to the loopback interface by name/IP."""
    return bool(host) and LOOPBACK_HOST_HEADER.fullmatch(host.strip().lower()) is not None


def is_allowed_origin(origin: str | None, extra: frozenset[str] = frozenset(), allow_null: bool = True) -> bool:
    """Allow the wallpaper itself: no Origin (curl / native), file:// ("null"; also sent by sandboxed iframes, so it
    can be disabled with --strict-origin), Lively's https://<hash>.localhost virtual host, loopback pages, plus
    explicitly trusted origins (--allow-origin). Everything else is refused."""
    if origin is None:
        return True
    if any(ch.isspace() or not ch.isprintable() for ch in origin.strip()):
        return False
    o = origin.strip().lower().rstrip("/")
    if o in extra:
        return True
    if o in ("null", "file:"):   # "file://" without its slashes: older Chromium-based hosts send it for file:// pages
        return allow_null
    try:
        u = urllib.parse.urlsplit(o)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme in ("http", "https") and (host in LOOPBACK_HOSTS or host == "localhost" or host.endswith(".localhost"))


def is_fetch_request(headers: Any) -> bool:
    """Browsers label every request. The wallpaper uses fetch() (mode "cors", destination "empty"); a form post or a
    navigation from another site can arrive with Origin "null" and is refused here. Local tools send no such headers."""
    mode = (headers.get("Sec-Fetch-Mode") or "cors").strip().lower()
    dest = (headers.get("Sec-Fetch-Dest") or "empty").strip().lower()
    return mode == "cors" and dest == "empty"


def make_handler(state: RGBBridgeState, allowed_origins: frozenset[str] = frozenset(), allow_null: bool = True,
                 on_quit: Callable[[], None] | None = None):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 5   # seconds a client may take to send its request (idle / half-sent connections are closed)

        def log_message(self, fmt: str, *args) -> None:
            pass

        def _cors_origin(self) -> str | None:
            origin = self.headers.get("Origin")
            if origin is None or not is_allowed_origin(origin, allowed_origins, allow_null):
                return None
            return origin.strip()   # unchanged: a browser compares it letter by letter ("file://" is not "file:")

        def _send_json(self, code: int, obj: dict[str, Any], cors: bool = True) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            allow = self._cors_origin() if cors else None
            if allow is not None:
                self.send_header("Access-Control-Allow-Origin", allow)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                # Chrome Private Network Access preflight (file:// / https pages talking to 127.0.0.1)
                if self.headers.get("Access-Control-Request-Private-Network", "").lower() == "true":
                    self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()
            self.wfile.write(raw)

        def _drain_body(self, limit: int = 65536) -> None:
            """Read (and discard) an unread request body before answering with an error: closing a socket with unread
            data makes Windows send a TCP RST, so the client would see 'connection aborted' instead of our status."""
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                return
            if 0 < length <= limit:
                try:
                    self.rfile.read(length)
                except OSError:
                    pass

        def _guard(self) -> bool:
            """Refuse (without acting) requests that are not addressed to loopback or come from a foreign web page."""
            if not is_loopback_host_header(self.headers.get("Host")):
                self._drain_body()
                self._send_json(421, {"ok": False, "error": "bad_host"})
                return False
            if not is_allowed_origin(self.headers.get("Origin"), allowed_origins, allow_null):
                self._drain_body()
                self._send_json(403, {"ok": False, "error": "origin_not_allowed"})
                return False
            if self.command in ("POST", "OPTIONS") and not is_fetch_request(self.headers):
                self._drain_body()
                self._send_json(403, {"ok": False, "error": "fetch_only"})
                return False
            return True

        def do_OPTIONS(self) -> None:
            if self._guard():
                self._send_json(200, {"ok": True})

        def do_GET(self) -> None:
            if not self._guard():
                return
            if self.path.split("?")[0] in ("/", "/health", "/status"):
                # Status is for local tools (curl / browser address bar) only: no CORS, so no web page can read it
                self._send_json(200, state.health(), cors=False)
            else:
                self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:
            if not self._guard():
                return
            if self.path.split("?")[0] == "/quit":
                # For --stop and --autostart off. Browsers always send an Origin with a POST, so no page can use it
                self._drain_body()
                if self.headers.get("Origin") is not None or on_quit is None:
                    self._send_json(403, {"ok": False, "error": "local_tools_only"})
                    return
                self._send_json(200, {"ok": True})
                on_quit()
                return
            if self.path.split("?")[0] != "/rgb":
                self._drain_body()
                self._send_json(404, {"ok": False, "error": "not_found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 8192:
                    self._drain_body()
                    raise ValueError("Content-Length must be 1..8192 bytes")
                body = self.rfile.read(length)
                pkt = json.loads(body.decode("utf-8"))
                if not isinstance(pkt, dict):
                    raise ValueError("Payload must be a JSON object")
                res = state.handle_packet(pkt, wait_hw=self.headers.get("Origin") is None)
                # Browsers only need "accepted" and the state the Studio shows; details (program names, colors, counters) are
                # for local tools without an Origin
                if self.headers.get("Origin") is not None:
                    res = {"ok": bool(res.get("ok")), "stale": bool(res.get("stale")), "state": res.get("state")}
                self._send_json(200, res)
            except Exception:
                self._send_json(400, {"ok": False, "error": "bad_request"})

    return Handler


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    # On Windows SO_REUSEADDR lets a second process bind the same port (frames would be split between two bridges),
    # so only enable it on POSIX where it just skips TIME_WAIT.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True
    max_connections = 64   # connections served at once; more are closed right away instead of piling up threads
    # Listen backlog. The default of 5 is too small on Windows: when it is full, Windows refuses new connections at
    # once instead of letting the client retry, so a short burst of requests could fail.
    request_queue_size = 64

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._slots = threading.BoundedSemaphore(self.max_connections)
        super().__init__(*args, **kwargs)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A client that closes the connection early, such as a wallpaper that ends, is no error worth a traceback."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def on_console_close(cleanup: Any) -> Any:
    """Windows: runs cleanup when the console window is closed (or the user logs off / Windows shuts down). Python gets
    no KeyboardInterrupt for these and Windows ends the process a few seconds later, so without this the bridge could
    not hand the lighting back (Razer session, SteelSeries GameSense game). Returns the callback, which the caller
    must keep referenced."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        def handler(event: int) -> bool:
            if event == 1:               # Ctrl+Break would end Python at once: stop the server the way Ctrl+C does
                import _thread
                _thread.interrupt_main()
                return True
            if event not in (2, 5, 6):   # CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT
                return False             # Ctrl+C: Python's own handler raises KeyboardInterrupt
            try:
                cleanup()
            except Exception:
                pass
            return True

        if ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True):
            return handler
    except Exception:
        pass
    return None


def on_session_end(cleanup: Callable[[], None]) -> None:
    """Windows: runs cleanup at sign-out and shutdown. The autostart bridge has no console, and Windows doesn't send these
    console events to a program that has loaded user32.dll; every program with a window gets a message, so this makes a
    window that is never shown."""
    if os.name != "nt":
        return

    def run() -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
            proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

            class WindowClass(ctypes.Structure):
                _fields_ = [("style", wintypes.UINT), ("proc", proc_type), ("cls_extra", ctypes.c_int), ("wnd_extra", ctypes.c_int),
                            ("instance", wintypes.HINSTANCE), ("icon", wintypes.HANDLE), ("cursor", wintypes.HANDLE),
                            ("background", wintypes.HANDLE), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]

            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.DefWindowProcW.restype = ctypes.c_ssize_t
            user32.RegisterClassW.argtypes = [ctypes.POINTER(WindowClass)]
            user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
                                               wintypes.HWND, wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPVOID]
            user32.CreateWindowExW.restype = wintypes.HWND
            user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
            kernel32.GetModuleHandleW.argtypes, kernel32.GetModuleHandleW.restype = [wintypes.LPCWSTR], wintypes.HMODULE

            @proc_type
            def proc(hwnd: Any, msg: int, wparam: int, lparam: int) -> int:
                if msg == 0x0016 and wparam:   # WM_ENDSESSION: Windows ends the program after this returns
                    try:
                        cleanup()
                    except Exception:
                        pass
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            instance = kernel32.GetModuleHandleW(None)
            cls = WindowClass(proc=proc, instance=instance, name="DojutsuRGBBridge")
            if user32.RegisterClassW(ctypes.byref(cls)) and user32.CreateWindowExW(
                    0, cls.name, cls.name, 0, 0, 0, 0, 0, None, None, instance, None):
                msg = wintypes.MSG()
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            pass

    threading.Thread(target=run, name="dojutsu-rgb-session", daemon=True).start()


def enable_ansi_console() -> None:
    """Turn on ANSI/VT colors in the classic Windows console (Windows Terminal already supports them)."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        pass


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"   # of the current user; no administrator rights needed
RUN_NAME = "DojutsuRGBBridge"
TOKEN_FILES = ("--hyperion-token-file", "--ha-token-file")


def autostart_command(python: str, script: str, argv: list[str], exists: Callable[[str], bool] = os.path.exists) -> str:
    """The command Windows runs at logon: the windowless Python next to this one, this script and its other options. Windows
    starts it in another folder, so the token files get their full path."""
    windowless = os.path.join(os.path.dirname(python), "pythonw.exe")
    keep, skip = [], False
    for arg in argv:
        if skip or arg in ("--quiet", "--preview") or arg.startswith("--autostart="):
            skip = False
        elif arg == "--autostart":
            skip = True
        elif keep and keep[-1] in TOKEN_FILES:
            keep.append(token_path(arg))
        elif arg.startswith(tuple(f"{x}=" for x in TOKEN_FILES)):
            name, _, path = arg.partition("=")
            keep.append(f"{name}={token_path(path)}")
        else:
            keep.append(arg)
    quoted = [f'"{p}"' for p in (windowless if exists(windowless) else python, script)]
    return " ".join([*quoted, "--quiet", *([subprocess.list2cmdline(keep)] if keep else [])])


def running_bridge(port: int) -> bool:
    """True if a bridge already answers on the port."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            pass
        info = json.loads(http_call(f"http://127.0.0.1:{port}/health", "GET", timeout=1.0))
        return isinstance(info, dict) and "backend" in info and "droppedStale" in info
    except Exception:
        return False


def stop_bridge(port: int) -> bool:
    if not running_bridge(port):
        return False
    try:
        http_call(f"http://127.0.0.1:{port}/quit", "POST", b"{}", timeout=2.0)
    except Exception:
        return False
    end = time.monotonic() + 8.0
    while running_bridge(port) and time.monotonic() < end:
        time.sleep(0.2)
    return True


def stop_on_signals(stop: Callable[[], None]) -> None:
    """Linux and macOS: kill, the end of a session and a closed terminal stop the server the way Ctrl+C does. Python would
    end at once and leave the lights as they are. See on_console_close for Windows."""
    if os.name == "nt":
        return
    for num in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(num) is not signal.SIG_IGN:   # nohup
            signal.signal(num, lambda *_: stop())


def set_autostart(on: bool, port: int) -> int:
    if os.name != "nt":
        print("[DOJUTSU RGB] --autostart is only available on Windows. README-RGB.md shows how to do it on Linux.", file=sys.stderr)
        return 2
    import winreg

    stopped = stop_bridge(port)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if not on:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
            print("[DOJUTSU RGB] The bridge no longer starts with Windows." + (" It was stopped." if stopped else ""))
            return 0
        command = autostart_command(sys.executable, os.path.abspath(__file__), sys.argv[1:])
        winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)
    subprocess.Popen(command, close_fds=True, creationflags=0x00000008)   # DETACHED_PROCESS
    print("[DOJUTSU RGB] The bridge now runs without a window and starts with Windows.\n"
          "              If you move or delete this folder, turn this off first (Autostart-Off.bat or --autostart off).")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Dojutsu Studio Local RGB Keyboard/LED Bridge", allow_abbrev=False)
    ap.add_argument("--port", type=int, default=17420, help="Local HTTP bridge port (default: 17420)")
    ap.add_argument("--backend", choices=["auto", "openrgb", "razer", "steelseries", "openrazer", "preview"], default="auto",
                    help="auto (default): OpenRGB if its SDK server is running, otherwise Razer Chroma (Synapse), "
                         "SteelSeries GG (GameSense) and OpenRazer (Linux), every one that is running. steelseries reads the "
                         "GameSense address from SteelSeries GG's coreProps.json. preview: console only")
    ap.add_argument("--openrgb-host", default="127.0.0.1", help="OpenRGB SDK host (default: 127.0.0.1)")
    ap.add_argument("--openrgb-port", type=int, default=6742, help="OpenRGB SDK port (default: 6742)")
    ap.add_argument("--wled", default="", help="Optional local WLED URL (e.g. http://192.168.1.50)")
    ap.add_argument("--hyperion", default="", metavar="URL",
                    help="Also send the colors to Hyperion or HyperHDR, the ambient light behind a screen (e.g. http://127.0.0.1:8090)")
    ap.add_argument("--hyperion-token-file", default="", metavar="FILE",
                    help="Text file with a Hyperion API token, if its settings ask for one")
    ap.add_argument("--home-assistant", default="", metavar="URL",
                    help="Also set lamps of a Home Assistant (e.g. http://192.168.1.60:8123); needs the next two options")
    ap.add_argument("--ha-lights", default="", metavar="LIGHTS",
                    help="The lamps, e.g. light.desk,light.shelf; the first half shows the left eye, the second half the right eye")
    ap.add_argument("--ha-token-file", default="", metavar="FILE", help="Text file with a long-lived access token of Home Assistant")
    ap.add_argument("--brightness", type=float, default=1.0, help="Global LED brightness 0.05..1.0")
    ap.add_argument("--preview", action="store_true", help="Also print live ANSI color preview in console")
    ap.add_argument("--quiet", action="store_true", help="Suppress console output")
    ap.add_argument("--allow-origin", action="append", default=[], metavar="ORIGIN",
                    help="Extra trusted web origin allowed to send colors, e.g. https://<you>.github.io (repeatable)")
    ap.add_argument("--strict-origin", action="store_true",
                    help='Also refuse "null"-origin pages (file:// and sandboxed iframes). Fine for Lively / browser use; '
                         "Wallpaper Engine and the standalone launcher (file://) need it off")
    ap.add_argument("--autostart", choices=["on", "off"],
                    help="on: start this bridge with Windows, without a window, with the other options given here. off: undo it")
    ap.add_argument("--stop", action="store_true", help="End a bridge that is running on --port")
    args = ap.parse_args()
    if not 1 <= args.port <= 65535:
        ap.error("--port must be 1..65535")
    if args.wled and not device_url(args.wled):
        ap.error("--wled must be an http:// or https:// address, e.g. http://192.168.1.50")
    if args.hyperion and not device_url(args.hyperion):
        ap.error("--hyperion must be an http:// or https:// address, e.g. http://127.0.0.1:8090")
    if args.home_assistant and not device_url(args.home_assistant):
        ap.error("--home-assistant must be an http:// or https:// address, e.g. http://192.168.1.60:8123")
    args.hyperion, args.home_assistant = device_url(args.hyperion) or "", device_url(args.home_assistant) or ""
    args.hyperion_token = args.ha_token = ""
    if args.hyperion and args.hyperion_token_file:
        args.hyperion_token = read_token(args.hyperion_token_file)
        if not args.hyperion_token:
            ap.error("--hyperion-token-file must be a text file that contains only the token")
    if args.home_assistant:
        args.ha_lights = HomeAssistantBackend.light_list(args.ha_lights)
        if not args.ha_lights:
            ap.error(f"--home-assistant needs --ha-lights with 1 to {HomeAssistantBackend.MAX_LIGHTS} lamps, e.g. light.desk,light.shelf")
        args.ha_token = read_token(args.ha_token_file) if args.ha_token_file else None
        if not args.ha_token:
            ap.error("--home-assistant needs --ha-token-file, a text file that contains only a long-lived access token")
    if args.backend == "openrazer" and not args.stop and not OpenRazerBackend.installed():
        ap.error("--backend openrazer needs Linux and the Python library of OpenRazer (package python3-openrazer)")
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")   # never crash on characters the console can't show
        except (AttributeError, ValueError):
            pass
    extra = frozenset(o.strip().lower().rstrip("/") for o in args.allow_origin if o.strip())

    if args.stop:
        print("[DOJUTSU RGB] " + ("Bridge stopped." if stop_bridge(args.port) else f"No bridge is running on port {args.port}."))
        return 0
    if args.autostart:
        return set_autostart(args.autostart == "on", args.port)
    if running_bridge(args.port):
        if not args.quiet:
            print(f"[DOJUTSU RGB] A bridge is already running on port {args.port}. Use --stop to end it.")
        return 0 if args.quiet else 1

    enable_ansi_console()
    state = RGBBridgeState(args)
    httpd: ReusableTCPServer
    # shutdown() waits for serve_forever() to end, so a request can't call it on its own thread
    quit_later = lambda: threading.Thread(target=lambda: httpd.shutdown(), daemon=True).start()
    try:
        httpd = ReusableTCPServer(("127.0.0.1", args.port),
                                  make_handler(state, extra, allow_null=not args.strict_origin, on_quit=quit_later))
    except OSError as exc:
        state.close()
        in_use = exc.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 10048)) or getattr(exc, "winerror", 0) in (10048, 10013)
        msg = (f"Port {args.port} is used by another program. Close it, or use --port <n> and set rgbBridgeUrl to "
               f"http://127.0.0.1:<n>/rgb in config.json (see README-RGB.md).") if in_use else f"Cannot listen on 127.0.0.1:{args.port}: {exc}"
        print(f"[DOJUTSU RGB] {msg}", file=sys.stderr)
        return 2
    close_hook = on_console_close(state.close)   # kept referenced while the server runs
    on_session_end(state.close)
    stop_on_signals(quit_later)

    if not args.quiet:
        print(f"=== Dojutsu RGB Bridge listening on http://127.0.0.1:{args.port}/rgb ===")
        print(f"  Backend : {args.backend}")
        if args.wled:
            print(f"  WLED    : {args.wled}")
        if args.hyperion:
            print(f"  Hyperion: {args.hyperion}")
        if args.home_assistant:
            print(f"  Home Assistant: {args.home_assistant} ({', '.join(args.ha_lights)})")
        print("  Turn on 'RGB keyboard / LED sync' in the Studio (CONFIG button) or in Lively / Wallpaper Engine.")
        print("  Press Ctrl+C to stop.\n")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()
        httpd.server_close()
        state.close()
        try:
            if not args.quiet:
                print("\n[DOJUTSU RGB] Bridge stopped.")
        except OSError:   # the terminal was closed
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
