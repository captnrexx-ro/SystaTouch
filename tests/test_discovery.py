"""Simulated discovery must stop before requesting display credentials."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from reader import protocol as p


class Discovery(unittest.IsolatedAsyncioTestCase):
    async def probe(self, label, error=p.UnsupportedController, host=b"192.168.1.1"):
        loop = MagicMock()
        loop.sock_sendall = AsyncMock()
        loop.sock_recv = AsyncMock(
            return_value=b" ".join(
                (
                    b"SC2 1",
                    host,
                    b"mask gateway",
                    label,
                    b"1234567890 0 V0.34 private@example.com 0123456789AB",
                )
            )
        )
        with (
            patch.object(p.socket, "socket"),
            patch.object(p.asyncio, "get_running_loop", return_value=loop),
            self.assertRaises(error) as caught,
        ):
            await p.identify("192.168.1.1")
        loop.sock_sendall.assert_awaited_once()
        self.assertEqual(loop.sock_sendall.await_args.args[1], b"0 1 A")
        return caught.exception

    async def test_comfort(self):
        for label in (b"SystaComfort-II0", b"SystaComfort II", b"SystaComfort-II\x000"):
            exc = await self.probe(label)
            self.assertEqual(exc.step, "systacomfort_ii")
            self.assertEqual(
                exc.report,
                {
                    "controller": "SystaComfort II",
                    "discovery_versions": ["V0.34", None],
                },
            )

    async def test_untrusted_label(self):
        for label in (b"Compact C upstairs", b"SystaComfort III", b"secret\xff"):
            exc = await self.probe(label)
            self.assertEqual(exc.step, "unknown_controller")
            self.assertEqual(
                exc.report,
                {"controller": "unknown", "discovery_versions": ["V0.34", None]},
            )

    async def test_invalid_reply(self):
        for label, host in (
            (b"", b"192.168.1.1"),
            (b"SystaComfort II", b"192.168.1.2"),
        ):
            exc = await self.probe(label, p.DisplayError, host)
            self.assertIs(type(exc), p.DisplayError)
