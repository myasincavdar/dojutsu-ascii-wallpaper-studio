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
OpenRGB reports one, and the 22 x 6 key grid on SteelSeries per-key keyboards). Jutsu, click flashes, audio bass and
lightning briefly switch to the "hot" color, and sleep mode dims the LEDs. Only the Python standard library is used.

Security:
  - Listens on 127.0.0.1 only and accepts requests only if they are addressed to a loopback host name (DNS
    rebinding) and come from the wallpaper itself (file://, Lively's *.localhost pages, loopback pages) through
    fetch(); form posts and page loads from other websites are refused. Web pages can't read anything from the
    bridge, only send colors. --allow-origin adds trusted pages; --strict-origin also refuses the "null" origin
    (which file:// hosts such as Wallpaper Engine need).
  - Talks to devices on its own thread, limits the size and time of OpenRGB replies, uses no proxy and no redirects
    for HTTP devices, and prints only printable characters from requests.

Usage:
    python rgb-bridge/dojutsu_rgb_bridge.py
    python rgb-bridge/dojutsu_rgb_bridge.py --backend openrgb --openrgb-port 6742
    python rgb-bridge/dojutsu_rgb_bridge.py --backend razer
    python rgb-bridge/dojutsu_rgb_bridge.py --backend steelseries
    python rgb-bridge/dojutsu_rgb_bridge.py --wled http://192.168.1.50
    python rgb-bridge/dojutsu_rgb_bridge.py --backend preview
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
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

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


def compute_frame_colors(pkt: dict[str, Any], brightness: float = 1.0) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Compute final (left_rgb, right_rgb) from a Dojutsu Studio RGB packet."""
    main = parse_rgb(pkt.get("main"), (255, 20, 28))
    hot = parse_rgb(pkt.get("hot"), (255, 184, 140))
    deep = parse_rgb(pkt.get("deep"), (80, 0, 10))
    right = parse_rgb(pkt.get("rightMain"), main) if pkt.get("dual") else main
    right_hot = parse_rgb(pkt.get("rightHot"), hot) if pkt.get("dual") else hot

    flash = clamp(float(pkt.get("flash", 0.0) or 0.0), 0.0, 1.5)
    jutsu = clamp(float(pkt.get("jutsu", 0.0) or 0.0), 0.0, 1.0)
    lightning = clamp(float(pkt.get("lightning", 0.0) or 0.0), 0.0, 1.0)
    bass = clamp(float(pkt.get("bass", 0.0) or 0.0), 0.0, 1.5)
    asleep = bool(pkt.get("asleep", False))

    if asleep:
        dim = scale_rgb(deep, 0.35 * brightness)
        return dim, dim

    hot_mix = clamp(flash * 0.65 + jutsu * 0.45 + bass * 0.38, 0.0, 0.92)
    left_c = lerp_rgb(main, hot, hot_mix)
    right_c = lerp_rgb(right, right_hot, hot_mix)

    if lightning > 0.05:
        bolt = (210, 238, 255)
        left_c = lerp_rgb(left_c, bolt, lightning * 0.85)
        right_c = lerp_rgb(right_c, bolt, lightning * 0.85)

    return scale_rgb(left_c, brightness), scale_rgb(right_c, brightness)


# ---------------- OpenRGB (binary TCP protocol) ----------------
class OpenRGBBackend:
    """OpenRGB SDK client (protocol v0..v3), standard library only."""

    PKT_REQ_CONTROLLER_COUNT = 0
    PKT_REQ_CONTROLLER_DATA = 1
    PKT_REQ_PROTOCOL_VERSION = 40
    PKT_SET_CLIENT_NAME = 50
    PKT_UPDATE_LEDS = 1050
    PKT_SET_CUSTOM_MODE = 1100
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
        self._deadline: float | None = None
        self._lock = threading.RLock()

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
        """Parse OpenRGB RGBController data to extract name and LED count."""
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
        _serial, off = self._read_str(data, off)
        _loc, off = self._read_str(data, off)

        # Skip modes safely across protocol versions
        (num_modes,) = struct.unpack_from("<H", data, off)
        off += 2
        off += 4  # active_mode (int32)
        for _ in range(num_modes):
            _mname, off = self._read_str(data, off)
            # value, flags, speed_min, speed_max, [brightness_min, brightness_max if v>=3],
            # colors_min, colors_max, speed, [brightness if v>=3], direction, color_mode
            if self.proto_ver >= 3:
                off += 12 * 4
            else:
                off += 9 * 4
            (m_colors,) = struct.unpack_from("<H", data, off)
            off += 2 + m_colors * 4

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
        return {
            "index": dev_idx,
            "name": name or f"Device {dev_idx}",
            "leds": n,
            "sides": self._led_sides(n, zones),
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
            self.close()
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
                    self.devices.append(info)
                    try:
                        self._send_pkt(idx, self.PKT_SET_CUSTOM_MODE)
                    except Exception:
                        pass
                return True
            except Exception:
                self.close()
                return False
            finally:
                self._deadline = None
                if self.sock:
                    self.sock.settimeout(self.timeout)

    def close(self) -> None:
        with self._lock:
            if self.sock:
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None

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

    def send(self, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int], pkt: dict[str, Any]) -> bool:
        with self._lock:
            if not self.sock:
                return False
            try:
                if self._device_list_changed() and not self.connect(force=True):
                    return False
            except Exception:
                self.close()
                return False
            lr, lg, lb = left_rgb
            rr, rg, rb = right_rgb
            l_bytes = struct.pack("<BBBB", lr, lg, lb, 0)
            r_bytes = struct.pack("<BBBB", rr, rg, rb, 0)
            try:
                for dev in self.devices:
                    n = dev["leds"]
                    if left_rgb == right_rgb or n < 2:
                        colors = l_bytes * n
                    else:
                        sides = dev.get("sides") or bytes(1 if i >= n // 2 else 0 for i in range(n))
                        colors = b"".join(r_bytes if side else l_bytes for side in sides[:n])
                    payload = struct.pack("<IH", 6 + n * 4, n) + colors
                    self._send_pkt(dev["index"], self.PKT_UPDATE_LEDS, payload)
                return True
            except Exception:
                self.close()
                return False


# ---------------- Razer Chroma (REST) ----------------
class RazerChromaBackend:
    """Razer Chroma SDK REST client (Razer Synapse, localhost:54235)."""

    def __init__(self, endpoint: str = "http://localhost:54235/razer/chromasdk"):
        self.endpoint = endpoint
        self.uri: str | None = None
        self._ipv4 = False   # localhost answered on 127.0.0.1
        self._last_hb = 0.0
        self._fresh = False   # no request has gone through on this session yet
        self._lock = threading.RLock()

    def connect(self) -> bool:
        with self._lock:
            if self.uri:
                return True
            body = json.dumps({
                "title": "Dojutsu ASCII Wallpaper Studio",
                "description": "Real-time Dojutsu ASCII wallpaper RGB sync",
                "author": {"name": "Dojutsu Studio", "contact": "localhost"},
                "device_supported": ["keyboard", "mouse", "headset", "mousepad", "keypad", "chromalink"],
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

    def send(self, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int], pkt: dict[str, Any]) -> bool:
        with self._lock:
            if not self.uri:
                return False
            bgr = left_rgb[0] | (left_rgb[1] << 8) | (left_rgb[2] << 16)
            payload = json.dumps({"effect": "CHROMA_STATIC", "param": {"color": bgr}}).encode("utf-8")
            # Synapse 4 takes about 0.5 s to answer the first request of a new session; later ones take a few ms
            timeout = 1.5 if self._fresh else 0.35
            try:
                for dev in ("keyboard", "mouse", "mousepad", "headset", "keypad", "chromalink"):
                    self._call(f"{self.uri}/{dev}", "PUT", payload, timeout=timeout)
                self._fresh = False
                if time.monotonic() - self._last_hb > 5.0:
                    self._call(f"{self.uri}/heartbeat", "PUT", b"{}")
                    self._last_hb = time.monotonic()
                return True
            except Exception:
                self.uri = None
                return False

    def close(self) -> None:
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


class SteelSeriesBackend:
    """SteelSeries GameSense client (SteelSeries GG), plain HTTP on the loopback address GG writes to coreProps.json.

    One event drives all devices: keyboards with per-key RGB get a 22 x 6 bitmap (left 11 columns = left eye, right
    11 columns = right eye); mice, headsets, mousepads and keyboards with a few lighting zones get the main color on
    each zone. When the bridge stops, the game is removed and GG goes back to its own lighting."""

    GAME = "DOJUTSU_STUDIO"   # GameSense names allow A-Z, 0-9, "-" and "_" only
    EVENT = "EYE_COLORS"
    COLS, ROWS = 22, 6        # GameSense maps this grid to the nearest keys; cells without a key are ignored
    ZONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
    DEINIT_MS = 15000         # GG takes the lighting back after this long without an event (wallpaper paused or closed)
    KEEPALIVE_S = 5.0         # an unchanged frame is sent again after this long, so GG never drops a running wallpaper
    RETRY_S = 4.0             # how often to look for GG again while it is not reachable
    REPLY_LIMIT = 16384       # GG answers with a few bytes of JSON

    def __init__(self, props_path: str | None = None):
        self.props_path = props_path
        self.base: str | None = None        # set while registered and reachable
        self._registered = False            # the game exists in GG and is removed again by close()
        self._last_frame: tuple | None = None
        self._last_event = 0.0
        self._last_try = -math.inf
        self._lock = threading.RLock()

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
            self._last_try = time.monotonic()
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

    def send(self, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int], pkt: dict[str, Any]) -> bool:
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

    def update(self, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int], pkt: dict[str, Any]) -> bool:
        """Entry point for the SteelSeries worker thread: looks for GG again (at most every RETRY_S) while it is not
        reachable, then sends the frame."""
        if not self.base and time.monotonic() - self._last_try >= self.RETRY_S:
            self.connect()
        return self.send(left_rgb, right_rgb, pkt)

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
class WLEDBackend:
    """WLED JSON API client for a device on the local network (set with --wled)."""

    def __init__(self, base_url: str):
        self.url = base_url.rstrip("/") + "/json/state"

    def send(self, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int], pkt: dict[str, Any]) -> bool:
        body = json.dumps({
            "on": True,
            "transition": 2,
            "seg": [{"col": [list(left_rgb), list(right_rgb)]}],
        }).encode("utf-8")
        try:
            http_call(self.url, "POST", body)
            return True
        except Exception:
            return False


class DeviceWorker:
    """Sends the newest frame to one device on its own thread, so a slow or unreachable device (a WLED name that takes
    seconds to resolve, a strip that never answers) never delays the others."""

    def __init__(self, name: str, send: Any):
        self._send = send
        self._cond = threading.Condition()
        self._frame: tuple | None = None
        self._closing = False
        self.last_ok = False
        self._thread = threading.Thread(target=self._run, name=f"dojutsu-rgb-{name}", daemon=True)
        self._thread.start()

    def post(self, *frame: Any) -> None:
        with self._cond:
            self._frame = frame
            self._cond.notify()

    def _run(self) -> None:
        while True:
            with self._cond:
                while self._frame is None and not self._closing:
                    self._cond.wait()
                if self._closing:
                    return
                frame, self._frame = self._frame, None
            try:
                self.last_ok = bool(self._send(*frame))
            except Exception:
                self.last_ok = False

    def close(self) -> None:
        with self._cond:
            self._closing = True
            self._cond.notify()
        self._thread.join(timeout=3)


# ---------------- Bridge state and HTTP server ----------------
class RGBBridgeState:
    # A frame older than the newest one by up to this much is out of order and dropped; a bigger jump back means the
    # sender's clock changed (or a bogus timestamp was sent), so the bridge resynchronises instead of freezing.
    STALE_WINDOW_MS = 5000.0
    HW_WAIT_S = 0.5   # how long a request waits for its frame to reach the hardware (for the "hw" field)

    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.brightness = clamp(args.brightness, 0.05, 1.0)
        self.backend_name = "preview"
        self.openrgb: OpenRGBBackend | None = None
        self.razer: RazerChromaBackend | None = None
        self.steelseries: SteelSeriesBackend | None = None
        self._ss_worker: DeviceWorker | None = None
        self.wled: WLEDBackend | None = WLEDBackend(args.wled) if args.wled else None
        self.packets = 0
        self.dropped_stale = 0
        self.last_eye = ""
        self.last_rgb: tuple[tuple[int, int, int], tuple[int, int, int]] = ((0, 0, 0), (0, 0, 0))
        self._last_ts = -math.inf
        self._last_reconnect = 0.0
        # The lock guards counters and the frame slot only; it is never held during device I/O
        self._lock = threading.Lock()
        self._changed = threading.Condition(self._lock)
        self._frame: tuple[tuple[int, int, int], tuple[int, int, int], dict[str, Any], str] | None = None
        self._seq = 0
        self._done_seq = 0
        self._last_hw = False
        self._closing = False
        self._auto_candidates: tuple[OpenRGBBackend, RazerChromaBackend, SteelSeriesBackend] | None = None
        self._init_backend()
        self._wled_worker = DeviceWorker("wled", self.wled.send) if self.wled else None
        self._device_names = self.openrgb.device_names() if self.openrgb else []
        self._sender = threading.Thread(target=self._send_loop, name="dojutsu-rgb-sender", daemon=True)
        self._sender.start()

    def _init_backend(self) -> None:
        b = self.args.backend
        if b in ("auto", "openrgb"):
            orgb = OpenRGBBackend(self.args.openrgb_host, self.args.openrgb_port)
            if orgb.connect():
                self.openrgb = orgb
                self.backend_name = "openrgb"
                return
            if b == "openrgb":
                self.openrgb = orgb
                self.backend_name = "openrgb (waiting)"
                return
        if b == "razer":
            # A chosen SDK is kept even if it isn't running yet; it is looked for again every few seconds
            rz = RazerChromaBackend()
            rz.connect()
            self.razer = rz
            self.backend_name = self._vendor_name()
            return
        if b == "steelseries":
            ss = SteelSeriesBackend()
            ss.connect()
            self._use_steelseries(ss)
            self.backend_name = self._vendor_name()
            return
        if b == "auto":
            self._adopt_vendors(RazerChromaBackend(), SteelSeriesBackend(), orgb)
            return
        self.backend_name = "wled" if self.wled else "preview"

    def _use_steelseries(self, ss: SteelSeriesBackend) -> None:
        """GameSense gets its own thread, so a slow or restarting GG never delays Razer, OpenRGB or the HTTP server."""
        self.steelseries = ss
        self._ss_worker = DeviceWorker("steelseries", ss.update)

    def _adopt_vendors(self, rz: RazerChromaBackend, ss: SteelSeriesBackend, orgb: OpenRGBBackend) -> bool:
        """--backend auto without OpenRGB: Razer Synapse and SteelSeries GG drive different devices, so every one that
        answers is used. If none answers (for example all of them start at logon), they are looked for again while
        frames arrive."""
        found = False
        if rz.connect():
            self.razer, found = rz, True
        if ss.connect():
            self._use_steelseries(ss)
            found = True
        if found:
            self._auto_candidates = None
            if self.steelseries is not ss:
                ss.close()   # removes a half-finished GameSense registration (metadata accepted, binding refused)
            name = self._vendor_name()
        else:
            self._auto_candidates = (orgb, rz, ss)
            name = "wled" if self.wled else "auto (waiting)"
        with self._lock:
            self.backend_name = name
        return found

    def _vendor_name(self) -> str:
        parts = []
        if self.razer:
            parts.append("razer" if self.razer.uri else "razer (waiting)")
        if self.steelseries:
            parts.append("steelseries" if self.steelseries.base else "steelseries (waiting)")
        return " + ".join(parts)

    def handle_packet(self, pkt: dict[str, Any], wait_hw: bool = True) -> dict[str, Any]:
        with self._lock:
            # Drop out-of-order stale frames arriving from concurrent HTTP threads
            raw_ts = pkt.get("ts")
            if isinstance(raw_ts, (int, float)) and not isinstance(raw_ts, bool) and math.isfinite(raw_ts) and raw_ts > 0:
                ts = float(raw_ts)
                if self._last_ts - self.STALE_WINDOW_MS <= ts < self._last_ts:
                    self.dropped_stale += 1
                    return {
                        "ok": True,
                        "stale": True,
                        "backend": self.backend_name,
                        "packets": self.packets,
                        "droppedStale": self.dropped_stale,
                    }
                self._last_ts = ts

            left_rgb, right_rgb = compute_frame_colors(pkt, self.brightness)
            self.packets += 1
            self.last_eye = printable(pkt.get("eye"))
            self.last_rgb = (left_rgb, right_rgb)
            # Hand the newest frame to the sender thread (older unsent frames are simply replaced)
            self._seq += 1
            my_seq = self._seq
            self._frame = (left_rgb, right_rgb, pkt, self.last_eye)
            self._changed.notify_all()
            # Local tools get the device result ("hw"); browsers only learn "accepted", so they never wait for devices
            deadline = time.monotonic() + (self.HW_WAIT_S if wait_hw else 0.0)
            while self._done_seq < my_seq and not self._closing:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self._changed.wait(left)

            return {
                "ok": True,
                "stale": False,
                "backend": self.backend_name,
                "hw": self._last_hw,
                "left": list(left_rgb),
                "right": list(right_rgb),
                "packets": self.packets,
                "droppedStale": self.dropped_stale,
            }

    def _send_loop(self) -> None:
        while True:
            with self._lock:
                while self._frame is None and not self._closing:
                    self._changed.wait()
                if self._closing:
                    return
                left_rgb, right_rgb, pkt, eye = self._frame
                self._frame = None
                seq = self._seq
            try:
                hw = self._deliver(left_rgb, right_rgb, pkt, eye, seq)
            except Exception:
                hw = False
            with self._lock:
                self._last_hw = hw
                self._done_seq = seq
                self._changed.notify_all()

    def _deliver(self, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int], pkt: dict[str, Any],
                 eye: str, seq: int) -> bool:
        """Device I/O and reconnects (sender thread only)."""
        sent_hw = False
        if self._auto_candidates and time.monotonic() - self._last_reconnect > 4.0:
            self._last_reconnect = time.monotonic()
            orgb, rz, ss = self._auto_candidates
            if orgb.connect():
                self.openrgb, self._auto_candidates = orgb, None
                with self._lock:
                    self.backend_name = "openrgb"
            else:
                self._adopt_vendors(rz, ss, orgb)
        if self.openrgb:
            if not self.openrgb.sock and time.monotonic() - self._last_reconnect > 4.0:
                self._last_reconnect = time.monotonic()
                if self.openrgb.connect():
                    with self._lock:
                        self.backend_name = "openrgb"
            if self.openrgb.sock:
                sent_hw = self.openrgb.send(left_rgb, right_rgb, pkt)
            names = self.openrgb.device_names()
            with self._lock:
                self._device_names = names
                if not self.openrgb.sock:
                    self.backend_name = "openrgb (waiting)"
        else:
            if self.razer:
                if not self.razer.uri and time.monotonic() - self._last_reconnect > 4.0:
                    self._last_reconnect = time.monotonic()
                    self.razer.connect()
                if self.razer.uri:
                    sent_hw = self.razer.send(left_rgb, right_rgb, pkt)
            if self._ss_worker:
                # Reconnects and GameSense requests run on the SteelSeries thread; "hw" is its last result
                self._ss_worker.post(left_rgb, right_rgb, pkt)
                sent_hw = self._ss_worker.last_ok or sent_hw
            if self.razer or self.steelseries:
                name = self._vendor_name()
                with self._lock:
                    self.backend_name = name

        if self._wled_worker:
            self._wled_worker.post(left_rgb, right_rgb, pkt)
            sent_hw = self._wled_worker.last_ok or sent_hw

        if (self.args.preview or self.backend_name in ("preview", "auto (waiting)")) and not self.args.quiet:
            lr, lg, lb = left_rgb
            rr, rg, rb = right_rgb
            lbar = f"\x1b[48;2;{lr};{lg};{lb}m      \x1b[0m"
            rbar = f"\x1b[48;2;{rr};{rg};{rb}m      \x1b[0m"
            try:
                sys.stdout.write(f"\r[DOJUTSU RGB] L:{lbar} R:{rbar} | {eye:<18} | #{seq:<5}")
                sys.stdout.flush()
            except (OSError, ValueError):
                pass
        return sent_hw

    def health(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "backend": self.backend_name,
                "devices": list(self._device_names),
                "packets": self.packets,
                "droppedStale": self.dropped_stale,
                "lastEye": self.last_eye,
                "left": list(self.last_rgb[0]),
                "right": list(self.last_rgb[1]),
            }

    def close(self) -> None:
        with self._lock:
            self._closing = True
            self._changed.notify_all()
        self._sender.join(timeout=20)
        if self._wled_worker:
            self._wled_worker.close()
        if self._ss_worker:
            self._ss_worker.close()
        if self.openrgb:
            self.openrgb.close()
        if self.razer:
            self.razer.close()
        if self.steelseries:
            self.steelseries.close()
        if self._auto_candidates:
            for candidate in self._auto_candidates:
                candidate.close()   # a half-finished GameSense registration is removed as well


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


def make_handler(state: RGBBridgeState, allowed_origins: frozenset[str] = frozenset(), allow_null: bool = True):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 5   # seconds a client may take to send its request (idle / half-sent connections are closed)

        def log_message(self, fmt: str, *args) -> None:
            pass

        def _cors_origin(self) -> str | None:
            origin = self.headers.get("Origin")
            if origin is None or not is_allowed_origin(origin, allowed_origins, allow_null):
                return None
            return origin.strip().lower().rstrip("/")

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
                # Browsers only need "accepted"; details (backend, colors, counters) are for local tools without an Origin
                if self.headers.get("Origin") is not None:
                    res = {"ok": bool(res.get("ok")), "stale": bool(res.get("stale"))}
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

    enable_ansi_console()
    state = RGBBridgeState(args)
    try:
        httpd = ReusableTCPServer(("127.0.0.1", args.port), make_handler(state, extra, allow_null=not args.strict_origin))
    except OSError as exc:
        state.close()
        in_use = exc.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 10048)) or getattr(exc, "winerror", 0) in (10048, 10013)
        msg = (f"Port {args.port} is already in use (is another RGB bridge running?). Close it or use --port <n> "
               f"and set rgbBridgeUrl to http://127.0.0.1:<n>/rgb in config.json.") if in_use else f"Cannot listen on 127.0.0.1:{args.port}: {exc}"
        print(f"[DOJUTSU RGB] {msg}", file=sys.stderr)
        return 2
    close_hook = on_console_close(state.close)   # kept referenced while the server runs

    if not args.quiet:
        devs = len(state.openrgb.devices) if (state.openrgb and state.openrgb.sock) else 0
        print(f"=== Dojutsu RGB Bridge listening on http://127.0.0.1:{args.port}/rgb ===")
        print(f"  Backend : {state.backend_name}" + (f" ({devs} OpenRGB device(s))" if devs else ""))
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
