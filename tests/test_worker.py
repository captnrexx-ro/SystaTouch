"""Offline concurrency, isolation and cleanup checks."""

import asyncio
import threading
import time
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from reader import protocol as p
from reader import worker


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_stalled_caller_does_not_stop_reader(self):
        main = asyncio.get_running_loop()
        ident = threading.get_ident()
        observations = []
        report = {}

        async def sample(*args, **kwargs):
            self.assertNotEqual(threading.get_ident(), ident)
            self.assertIsNot(main, asyncio.get_running_loop())
            main.call_soon_threadsafe(time.sleep, 0.55)
            for _ in range(6):
                await asyncio.sleep(0.04)
                observations.append(time.monotonic())
            return {"pressure": 1.8}

        with patch.object(p, "read_snapshot", sample):
            result = await worker.read_snapshot("example", None, report=report)
        self.assertEqual(result["pressure"], 1.8)
        self.assertGreater(
            (datetime.now(UTC) - result["last_read"]).total_seconds(), 0.1
        )
        self.assertLess(observations[-1] - observations[0], 0.45)
        self.assertGreater(report["ha_loop"]["max_lag_ms"], 350)
        self.assertLess(report["worker_loop"]["max_lag_ms"], 200)
        self.assertGreater(report["delivery_ms"], 100)

    async def test_cancel_during_receive(self):
        running = threading.Event()
        closed = threading.Event()

        async def receive(*args, **kwargs):
            try:
                running.set()
                await asyncio.sleep(60)
            finally:
                closed.set()

        with patch.object(p, "read_snapshot", receive):
            async with asyncio.timeout(3):
                task = asyncio.create_task(worker.read_snapshot("example", None))
                while not running.is_set():
                    await asyncio.sleep(0.01)
                task.cancel()
                await asyncio.sleep(0)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(closed.is_set())

    async def test_error_propagates_with_diagnostics(self):
        report = {}
        with (
            patch.object(p, "read_snapshot", side_effect=p.Busy("busy")),
            self.assertRaises(p.Busy),
        ):
            await worker.read_snapshot("example", None, report=report)
        self.assertIn("ha_loop", report)
        self.assertIn("worker_loop", report)
        self.assertNotIn("example", str(report))

    async def test_worker_stall_measured_separately(self):
        report = {}

        async def sample(*args, **kwargs):
            threading.Event().wait(0.45)
            return {}

        with patch.object(p, "read_snapshot", sample):
            await worker.read_snapshot("example", None, report=report)
        self.assertGreater(report["worker_loop"]["max_lag_ms"], 300)
        self.assertLess(report["ha_loop"]["max_lag_ms"], 200)
