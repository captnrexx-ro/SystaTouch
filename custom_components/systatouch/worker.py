"""One private event loop per S-Touch attempt, with independent lag probes."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event
from time import monotonic

from . import protocol

_INTERVAL = 0.1


class LoopProbe:
    """Measure late timer callbacks relative to the same monotonic clock."""

    def __init__(self, origin, stop=None):
        self.origin = origin
        self.stop = stop
        self.loop = asyncio.get_running_loop()
        self.owner = asyncio.current_task()
        self.peak = 0
        self.peak_at = None
        self.samples = 0
        self.delays = 0
        self.schedule()

    def schedule(self):
        self.due = monotonic() + _INTERVAL
        self.handle = self.loop.call_later(_INTERVAL, self.tick)

    def sample(self):
        now = monotonic()
        delay = now - self.due
        self.samples += 1
        if delay >= _INTERVAL:
            self.delays += 1
        if delay > self.peak:
            self.peak = delay
            self.peak_at = round((now - self.origin) * 1000)

    def tick(self):
        self.sample()
        if self.stop is not None and self.stop.is_set():
            self.owner.cancel()
            return
        self.schedule()

    def finish(self):
        self.handle.cancel()
        # Completion may run before an overdue timer after a long stall.
        if monotonic() >= self.due:
            self.sample()
        return {
            "interval_ms": round(_INTERVAL * 1000),
            "samples": self.samples,
            "over_100ms": self.delays,
            "max_lag_ms": round(self.peak * 1000, 2),
            "peak_at_ms": self.peak_at,
        }


async def _attempt(host, identity, options, report, origin, stop):
    if stop.is_set():
        raise asyncio.CancelledError
    probe = LoopProbe(origin, stop)
    try:
        snapshot = await protocol.read_snapshot(
            host, identity, report=report, **options
        )
        # Timestamp the actual read, including when HA receives it late.
        return {**snapshot, "last_read": datetime.now(UTC)}
    finally:
        stats = probe.finish()
        if report is not None:
            report["worker_loop"] = stats
            report["worker_end_ms"] = round((monotonic() - origin) * 1000, 2)


def _run(*args):
    return asyncio.run(_attempt(*args))


async def read_snapshot(host, identity, *, report=None, **options):
    """Await the private reader. Cancellation waits for protocol cleanup."""
    origin = monotonic()
    stop = Event()
    loop = asyncio.get_running_loop()
    probe = LoopProbe(origin) if report is not None else None
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="SystaTouch")
    # Transfer the worker's diagnostics only after the session is closed.
    details = {} if report is not None else None
    try:
        future = loop.run_in_executor(
            pool, _run, host, identity, options, details, origin, stop
        )
        try:
            await asyncio.wait({future})
            return future.result()
        except asyncio.CancelledError:
            stop.set()
            while not future.done():
                try:
                    await asyncio.wait({future})
                except asyncio.CancelledError:
                    continue
            if future.done() and not future.cancelled():
                future.exception()
            raise
    finally:
        pool.shutdown(wait=False)
        if probe:
            report.update(details)
            report["ha_loop"] = probe.finish()
            if "worker_end_ms" in details:
                report["delivery_ms"] = round(
                    max(0, (monotonic() - origin) * 1000 - details["worker_end_ms"]), 2
                )
