#!/usr/bin/env python3
"""
Dojutsu ASCII Wallpaper Studio: RGB keyboard and LED bridge

Receives the eye colors from the wallpaper on 127.0.0.1:17420 and sends them to:
  - the OpenRGB SDK server (127.0.0.1:6742), which supports keyboards, mice, RAM, fans and LED strips of many brands
  - Razer Chroma's REST API (localhost:54235, Razer Synapse)
  - SteelSeries GameSense (SteelSeries GG; the address is read from its coreProps.json, loopback only)
  - a WLED device on the local network (--wled http://<address>)
  - the console, as colored blocks (--backend preview)

The left eye goes to the left half of the keyboard and the right eye to the right half (using the key matrix when
OpenRGB reports one, and the 22 x 6 key grid of Razer Chroma and SteelSeries GG). Jutsu, click flashes, audio bass and
lightning briefly switch to the "hot" color, at most three times per second, and sleep mode dims the LEDs. When the
wallpaper pauses, closes or turns the sync off, the devices get their own lighting back. Only the Python standard
library is used.

Security:
  - Listens on 127.0.0.1 only and accepts requests only if they are addressed to a loopback host name (DNS
    rebinding) and come from the wallpaper itself (file://, Lively's *.localhost pages, loopback pages) through
    fetch(); form posts and page loads from other websites are refused. Web pages can't read anything from the
    bridge, only send colors. --allow-origin adds trusted pages; --strict-origin also refuses the "null" origin
    (which file:// hosts such as Wallpaper Engine need).
  - Talks to each device program on its own thread, limits the size and time of OpenRGB replies, uses no proxy and no redirects
    for HTTP devices, and prints only printable characters from requests.

Usage:
    python rgb-bridge/dojutsu_rgb_bridge.py
    python rgb-bridge/dojutsu_rgb_bridge.py --backend openrgb --openrgb-port 6742
    python rgb-bridge/dojutsu_rgb_bridge.py --backend razer
    python rgb-bridge/dojutsu_rgb_bridge.py --backend steelseries
    python rgb-bridge/dojutsu_rgb_bridge.py --wled http://192.168.1.50
    python rgb-bridge/dojutsu_rgb_bridge.py --backend preview
    python rgb-bridge/dojutsu_rgb_bridge.py --autostart on      (start with Windows, without a window; "off" undoes it)
    python rgb-bridge/dojutsu_rgb_bridge.py --stop              (ends a bridge that runs without a window)
"""
from __future__ import annotations

import argparse
import errno
import http.server
import json
import math
import os
import re
import select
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
from typing import Any, Callable

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
LOOPBACK_HOST_HEADER = re.compile(r"(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?")


def printable(text: Any, limit: int = 48) -> str:
    """Printable characters only: text from a request can never carry terminal escape sequences to the console."""
    return "".join(ch for ch in text if ch.isprintable())[:limit] if isinstance(text, str) else ""


# Outbound HTTP (Razer Chroma, SteelSeries GameSense, WLED): no proxy (not even the system proxy), no redirects and no file:/ftp:/data: URLs,
# so neither a device nor a local process posing as one can send the bridge anywhere else. A bare OpenerDirector (unlike
# urllib.request.urlopen / build_opener) has no ProxyHandler, so environment and Windows proxy settings are never used.
_HTTP = urllib.request.OpenerDirector()
for _handler in (urllib.request.UnknownHandler(), urllib.request.HTTPHandler(),
                 urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor()):
    _HTTP.add_handler(_handler)
if hasattr(urllib.request, "HTTPSHandler"):
    _HTTP.add_handler(urllib.request.HTTPSHandler())


def http_call(url: str, method: str, body: bytes | None = None, timeout: float = 0.35, limit: int = 65536,
              host: str | None = None) -> bytes:
    """One small JSON request with a hard overall deadline and a bounded reply."""
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if host:
        headers["Host"] = host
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


RGB = "tuple[int, int, int]"


class Backend:
    """One device program. update() runs on the program's own thread with every new frame: it looks for the program (at
    most every RETRY_S) while it is not connected, then sends the frame. release() gives the devices their own lighting
    back until the next frame, close() does the same for good."""

    name = ""
    RETRY_S = 4.0
    KEEPALIVE_S = 5.0   # an unchanged frame is sent again after this long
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
                    _, pid, pdata = self._recv_pkt()
                    if pid == self.PKT_REQ_PROTOCOL_VERSION and len(pdata) >= 4:
                        self.proto_ver = min(3, struct.unpack("<I", pdata[:4])[0])
                except Exception:
                    self.proto_ver = 0

                self._send_pkt(0, self.PKT_SET_CLIENT_NAME, b"Dojutsu ASCII Wallpaper Studio\x00")
                self._send_pkt(0, self.PKT_REQ_CONTROLLER_COUNT)
                _, _, cdata = self._recv_pkt()
                (count,) = struct.unpack("<I", cdata[:4])
                count = min(count, self.MAX_DEVICES)

                self.devices = []
                for idx in range(count):
                    req = struct.pack("<I", self.proto_ver) if self.proto_ver >= 1 else b""
                    self._send_pkt(idx, self.PKT_REQ_CONTROLLER_DATA, req)
                    _, _, ddata = self._recv_pkt()
                    try:
                        info = self._parse_controller(idx, ddata)
                    except Exception:
                        info = {"index": idx, "name": f"OpenRGB Device {idx}", "leds": 1, "sides": b"\x00"}
                    twins = sum(1 for d in self.devices if d.get("key", ())[:3] == info.get("key"))
                    if info.get("key"):
                        info["key"] = (*info["key"], twins)   # two equal devices without a serial number
                    self.devices.append(info)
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
                except Exception:
                    pass
            self._saved.clear()
            self._held, self._last = False, None
            self._drop()   # the next color connects again and reads what the devices show then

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
        with self._lock:
            return [d["name"] for d in self.devices] if self.sock else []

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

    def __init__(self, endpoint: str | None = None):
        self.endpoint = endpoint or self.ENDPOINT
        self.uri: str | None = None
        self._ipv4 = False   # localhost answered on 127.0.0.1
        self._last_hb = 0.0
        self._fresh = False   # no request has gone through on this session yet
        self._shown: dict[str, tuple] = {}      # device type -> the colors it has and when they were sent
        self._missing: dict[str, float] = {}    # device type -> when it answered with an error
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
                return bool(self.uri)
            except Exception:
                self.uri = None
                return False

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
            http_call(self.url, "POST", json.dumps(obj).encode("utf-8"))
            return True
        except Exception:
            return False

    def release(self) -> None:
        old, self._saved, self._last = self._saved, None, None
        if old is None:
            return
        self._up = False   # the state is read again before the next color
        preset, seg = old.get("ps"), old.get("seg")
        if old.get("on") and isinstance(preset, int) and preset > 0:
            self._post({"ps": preset})
            return
        back: dict[str, Any] = {"on": bool(old.get("on")), "tt": 2}
        if isinstance(seg, list) and seg and isinstance(seg[0], dict) and "col" in seg[0]:
            back["seg"] = [{"id": seg[0].get("id", 0), "col": seg[0]["col"]}]
        self._post(back)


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
        self.wled = WLEDBackend(args.wled) if args.wled else None
        # auto: OpenRGB alone if its SDK server runs, because it drives the devices of all brands; otherwise Razer Synapse
        # and SteelSeries GG, every one that runs, because they drive different devices. All of them are looked for as long
        # as colors arrive, so they can be opened and closed in any order.
        self._openrgb_tried = threading.Event()
        if not self.openrgb:
            self._openrgb_tried.set()
        self._backends = [x for x in (self.openrgb, self.razer, self.steelseries, self.wled) if x]
        self._workers = [DeviceWorker(x.name, self._updater(x), x.hand_back, x.close) for x in self._backends]
        # The console has its own thread too: selecting text in a console window stops programs that write to it
        if not args.quiet and (args.preview or b == "preview" or b == "auto"):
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
        if backend is self.wled:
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
        on = [b.name for b in self._backends if b.connected]
        if self.openrgb and self.openrgb.connected:
            on = [n for n in on if n in ("openrgb", "wled")]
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

    def _print_frame(self, left_rgb: RGB, right_rgb: RGB, pkt: dict[str, Any]) -> bool:
        if sys.stdout is None or not (self.args.preview or not any(b.connected for b in self._backends)):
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
        with self._lock:
            return {
                "ok": True,
                "backend": self.backend_name,
                "devices": self.openrgb.device_names() if self.openrgb else [],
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


def autostart_command(python: str, script: str, argv: list[str], exists: Callable[[str], bool] = os.path.exists) -> str:
    """The command Windows runs at logon: the windowless Python next to this one, this script and its other options."""
    windowless = os.path.join(os.path.dirname(python), "pythonw.exe")
    keep, skip = [], False
    for arg in argv:
        if skip or arg in ("--quiet", "--preview") or arg.startswith("--autostart="):
            skip = False
        elif arg == "--autostart":
            skip = True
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


def set_autostart(on: bool, port: int) -> int:
    if os.name != "nt":
        print("[DOJUTSU RGB] --autostart is only available on Windows.", file=sys.stderr)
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
    ap = argparse.ArgumentParser(description="Dojutsu Studio Local RGB Keyboard/LED Bridge")
    ap.add_argument("--port", type=int, default=17420, help="Local HTTP bridge port (default: 17420)")
    ap.add_argument("--backend", choices=["auto", "openrgb", "razer", "steelseries", "preview"], default="auto",
                    help="auto (default): OpenRGB if its SDK server is running, otherwise Razer Chroma (Synapse) and "
                         "SteelSeries GG (GameSense), every one that is running. steelseries reads the GameSense "
                         "address from SteelSeries GG's coreProps.json. preview: console only")
    ap.add_argument("--openrgb-host", default="127.0.0.1", help="OpenRGB SDK host (default: 127.0.0.1)")
    ap.add_argument("--openrgb-port", type=int, default=6742, help="OpenRGB SDK port (default: 6742)")
    ap.add_argument("--wled", default="", help="Optional local WLED URL (e.g. http://192.168.1.50)")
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
    if args.wled:
        try:
            wu = urllib.parse.urlsplit(args.wled)
            wled_ok = wu.scheme in ("http", "https") and bool(wu.hostname) and (wu.port or 0) >= 0  # .port checks it
        except ValueError:
            wled_ok = False
        if not wled_ok:
            ap.error("--wled must be an http:// or https:// address, e.g. http://192.168.1.50")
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

    if not args.quiet:
        print(f"=== Dojutsu RGB Bridge listening on http://127.0.0.1:{args.port}/rgb ===")
        print(f"  Backend : {args.backend}")
        if args.wled:
            print(f"  WLED    : {args.wled}")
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
        if not args.quiet:
            print("\n[DOJUTSU RGB] Bridge stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
