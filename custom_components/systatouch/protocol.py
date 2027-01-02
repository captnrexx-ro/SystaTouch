"""Small read-only S-Touch display client for the Paradigma Compact C.

Adapted from SystaPi 3.1 DeviceTouchSearch, FakeSTouch, STouchProtocol and
FakeSTouchDisplay (https://github.com/beep-projects/SystaPi).
Copyright (c) 2025, The beep-projects contributors
this file originated from https://github.com/beep-projects
Do not remove the lines above.
SPDX-License-Identifier: GPL-3.0-or-later
"""

import asyncio
import re
import socket
import struct
from dataclasses import dataclass, field
from ipaddress import IPv4Address
from time import monotonic

from .pages import ROUTE, action, read_value
from .trace import Trace


class DisplayError(Exception):
    """No trustworthy reading from this display."""


class UnsupportedController(DisplayError):
    """Keep only fixed model labels and strictly formatted discovery versions."""

    def __init__(self, label, versions):
        known = label.removesuffix(b"\0") in (
            b"SystaComfort-II",
            b"SystaComfort-II0",
            b"SystaComfort II",
            b"SystaComfort II0",
            b"SystaComfortII",
            b"SystaComfortII0",
        )
        self.step = "systacomfort_ii" if known else "unknown_controller"
        self.report = {
            "controller": "SystaComfort II" if known else "unknown",
            "discovery_versions": [
                v.decode("ascii")
                if re.fullmatch(rb"V[0-9]{1,2}\.[0-9]{1,2}", v)
                else None
                for v in versions
            ],
        }
        super().__init__(self.step)


class NavigationTimeout(DisplayError):
    """A display page did not arrive in time."""


class Busy(DisplayError):
    """Another S-Touch client owns the display."""


def local_ip(host: str) -> str:
    ip = IPv4Address(host)
    if (
        not ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_unspecified
        or ip.is_multicast
    ):
        raise ValueError("Expected private IPv4 address")
    return str(ip)


async def _discover(host):
    """Use DeviceTouch only on the configured controller. Never log credentials."""
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setblocking(False)
        sock.connect((local_ip(host), 8001))

        async def query(command, *, binary=False):
            await loop.sock_sendall(sock, command)
            async with asyncio.timeout(3):
                raw = await loop.sock_recv(sock, 2048)
                # The last field is binary. Never strip, decode or re-encode it (#29).
                reply = raw.split(b" ", 2) if binary else raw.strip(b"\0 \r\n").split()
            if len(reply) < 3:
                raise DisplayError("Invalid discovery response")
            return reply

        info = await query(b"0 1 A")
        if len(info) < 11 or info[2] != host.encode():
            raise DisplayError("Invalid discovery response")
        mac = info[-1]
        if not re.fullmatch(rb"[A-Fa-f0-9:-]{12,17}", mac):
            raise DisplayError("Invalid device identity")
        label = b" ".join(info[5:-5]).removesuffix(b"\x000")
        if label != b"Compact C":
            if (
                not label
                or info[1] != b"1"
                or not re.fullmatch(
                    rb"(?:[a-fA-F0-9]{12}|[a-fA-F0-9]{2}(?:[:-][a-fA-F0-9]{2}){5})", mac
                )
            ):
                raise DisplayError("Invalid discovery response")
            raise UnsupportedController(label, info[-3:-1])
        port = (await query(mac + b" 6 A R DISP Port"))[2]
        if not port.isdigit() or not 1024 <= int(port) <= 65535:
            raise DisplayError("S-Touch unavailable")
        token = (await query(mac + b" 6 R UDP Pass", binary=True))[2]
        if len(token) < 4:
            raise DisplayError("Missing session data")
        return int(port), token[:4], mac.decode().lower()


# Length in bytes of each display command's arguments.
_SIZE = dict(
    enumerate((0, 0, 1, 1, 2, 2, 1, 0, 4, 4, 8, 6, 10, 6, 6, 4, 1, -1, -1, 3, -1, 0, 2))
)
_SIZE.update({128: 1, 129: 2, 130: 1, 144: 9, 145: 1, 146: 4})
_NO_TOUCH = (255, -1, -1)
_OPEN = b"\x08\x00\x00\x00\x00\x01"
_CLOSE = _OPEN + bytes(4)


@dataclass
class CommandSequence:
    """Session-local equivalent of FakeSTouch.isCommandEnabled and syncnow."""

    enabled: bool = False
    expected: int = 0
    current: int = 0

    def accept(self, op, arg, trace):
        expected, received = self.expected, self.current
        accepted = True
        if op == 247:
            self.enabled = bool(arg[0] & 1)
            if self.enabled:
                self.expected = 0
        elif op == 22:
            self.expected = self.current = int.from_bytes(arg, "little") + 1
        elif self.enabled and op < 240:
            accepted = received == expected
            if accepted:
                self.expected += 1
            self.current += 1
        if trace:
            trace.command(op, arg, expected, received, accepted)
        return accepted


# Verified overview tile and last page per read-only startup section.
SECTIONS = {"boiler": (0, 2), "heating": (5, 15), "water": (18, 32), "system": (35, 47)}
# The optional fault-only read must never become a fifth startup session.
READ_RANGES = {
    **SECTIONS,
    "faults": (
        SECTIONS["system"][0],
        next(i for i, page in enumerate(ROUTE) if "boiler_fault" in page.values),
    ),
}
SECTION_KEYS = {
    name: frozenset(k for page in ROUTE[first : last + 1] for k in page.values)
    for name, (first, last) in SECTIONS.items()
}
SECTION_KEYS["boiler"] |= {"pressure", "flow_temp", "return_temp", "boiler_status"}


@dataclass
class Screen:
    sequence: CommandSequence = field(default_factory=CommandSequence)
    buttons: dict = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    stage: str = "home"
    ready: float = 0
    deadline: float = 0
    candidate: float | None = None
    since: float = 0
    reading: float | None = None
    xy: tuple = (0, 0)
    checksum: bytes = bytes.fromhex("567241b5")

    page_delay: float = 0.85
    page_timeout: float = 5
    boiler_only: bool = False
    section: str | None = None
    extended: bool = False
    data: dict = field(default_factory=dict)
    step: int = 0
    trace: Trace | None = None

    def _collect(self, now):
        page = ROUTE[self.step]
        if now < self.ready or not page.matches(self.labels):
            return _NO_TOUCH
        if self.step and ROUTE[self.step - 1].button == 21 and 19 not in self.buttons:
            return _NO_TOUCH
        touch = action(page, self.buttons)
        if page.button is not None and touch is None:
            return _NO_TOUCH
        if self.trace:
            self.trace.step(self, now)
        for key, pos in page.values.items():
            if key == "water_target_temp" and page.water_blocked(self.labels):
                self.data[key] = None  # Explicitly no active target.
                continue
            value = read_value(key, self.labels.get(pos))
            if value is not None:
                self.data[key] = value
            else:
                self.data.setdefault("missing", []).append(key)
                if self.trace:
                    self.trace.report["steps"][-1].setdefault("missing", []).append(key)
        if (
            touch is None
            or (self.section and self.step == READ_RANGES[self.section][1])
            or (self.boiler_only and page.name == "counters")
        ):
            self.data["complete"] = not self.data.get("missing")
            self.reading = self.data.get("pressure", 0)
            return _NO_TOUCH
        if page.button != 21:
            self.labels.clear()
            self.buttons.clear()
        self.step += 1
        self.ready = now + self.page_delay
        self.deadline = now + self.page_timeout
        return touch

    def _navigate(self, now):
        labels = self.labels.values()
        if self.deadline and now > self.deadline:
            if self.stage == "route":
                if self.trace:
                    self.trace.failure(self, "page_timeout", now)
                self.data["incomplete_page"] = ROUTE[self.step].name
                self.reading = self.data.get("pressure", 0)
                return _NO_TOUCH
            raise NavigationTimeout("Navigation timed out")
        if self.stage == "route":
            return self._collect(now)
        if now < self.ready:
            return _NO_TOUCH
        if self.stage == "home":
            if self.buttons.get(30) == (0, 0, 319, 239) and any(
                re.fullmatch(r"\d{1,2}:\d{2}", t) for t in labels
            ):
                if self.trace:
                    self.trace.step(self, now)
                self.stage = "menu"
                self.deadline = now + 18
                self.ready = now + 1.0
                self.labels.clear()
                self.buttons.clear()
                return 30, 150, 145
        elif self.stage == "menu":
            if self.section and self.section != "boiler":
                self.step = READ_RANGES[self.section][0]
                self.stage = "route"
                self.deadline = now + self.page_timeout
                return self._collect(now)
            if {33, 35, 37} <= self.buttons.keys() and "Kessel" in labels:
                x, y, right, bottom = self.buttons[37]
                if not (
                    80 <= x < 120 < right <= 170 and 110 <= y < 170 < bottom <= 239
                ):
                    raise DisplayError("Unexpected boiler button")
                if self.trace:
                    self.trace.step(self, now)
                self.stage = "boiler"
                self.labels.clear()
                self.buttons.clear()
                return 37, 120, 170
        elif {17, 18} <= self.buttons.keys() and {"Kessel", "Status"} <= set(labels):
            values = [t for t in labels if t.endswith("bar")]
            if len(values) == 1 and re.fullmatch(r"[0-9][,.][0-9] bar", values[0]):
                val = float(values[0].split()[0].replace(",", "."))
                if val != self.candidate:
                    self.candidate, self.since = val, now
                elif now - self.since >= 2:
                    self.data = {"pressure": val}
                    for key, pos in (
                        ("flow_temp", (75, 76)),
                        ("return_temp", (75, 163)),
                        ("boiler_status", (240, 101)),
                    ):
                        value = read_value(key, self.labels.get(pos))
                        if value is not None:
                            self.data[key] = value
                        else:
                            self.data.setdefault("missing", []).append(key)
                    if not self.extended:
                        self.reading = val
                    else:
                        if self.trace:
                            self.trace.step(self, now)
                        self.stage = "route"
                        self.deadline = now + self.page_timeout
                        return self._collect(now)
            else:
                self.candidate = None
        return _NO_TOUCH

    # Only the on-demand week view needs graphical display commands.
    rectangle = None

    def reply(self, packet, now):
        if len(packet) < 5 or packet[0] not in (1, 9):
            raise DisplayError("Invalid display frame")
        header, data = packet[:5], packet[5:]
        # Resource commands concern the virtual display only. Do not retain fonts.
        self.sequence.current = struct.unpack_from("<H", header, 1)[0]
        pos = count = ignored = 0
        while pos < len(data):
            op = data[pos]
            if self.trace:
                self.trace.op, self.trace.offset = op, pos + 5
            pos += 1
            if op == 240:
                return header + struct.pack("<BBHBHB", op, 1, 22, 1, 20, 2)
            if op == 243:
                return (
                    header
                    + bytes.fromhex("f3 0000 03 03 04 0e ffffffff f8000000")
                    + self.checksum
                )
            if op in (244, 245, 246):
                if op == 246 and len(data) - pos >= 4:
                    self.checksum = data[pos : pos + 4]
                return header + bytes([op, 0])
            if op == 247 and len(data) - pos >= 4:
                self.sequence.accept(op, data[pos : pos + 4], self.trace)
                return header + b"\xf7\0" + data[pos : pos + 4]
            if op not in _SIZE:
                raise DisplayError(f"Unknown display command {op}")
            size = _SIZE[op]
            if size < 0:
                start = pos + {17: 0, 18: 4, 20: 2}[op]
                end = data.find(b"\0", start)
                if end < 0:
                    raise DisplayError("Incomplete label")
                size = end + 1 - pos
            if pos + size > len(data):
                raise DisplayError("Truncated display command")
            arg = data[pos : pos + size]
            pos += size
            count += 1
            if not self.sequence.accept(op, arg, self.trace):
                ignored += 1
                continue
            if op == 10 and self.rectangle is not None:
                self.rectangle(*struct.unpack("<4H", arg))
            if op == 144:
                button, *bounds = struct.unpack("<B4H", arg)
                self.buttons[button] = tuple(bounds)
            elif op == 145:
                if arg[0] == 255:
                    self.buttons.clear()
                    self.labels.clear()
                    self.candidate = None
                else:
                    self.buttons.pop(arg[0], None)
            elif op in (15, 18):
                self.xy = struct.unpack_from("<HH", arg)
            if op in (17, 18):
                self.labels[self.xy] = (
                    arg[4 if op == 18 else 0 : -1].decode("cp1252", "replace").strip()
                )
        if packet[0] == 1 and count > 254:
            raise DisplayError("Invalid command count")
        if self.trace:
            self.trace.op = None
        # No synthetic touch while recovering from out-of-order commands.
        # Still enforce page deadlines, even on a stream of duplicates.
        expired = self.deadline and now > self.deadline
        touch = self._navigate(now) if not ignored or expired else _NO_TOUCH
        return (
            header
            + b"\0"
            + count.to_bytes(2 if packet[0] == 9 else 1, "little")
            + struct.pack("<BhhHHH", *touch, 0, 8191, ignored)
        )


async def read_snapshot(
    host: str,
    expected: str | None = None,
    *,
    extended=True,
    boiler_only=False,
    section=None,
    page_delay=0.85,
    page_timeout=5,
    report=None,
) -> dict:
    """Read the boiler and optional additional pages. Never disconnect someone else's session."""
    trace = Trace(report) if report is not None else None
    screen = Screen(
        extended=extended,
        boiler_only=boiler_only,
        section=section,
        page_delay=page_delay,
        page_timeout=page_timeout,
        trace=trace,
    )
    try:
        return await _session(host, expected, screen)
    except (DisplayError, TimeoutError, OSError) as exc:
        if trace and "reason" not in report:
            trace.failure(None, _reason(exc, report["phase"]), monotonic())
        raise


def _reason(exc, phase):
    if isinstance(exc, TimeoutError):
        return phase + "_timeout"
    if isinstance(exc, OSError):
        return f"{phase}_os_error_{exc.errno}"
    return str(exc)


async def _session(host, expected, screen):
    trace = screen.trace
    loop = asyncio.get_running_loop()
    port, token, device = await _discover(host)
    if expected and device != expected:
        raise DisplayError("Controller changed")
    if trace:
        trace.report["phase"] = "open"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setblocking(False)
        sock.connect((host, port))
        await loop.sock_sendall(sock, _OPEN + token)
        async with asyncio.timeout(4):
            answer = await loop.sock_recv(sock, 1024)
        if len(answer) != 7 or answer[5] != 1:
            raise DisplayError("Unexpected session response")
        if answer[6] == 254:
            raise Busy("Display busy")
        if answer[6] != 1:
            raise DisplayError("Session refused")
        limit = (
            max(155, 50 + len(ROUTE) * (screen.page_delay + 1))
            if screen.extended
            else 85
        )
        limit += getattr(screen, "additional_timeout", 0)
        session = asyncio.timeout(limit)
        phase = "receive"
        try:
            if trace:
                trace.started = monotonic()
            async with session:
                while screen.reading is None:
                    phase = "receive"
                    async with asyncio.timeout(max(8, screen.page_timeout)):
                        frame = await loop.sock_recv(sock, 65535)
                    now = monotonic()
                    if trace:
                        trace.frame(frame, now)
                        trace.report["phase"] = "display"
                    phase = "parse"
                    reply = screen.reply(frame, now)
                    if hasattr(screen, "before_send"):
                        await screen.before_send()
                    phase = "send"
                    await loop.sock_sendall(sock, reply)
                    if trace:
                        trace.report["replies"] += 1
                        trace.report["max_response_ms"] = max(
                            trace.report.get("max_response_ms", 0),
                            round((monotonic() - now) * 1000, 2),
                        )
            if trace and screen.data.get("missing"):
                trace.report["missing"] = screen.data["missing"]
                trace.report.setdefault("reason", "missing_values")
            return screen.data
        except (DisplayError, TimeoutError, OSError) as exc:
            if trace:
                trace.report["phase"] = phase
                trace.failure(
                    screen,
                    "session_timeout" if session.expired() else _reason(exc, phase),
                    monotonic(),
                )
            if "pressure" not in screen.data:
                raise
            screen.data["incomplete_page"] = ROUTE[screen.step].name
            return screen.data
        finally:
            try:
                sock.send(_CLOSE)
            except OSError:
                # The peer may already have closed a failed session.
                pass


async def identify(host: str) -> str:
    """Identify a configured controller without taking the display."""
    _, _, identity = await _discover(host)
    return identity


async def read_pressure(host: str, expected: str | None = None) -> float:
    return (await read_snapshot(host, expected, extended=False))["pressure"]
