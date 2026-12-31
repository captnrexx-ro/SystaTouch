"""Offline display and connection tests. No network required."""

import struct
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from reader import protocol as p
from reader.pages import BOUNDS, ROUTE, read_value


def button(key, bounds=(0, 0, 319, 239)):
    return struct.pack("<BB4H", 144, key, *bounds)


def label(s, y=0):
    return struct.pack("<BHH", 18, 0, y) + s.encode("cp1252") + b"\x00"


def send(screen, data=b"", at=0):
    return screen.reply(b"\x01" + bytes(4) + data, at)[7]


HOME = button(30) + label("05:55")
MENU = button(33) + button(35) + button(37, (86, 137, 156, 206)) + label("Kessel")
BOILER = button(17) + button(18) + label("Kessel") + label("Status", 1)


class Navigation(unittest.TestCase):
    def test_hot_water_blocked_without_target(self):
        page = ROUTE[19]
        labels = {**page.labels, (20, 87): "Warmwassererwärmung gesperrt", (300, 52): "50 °C"}
        self.assertTrue(page.matches(labels))
        self.assertFalse(page.matches({**labels, (300, 86): "55 °C"}))
        self.assertFalse(page.matches({**labels, (20, 87): "unbekannt"}))
        self.assertFalse(page.matches({**labels, (15, 28): "Heizkreis"}))
        s = p.Screen(step=19, labels=labels, buttons={17: BOUNDS[17]})
        s._collect(1)
        self.assertEqual(s.data["water_temp"], 50)
        self.assertIsNone(s.data["water_target_temp"])
        self.assertNotIn("missing", s.data)

    def test_only_two_navigation_actions(self):
        s = p.Screen()
        self.assertEqual(send(s, HOME), 30)
        self.assertEqual(send(s, MENU, 0.2), 255)
        self.assertEqual(send(s, at=1.1), 37)
        self.assertEqual(send(s, BOILER + label("0,5 bar", 2), 2), 255)
        self.assertIsNone(s.reading)
        self.assertEqual(send(s, at=4), 255)
        self.assertEqual(s.reading, 0.5)

    def test_wrong_screen_or_button(self):
        s = p.Screen()
        self.assertEqual(send(s, button(30) + label("Kessel")), 255)
        self.assertEqual(send(s, HOME), 30)
        with self.assertRaises(p.DisplayError):
            send(s, MENU + button(37, (0, 0, 10, 10)), 2)

    def test_ignore_unconfirmed_or_ambiguous_values(self):
        for extra in (
            label("--,- bar", 2),
            label("1,1 bar", 2) + label("2.0 bar", 3),
            label("21,0 °C", 2),
        ):
            s = p.Screen(stage="boiler")
            send(s, BOILER + extra)
            send(s, at=4)
            self.assertIsNone(s.reading)
        s = p.Screen(stage="boiler")
        send(s, BOILER + label("0.5 bar", 2))
        send(s, label("0.6 bar", 2), 2)
        self.assertIsNone(s.reading)
        send(s, at=4)
        self.assertEqual(s.reading, 0.6)

    def test_malformed_commands(self):
        for frame in [b"\x90", b"\x12abc", b"\x11xx", b"\xff"]:
            with self.assertRaises(p.DisplayError):
                send(p.Screen(), frame)

    def test_target(self):
        for host in ("127.0.0.1", "0.0.0.0", "8.8.8.8", "224.0.0.1", "hostname"):
            with self.assertRaises(ValueError):
                p.local_ip(host)


class Session(unittest.IsolatedAsyncioTestCase):
    async def test_busy_or_aborted(self):
        for status, expected in [(254, p.Busy), (1, p.DisplayError)]:
            sock = MagicMock()
            loop = MagicMock()
            loop.sock_sendall = AsyncMock()
            loop.sock_recv = AsyncMock(side_effect=[p._OPEN + bytes([status]), b"bad"])
            with (
                patch.object(
                    p, "_discover", AsyncMock(return_value=(1234, b"abcd", "identity"))
                ),
                patch.object(p.socket, "socket", return_value=sock),
                patch.object(p.asyncio, "get_running_loop", return_value=loop),
                self.assertRaises(expected),
            ):
                await p.read_pressure("192.168.1.1")
            channel = sock.__enter__.return_value
            if status == 254:
                channel.send.assert_not_called()
            else:
                channel.send.assert_called_once_with(p._CLOSE)


class Pages(unittest.TestCase):
    def test_optional_schedule_labels_are_strict(self):
        for k in ("water_follows_heating", "circulation_follows_water"):
            for raw in ("Ja", "Nein"):
                self.assertEqual(read_value(k, raw), raw)
            for raw in ("", None, "Standard", "ja", "1"):
                self.assertIsNone(read_value(k, raw))

    def test_program_navigation_never_uses_program_or_reset_controls(self):
        for n in range(27, 33):
            page = ROUTE[n]
            screen = p.Screen(stage="route", step=n, deadline=9, data={"pressure": 1.5})
            screen.labels = page.labels.copy()
            screen.buttons = {6: BOUNDS[17], 7: (0, 35, 319, 184), 23: BOUNDS[17]}
            self.assertEqual(screen._navigate(1), p._NO_TOUCH)
            screen.buttons.update(BOUNDS)
            screen.labels[20, 77] = "unexpected"
            self.assertEqual(screen._navigate(2), p._NO_TOUCH)
            screen.labels.update(page.labels)
            screen.labels[300, 134] = "Nein"
            self.assertEqual(screen._navigate(3)[0], 1 if n == 32 else 5)

    def test_paginated_read_no_edit_keys(self):
        s = p.Screen(stage="route", data={"pressure": 0.5})
        for i, page in enumerate(ROUTE):
            self.assertEqual(s.step, i)
            s.labels.update(page.labels)
            s.buttons.update(BOUNDS)
            s.buttons[19] = (102, 210, 143, 237)
            for key, xy in page.values.items():
                s.labels[xy] = {
                    "starts": "32486",
                    "hours": "23280 h",
                    "water_follows_heating": "Nein",
                    "circulation_follows_water": "Ja",
                }.get(key, "-2,8 °C" if key.endswith("_temp") else "Automatik")
            key, _x, y = s._navigate(10 + i)
            self.assertIn(key, {1, 5, 9, 17, 21, 22, 32, 33, 35, 255})
            if key == 21:
                self.assertIn(y, {82, 117, 152})
        self.assertTrue(s.data["complete"])
        self.assertEqual(s.data["starts"], 32486)
        self.assertEqual(s.data["hours"], 23280)
        self.assertEqual(s.data["outdoor_temp"], -2.8)
        self.assertEqual(s.reading, 0.5)

    def test_boiler_stops_after_counters(self):
        s = p.Screen(stage="route", data={"pressure": 0.5}, boiler_only=True)
        for i, page in enumerate(ROUTE[:3]):
            s.labels.update(page.labels)
            s.buttons.update(BOUNDS)
            s.labels.update({(300, 76): "23280 h", (300, 130): "32486"})
            key, _, _ = s._navigate(10 + i)
            self.assertEqual(key, (17, 22, 255)[i])
        self.assertEqual(s.reading, 0.5)
        self.assertEqual(
            s.data, {"pressure": 0.5, "starts": 32486, "hours": 23280, "complete": True}
        )

    def test_partial_when_layout_changes(self):
        s = p.Screen(stage="route", deadline=5, data={"pressure": 0.5})
        s.labels = {(15, 28): "Warmwasser", (235, 77): "Status"}
        s.buttons = {17: BOUNDS[17]}
        self.assertEqual(s._navigate(1), p._NO_TOUCH)
        self.assertEqual(s._navigate(6), p._NO_TOUCH)
        self.assertEqual(s.reading, 0.5)
        self.assertNotIn("hours", s.data)
        self.assertIn("incomplete_page", s.data)

    def test_unknown_values_are_not_zero(self):
        for raw in ("--,- °C", "00 h", "999 °F", None):
            self.assertIsNone(read_value("normal_temp", raw))
        self.assertEqual(read_value("flow_temp", "0,0 °C"), 0.0)

    def test_unrecognized_second_circuit_not_assigned_to_first(self):
        # #35: only the verified Compact C view is supported.
        s = p.Screen(stage="route", step=6, data={"pressure": 0.5}, deadline=10)
        s.labels = {**ROUTE[6].labels, (15, 28): "Heizkreis 2", (300, 86): "25,0 °C"}
        s.buttons = BOUNDS.copy()
        self.assertEqual(s._navigate(2), p._NO_TOUCH)
        self.assertNotIn("room_target_temp", s.data)

    def test_missing_display_after_discovery(self):
        # #23: discovery and clock packets alone are not readings.
        s = p.Screen()
        send(s, HOME)
        with self.assertRaises(p.DisplayError):
            send(s, at=20)
        self.assertIsNone(s.reading)


class Network(unittest.IsolatedAsyncioTestCase):
    async def test_token_encoding(self):
        # #29: preserve non-ASCII data and embedded spaces byte for byte.
        loop = MagicMock()
        loop.sock_sendall = AsyncMock()
        loop.sock_recv = AsyncMock(
            side_effect=[
                b"SC2 1 192.168.1.1 mask gateway Compact C\x000 0809720001 0 V0.34 V1.00 0123456789AB",
                b"a b 3477",
                b"a b \xf8 \x81\x80",
                p._OPEN + b"\x00",
            ]
        )
        with (
            patch.object(p.socket, "socket"),
            patch.object(p.asyncio, "get_running_loop", return_value=loop),
            self.assertRaises(p.DisplayError),
        ):
            await p.read_snapshot("192.168.1.1")
        self.assertEqual(
            loop.sock_sendall.call_args.args[1], p._OPEN + b"\xf8 \x81\x80"
        )
        self.assertEqual(loop.sock_sendall.call_count, 4)

    async def test_wrong_device(self):
        with (
            patch.object(
                p, "_discover", AsyncMock(return_value=(1234, b"abcd", "new"))
            ),
            patch.object(p.socket, "socket") as sock,
            self.assertRaises(p.DisplayError),
        ):
            await p.read_snapshot("192.168.1.1", "previous")
        sock.assert_not_called()

    async def test_cancel_during_read_releases_own_session(self):
        loop = MagicMock()
        loop.sock_sendall = AsyncMock()
        loop.sock_recv = AsyncMock(
            side_effect=[p._OPEN + b"\x01", p.asyncio.CancelledError()]
        )
        with (
            patch.object(p, "_discover", AsyncMock(return_value=(1234, b"abcd", "id"))),
            patch.object(p.socket, "socket") as sock,
            patch.object(p.asyncio, "get_running_loop", return_value=loop),
            self.assertRaises(p.asyncio.CancelledError),
        ):
            await p.read_snapshot("192.168.1.1")
        sock.return_value.__enter__.return_value.send.assert_called_once_with(p._CLOSE)


class Diagnostics(unittest.IsolatedAsyncioTestCase):
    def test_incomplete_menu_and_redaction(self):
        report = {}
        trace = p.Trace(report)
        trace.started = 1
        report["phase"] = "display"
        s = p.Screen(
            stage="route", step=23, trace=trace, deadline=6, data={"pressure": 0.5}
        )
        s.labels = {
            (15, 28): "Warmwasser",
            (1, 2): "192.168.1.10",
            (4, 3): "sensitive",
        }
        s.buttons = {22: (0, 0, 1, 1)}
        trace.frame(b"12345", 4)
        self.assertEqual(s._navigate(6.5), p._NO_TOUCH)
        self.assertEqual(report["reason"], "page_timeout")
        self.assertEqual(report["steps"][-1]["step"], 24)
        self.assertEqual(report["since_packet_ms"], 2500)
        self.assertEqual(report["missing_buttons"], [19, 21])
        self.assertEqual(report["wrong_bounds"], [22])
        self.assertNotIn("192.168", str(report))
        self.assertNotIn("sensitive", str(report))

    def test_no_change_to_replies(self):
        report = {}
        trace = p.Trace(report)
        s = p.Screen(trace=trace)
        control = p.Screen()
        for i, raw in enumerate(
            [b"\xf7\1\0\0\0", b"\x16\x08\0", b"\x91\xff", b"\x91\xff"]
        ):
            frame = b"\1" + bytes(4) + raw
            trace.frame(frame, i)
            self.assertEqual(s.reply(frame, i), control.reply(frame, i))
        self.assertTrue(report["sequence_mode"])
        self.assertEqual(report["sync"], 1)
        self.assertEqual(report["clear_all"], 0)
        self.assertEqual(report["repeats"], 1)
        self.assertEqual(report["sequence_mismatches"], 2)

    async def test_error_after_pressure(self):
        for raw, reason in [
            (b"\1" + bytes(4) + b"\xff", "Unknown display command 255"),
            (TimeoutError(), "receive_timeout"),
            (b"\1" + bytes(4) + b"\x90", "Truncated display command"),
        ]:
            report = {}
            loop = MagicMock()
            loop.sock_sendall = AsyncMock()
            loop.sock_recv = AsyncMock(side_effect=[p._OPEN + b"\1", raw])
            screen = p.Screen(
                trace=p.Trace(report), stage="route", data={"pressure": 0.5}
            )
            with (
                patch.object(
                    p, "_discover", AsyncMock(return_value=(1234, b"abcd", "id"))
                ),
                patch.object(p.socket, "socket"),
                patch.object(p.asyncio, "get_running_loop", return_value=loop),
            ):
                values = await p._session("192.168.1.1", None, screen)
            self.assertEqual(values["pressure"], 0.5)
            self.assertEqual(report["reason"], reason)
            self.assertNotIn("abcd", str(report))
            if isinstance(raw, bytes):
                self.assertEqual(report["opcode"], raw[-1])


class CommandOrder(unittest.TestCase):
    def setUp(self):
        self.screen = p.Screen()
        self.frame(0, b"\xf7\1\0\0\0")

    def frame(self, number, body, kind=1, now=1):
        header = struct.pack("<BHH", kind, number, 42)
        response = self.screen.reply(header + body, now)
        self.assertEqual(response[:5], header)
        return response

    def test_partial_overlap_and_ack(self):
        self.frame(0, label("first"))
        reply = self.frame(0, label("old") + label("next", 1), 9)
        self.assertEqual(self.screen.labels, {(0, 0): "first", (0, 1): "next"})
        self.assertEqual(
            reply[5:], struct.pack("<BHBhhHHH", 0, 2, 255, -1, -1, 0, 8191, 1)
        )
        self.assertEqual(self.screen.sequence.expected, 2)

    def test_gap_and_sync_in_same_packet(self):
        reply = self.frame(17, label("skip") + b"\x16\x30\x01" + label("keep", 2))
        self.assertEqual(self.screen.labels, {(0, 2): "keep"})
        self.assertEqual(self.screen.sequence.expected, 306)
        self.assertEqual(reply[6], 3)
        self.assertEqual(reply[-2:], b"\1\0")
        self.frame(306, label("valid"))
        self.assertEqual(self.screen.labels[0, 0], "valid")

    def test_duplicate_after_touch_cannot_replay(self):
        self.assertEqual(self.frame(0, HOME)[7], 30)
        reply = self.frame(0, HOME, now=3)
        self.assertEqual(reply[7], 255)
        self.assertEqual(reply[-2:], b"\2\0")
        self.assertEqual(self.screen.labels, {})
        self.assertEqual(self.screen.buttons, {})
        self.assertEqual(self.frame(2, MENU, now=4)[7], 37)

    def test_clear_all_only_when_accepted(self):
        self.frame(0, button(1) + label("Kessel"))
        self.frame(0, b"\x91\xff")
        self.assertIn(1, self.screen.buttons)
        self.assertTrue(self.screen.labels)
        self.frame(2, b"\x91\xff")
        self.assertFalse(self.screen.buttons or self.screen.labels)
        self.frame(3, button(1) + button(5) + b"\x91\1")
        self.assertEqual(set(self.screen.buttons), {5})

    def test_config_reset_and_disabled_mode(self):
        self.frame(0, label("old"))
        self.frame(244, b"\xf7\0\0\0\0")
        self.frame(42, label("disabled"))
        self.assertEqual(self.screen.labels[0, 0], "disabled")
        self.frame(22, b"\xf7\1\0\0\0")
        self.frame(0, label("reset"))
        self.assertEqual(self.screen.labels[0, 0], "reset")

    def test_duplicate_stream_still_times_out(self):
        self.screen.stage = "route"
        self.screen.step = 33
        self.screen.deadline = 5
        self.screen.data = {"pressure": 1.9}
        self.assertEqual(self.frame(12, label("Komfort"), now=6)[7], 255)
        self.assertEqual(self.screen.data["incomplete_page"], "Warmwasser menu")

    def test_comfort_to_program_delayed_duplicate(self):
        # Synthetic analogue of steps 27 and 28, not a captured packet replay.
        s = self.screen
        s.stage = "route"
        s.step = 26
        s.data = {"pressure": 1.9}
        s.deadline = 5
        s.ready = 0.85

        def page(index):
            return b"".join(
                struct.pack("<BHH", 18, *xy) + text.encode("cp1252") + b"\0"
                for xy, text in ROUTE[index].labels.items()
            ) + button(5, BOUNDS[5])

        old = page(26) + struct.pack("<BHH", 18, 300, 133) + b"50,0 \xb0C\0"
        self.assertEqual(self.frame(0, old, now=0.156)[7], 255)
        self.assertEqual(self.frame(5, b"", now=4.960)[7], 5)
        self.assertEqual(s.step, 27)
        duplicate = self.frame(0, old, now=5.9)
        self.assertEqual(duplicate[7], 255)
        self.assertEqual(duplicate[-2:], b"\x05\0")
        self.assertEqual(s.labels, {})
        self.assertEqual(s.step, 27)
        self.assertEqual(self.frame(5, page(27), now=6.0)[7], 5)
        self.assertEqual(s.step, 28)


class StartupRoutes(unittest.TestCase):
    def test_sections_partition_regular_keys(self):
        sections = list(p.SECTION_KEYS.values())
        self.assertEqual(len(frozenset.union(*sections)), 30)
        self.assertEqual(sum(map(len, sections)), 30)

    def test_start_directly_in_section_and_stop(self):
        for name, button_id in [("heating", 33), ("water", 32), ("system", 35)]:
            s = p.Screen(stage="menu", section=name, extended=True)
            first, last = p.SECTIONS[name]
            for i in range(first, last + 1):
                page = ROUTE[i]
                s.labels.update(page.labels)
                s.buttons.update(BOUNDS)
                s.buttons[19] = (102, 210, 143, 237)
                for k, pos in page.values.items():
                    s.labels[pos] = (
                        "Nein"
                        if "follows" in k
                        else "4,5 °C"
                        if k.endswith("_temp")
                        else "Automatik"
                    )
                button_id_read = s._navigate(i + 1)[0]
                if i == first:
                    self.assertEqual(button_id_read, button_id)
                if i == last:
                    self.assertEqual(button_id_read, 255)
            self.assertTrue(s.data["complete"])
            self.assertIsNotNone(s.reading)
            self.assertEqual(set(s.data) - {"complete"}, p.SECTION_KEYS[name])
            self.assertNotIn("pressure", s.data)

    def test_partial_section_no_fictional_pressure(self):
        s = p.Screen(stage="menu", section="water", extended=True)
        s._navigate(1)
        self.assertEqual(s._navigate(9), p._NO_TOUCH)
        self.assertIn("incomplete_page", s.data)
        self.assertNotIn("pressure", s.data)
