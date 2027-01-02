"""Protected read tests without a live device or stored credentials."""

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from reader import installer as i
from reader import protocol as p


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def simulate(
        self,
        initial,
        code="0004",
        boiler=False,
        demand="Ein Heizung",
        hold=False,
        resume=False,
    ):
        marker = AsyncMock()
        screen = i.InstallerScreen(
            code, mark=marker, boiler=boiler, hold=hold, resume=resume
        )
        pages = (
            iter(json.loads(Path(__file__).with_name("boiler_pages.json").read_text()))
            if boiler
            else None
        )
        screen.stage = "menu"
        screen.deadline = 300
        role = initial
        keys = []
        for t in range(1, 80):
            move = screen.move
            screen.labels = move.labels.copy()
            if move.role:
                screen.labels[300, 134] = role
            if move.field:
                unit = move.field[-1]
                screen.labels[300, 133 if unit else 134] = (
                    "1,3 " + unit if unit else "Außentemperatur"
                )
            screen.buttons = i.BUTTONS.copy()
            if move.field in i.WATER_FIELDS:
                screen.buttons.pop(25)
            if move.key in (21, 25) and not move.auth and move.y != 121:
                screen.buttons[21] = (20, 36, 260, 206)
                screen.buttons[19 if role == i.ROOM else 20] = (0, 0, 1, 1)
            if move.key == 22:
                screen.buttons[19] = (102, 210, 143, 237)
            if move.auth:
                screen.buttons[4] = (102, 210, 143, 237)
            if move.labels is i.BOILER_MENU or move.labels is i.CIRCUIT_MENU:
                screen.buttons = {k: i.BUTTONS[k] for k in (21, 22, 1)}
                if move.key == 22:
                    screen.buttons[19] = (102, 210, 143, 237)
                    if move.y == 87:
                        screen.buttons[20] = (170, 210, 211, 237)
            if move.field in i.CIRCUIT_FIELDS:
                screen.buttons = {
                    k: i.BUTTONS[k] for k in (1, 5) if k == 1 or move.key == 5
                }
                screen.labels = move.labels.copy()
                screen.labels[300, 134] = "Heizbetrieb" if move.key == 5 else "100 %"
            if move.field in i.BOILER_FIELDS:
                page = next(pages)
                screen.labels = {(x, y): v for x, y, v in page["labels"]}
                if move.field[0] == "boiler_demand":
                    screen.labels[300, 134] = demand
                screen.buttons = {int(k): tuple(v) for k, v in page["buttons"].items()}
            key, x, y = screen._navigate(t)
            if move.labels is i.BOILER_MENU and key == 21:
                self.assertEqual((x, y), (155, move.y - 4))
            if move.labels is i.BOILER_MENU and key == 22:
                self.assertEqual((x, y), (288, 223))
            await screen.before_send()
            if screen.reading:
                break
            self.assertNotEqual(key, 255)
            if key == 23:
                self.assertTrue(move.role)
            if key == 25 and not move.auth:
                role = i.ROOM if role == i.MASTER else i.MASTER
            if key in (3, 4):
                self.assertTrue(move.auth)
            if move.field:
                self.assertIn(key, (1, 5))
            keys.append(key)
        self.assertTrue(screen.reading)
        self.assertEqual(role, i.MASTER if hold else initial if code else i.ROOM)
        self.assertEqual(
            marker.await_count, int(code is not None and initial == i.ROOM)
        )
        return screen, keys

    async def test_held_role(self):
        _, keys = await self.simulate(i.ROOM, boiler=True, hold=True)
        self.assertEqual(keys.count(23), 1)
        _, keys = await self.simulate(i.MASTER, boiler=True, hold=True, resume=True)
        self.assertNotIn(23, keys)
        self.assertEqual(keys.count(3), 4)
        with self.assertRaises(i.IncompleteData):
            await self.simulate(i.ROOM, boiler=True, hold=True, resume=True)

    async def test_boiler_roundtrip(self):
        for role in (i.ROOM, i.MASTER):
            for demand in ("Ein Heizung", "Ein Warmwasser", "Aus"):
                screen, keys = await self.simulate(role, boiler=True, demand=demand)
                self.assertEqual(set(screen.data), set(i.HEATING_KEYS + i.BOILER_KEYS))
                self.assertEqual(
                    [screen.data[k] for k in i.BOILER_KEYS],
                    [1, 5, "Gasbrennwert Modula NT/III", demand, "Heizbetrieb", 100],
                )
                self.assertEqual(
                    keys[keys.index(37) :][:11], [37, 17, 21, 22, 5, 5, 1, 21, 22, 1, 1]
                )
                self.assertEqual(keys.count(23), 2 if role == i.ROOM else 0)
                self.assertNotIn(32, keys)
                self.assertIsNotNone(screen.sampled_at)

    async def test_boiler_publishes_only_diagnostic_fields(self):
        async def sample(host, identity, screen):
            self.assertTrue(screen.boiler)
            recorded, _ = await self.simulate(i.ROOM, boiler=True)
            screen.sampled_at = recorded.sampled_at
            return recorded.data

        with patch.object(p, "_session", side_effect=sample):
            result = await i.read("test", "identity", "0004", AsyncMock(), boiler=True)
        self.assertEqual(set(result), set(i.BOILER_KEYS) | {"sampled_at"})
        self.assertEqual(result["boiler_demand"], "Ein Heizung")

    def test_circuit_read_only(self):
        for index, value, extra in [
            (0, "Fremdstatus", ()),
            (0, "Heizbetrieb", (23,)),
            (1, "101 %", ()),
            (1, "-1 %", ()),
            (1, "50", ()),
            (1, "50 %", (3, 4, 25, 26)),
        ]:
            s = i.InstallerScreen("0001", boiler=True)
            s.stage = "menu"
            s.deadline = 10
            s.move = list(i.circuit_route())[index + 2]
            s.labels = s.move.labels | {(300, 134): value}
            s.buttons = {k: i.BUTTONS[k] for k in (1, 5, *extra)}
            self.assertEqual(s._navigate(1), p._NO_TOUCH)
            self.assertNotIn(s.move.field[0], s.data)

    def test_boiler_rejects_unconfirmed_pages(self):
        s = i.InstallerScreen("0001", boiler=True)
        s.stage = "menu"
        s.deadline = 10
        moves = list(i.boiler_route())
        for index, value in [
            (4, "0 min"),
            (5, "61 min"),
            (6, "Fremdgerät"),
            (9, "Ein"),
        ]:
            s.move = moves[index]
            s.labels = s.move.labels.copy()
            s.labels[300, 133 if index < 6 else 134] = value
            s.buttons = {k: i.BUTTONS[k] for k in (1, 5)}
            self.assertEqual(s._navigate(1), p._NO_TOUCH)
        s.move = moves[3]
        s.labels = s.move.labels.copy()
        s.buttons = {k: i.BUTTONS[k] for k in (1, 21, 22)}
        s.buttons[19] = (102, 210, 143, 237)
        self.assertEqual(s._navigate(1), p._NO_TOUCH)
        with self.assertRaises(ValueError):
            i.InstallerScreen(boiler=True)

    async def test_boiler_timeout_restores(self):
        async def fail(host, identity, screen):
            if screen.boiler:
                await screen.mark()
                raise p.NavigationTimeout("missing page")
            self.assertTrue(screen.restore_only)

        journal = AsyncMock()
        with (
            patch.object(p, "_session", side_effect=fail),
            self.assertRaises(p.NavigationTimeout),
        ):
            await i.read("test", "identity", "0001", journal, boiler=True)
        self.assertEqual([c.args[0] for c in journal.await_args_list], [True, False])

    async def test_roundtrip(self):
        for initial in (i.ROOM, i.MASTER):
            screen, keys = await self.simulate(initial)
            self.assertEqual(set(screen.data), set(i.KEYS))
            self.assertEqual(keys.count(3), 4)
            self.assertEqual(keys.count(23), 2 if initial == i.ROOM else 0)

    async def test_restore_only(self):
        for initial in (i.ROOM, i.MASTER):
            screen, keys = await self.simulate(initial, None)
            self.assertFalse(screen.data)
            self.assertNotIn(3, keys)

    def test_water_pages_and_units(self):
        moves = list(i.water_route(i.ROOM))
        self.assertEqual([m.key for m in moves], [32, 17, 21, 22, 5, 1, 1, 9])
        self.assertIsNone(list(i.water_route(i.MASTER))[-1].key)
        for move in moves[4:6]:
            screen = i.InstallerScreen("0001")
            screen.move = move
            screen.stage = "menu"
            screen.deadline = 10
            screen.buttons = i.BUTTONS.copy()
            screen.labels = move.labels | {(300, 133): "5 K"}
            self.assertEqual(screen._navigate(1), p._NO_TOUCH)
            del screen.buttons[25]
            for bad in ("5 °C", "-1 K", "5", "5K", ""):
                screen.labels[300, 133] = bad
                self.assertEqual(screen._navigate(2), p._NO_TOUCH)
            screen.labels[300, 133] = "5 K"
            self.assertEqual(screen._navigate(3)[0], move.key)
            self.assertEqual(screen.data[move.field[0]], 5)

    def test_bad_field_never_edits(self):
        s = i.InstallerScreen("0001")
        s.stage = "menu"
        s.deadline = 10
        s.move = i.field_move(4)
        s.labels = s.move.labels | {(300, 133): "invalid"}
        s.buttons = i.BUTTONS.copy()
        self.assertEqual(s._navigate(1), p._NO_TOUCH)
        s.labels[300, 133] = "20 °C"
        s.labels[20, 77] = "Absenken"
        self.assertEqual(s._navigate(2), p._NO_TOUCH)
        with self.assertRaises(p.NavigationTimeout):
            s._navigate(11)

    def test_missing_role_confirmation(self):
        s = i.InstallerScreen("0001")
        s.stage = "menu"
        s.deadline = 10
        s.move = list(i.select_role(i.MASTER))[1]
        s.labels = s.move.labels.copy()
        s.buttons = i.BUTTONS.copy()
        self.assertEqual(s._navigate(1), p._NO_TOUCH)
        self.assertFalse(s.pending_mark)

    def test_wrong_code_screen(self):
        s = i.InstallerScreen("0001")
        s.stage = "menu"
        s.deadline = 10
        s.move = i.field_move(2)
        s.labels = {(20, 53): i.CODE}
        with self.assertRaises(i.AccessError):
            s._navigate(11)

    def test_format(self):
        for code in ("", "123", "0000", "0100", "1.00", "abcd", 123):
            self.assertFalse(i.valid_code(code))
        self.assertTrue(i.valid_code("0001"))

    async def test_failure_after_switch(self):
        for error in (OSError, asyncio.CancelledError, i.AccessError):
            calls = []

            async def fail(host, identity, screen, error=error, calls=calls):
                if not screen.restore_only:
                    await screen.mark()
                    raise error()
                calls.append("restore")

            async def journal(pending, calls=calls):
                calls.append(pending)

            with (
                patch.object(p, "_session", side_effect=fail),
                self.assertRaises(error),
            ):
                await i.read("test", "identity", "0001", journal)
            self.assertEqual(calls, [True, "restore", False])

    async def test_restore_failure_preserves_marker(self):
        marker = AsyncMock()

        async def fail(host, identity, screen):
            if not screen.restore_only:
                await screen.mark()
            raise OSError()

        with (
            patch.object(p, "_session", side_effect=fail),
            patch.object(i.asyncio, "sleep", new=AsyncMock()),
            self.assertRaises(i.RestoreError),
        ):
            await i.read("test", "identity", "0001", marker)
        marker.assert_awaited_once_with(True)

    async def test_busy_before_change(self):
        marker = AsyncMock()
        with patch.object(p, "_session", side_effect=p.Busy()) as session:
            with self.assertRaises(p.Busy):
                await i.read("test", "identity", "0001", marker)
            self.assertEqual(session.call_count, 1)
            marker.assert_not_awaited()

    def test_missing_protected_page_is_timeout(self):
        screen = i.InstallerScreen("0001")
        screen.stage = "menu"
        screen.deadline = 10
        screen.move = i.field_move(2)
        with self.assertRaises(p.NavigationTimeout):
            screen._navigate(11)

    async def test_auth_timeout_keeps_phase_and_restores(self):
        marker = AsyncMock()

        async def fail(host, identity, screen):
            if not screen.restore_only:
                await screen.mark()
                screen.move = i.field_move(2)
                raise p.NavigationTimeout()

        with (
            patch.object(p, "_session", side_effect=fail),
            self.assertRaises(p.NavigationTimeout) as caught,
        ):
            await i.read("test", "identity", "0001", marker)
        self.assertEqual(caught.exception.read_phase, "access")
        self.assertEqual([x.args[0] for x in marker.await_args_list], [True, False])

    async def test_auth_disconnect_preserves_transport_error(self):
        async def fail(host, identity, screen):
            screen.move = i.field_move(2)
            raise TimeoutError()

        with (
            patch.object(p, "_session", side_effect=fail),
            self.assertRaises(TimeoutError) as caught,
        ):
            await i.read("test", "identity", "0001", AsyncMock())
        self.assertEqual(caught.exception.read_phase, "access")

    async def test_auth_and_restore_failed(self):
        marker = AsyncMock()

        async def fail(host, identity, screen):
            if screen.restore_only:
                raise OSError()
            await screen.mark()
            raise i.AccessError()

        with (
            patch.object(p, "_session", side_effect=fail),
            patch.object(i.asyncio, "sleep", new=AsyncMock()),
            self.assertRaises(i.AccessError),
        ):
            await i.read("test", "identity", "0001", marker)
        marker.assert_awaited_once_with(True)
