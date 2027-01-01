"""One display lock per entry, independent history and scheduling for expert reads."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from homeassistant.const import CONF_HOST
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import installer, protocol

_LOGGER = logging.getLogger(__name__)
DAY = timedelta(days=1)
RETRY = timedelta(minutes=5)


def storage(hass, entry):
    return Store(
        hass,
        1,
        f"systatouch.installation.{entry.entry_id}",
        private=True,
        atomic_writes=True,
    )


def history_store(hass, entry):
    return Store(
        hass,
        1,
        f"systatouch.changes.{entry.entry_id}",
        private=True,
        atomic_writes=True,
    )


class Access(DataUpdateCoordinator[dict]):
    def __init__(self, hass, entry, options):
        super().__init__(
            hass,
            _LOGGER,
            name="SystaTouch installation",
            config_entry=entry,
            update_interval=DAY,
        )
        self.entry = entry
        self.lock = asyncio.Lock()
        self.store = storage(hass, entry)
        self.log_store = history_store(hass, entry)
        self.history = []
        self.enabled = options.get("installer_enabled", False)
        self.timing = {
            "page_timeout": options["page_timeout_s"],
            "page_delay": options["page_delay_ms"] / 1000,
        }
        self.pending = False
        self.active = None
        self.stopped = False
        self.config = {}
        self.boiler_status = "idle"
        self.expires = None
        self.timer = None
        self.status = "pending"
        self.last_failure = None
        self.retry_pending = False

    async def load(self):
        self.history = await self.log_store.async_load() or []
        self.config = await self.store.async_load() or {}
        if self.config and self.config.get("identity") != self.entry.unique_id:
            self.config = {}
        self.pending = bool(self.config.get("pending"))
        if not self.enabled:
            if self.pending:
                # A disabled reader only needs the original role marker.
                self.config = {}
                await self.journal(True)
            elif self.config:
                await self.forget()
            return
        # Refresh a pre-0.7 snapshot once through normal setup. Preserve pauses
        # and scheduled retries, including a failed legacy read.
        data = self.config.get("snapshot")
        if data and (
            set(installer.KEYS) <= data.keys()
            or self.config.get("failed")
            or self.config.get("paused")
            or self.pending
        ):
            when = datetime.fromisoformat(self.config["when"])
            self.data = {**data, "installation_read": when}
            self.update_interval = min(
                DAY, max(timedelta(seconds=1), when + DAY - datetime.now(UTC))
            )
            self.status = "complete"
        if self.config.get("failed") and (due := self.config.get("read_due")):
            self.retry_pending = bool(self.config.get("retry_pending"))
            self.update_interval = min(
                RETRY if self.retry_pending else DAY,
                max(
                    timedelta(seconds=1),
                    datetime.fromisoformat(due) - datetime.now(UTC),
                ),
            )
        if self.pending:
            self.status = "restore"
        elif not self.config.get("password"):
            self.status = "access"
        elif self.config.get("paused"):
            self.status = "paused"
        elif self.config.get("failed"):
            self.status = "failed"
        if self.status != "complete":
            self.last_update_success = False

    async def forget(self):
        self.config = {}
        await self.store.async_remove()

    async def save(self, **changes):
        if changes.get("failed") is False:
            changes.update(paused=False, read_due=None, retry_pending=False)
        config = {**self.config, "identity": self.entry.unique_id, **changes}
        await self.store.async_save(config)
        self.config = config

    async def journal(self, pending):
        await self.save(pending=pending)
        self.pending = pending

    async def run(self, code=None, change=None, *, boiler=False, hold=False):
        """Keep HA responsive. An unload waits for the role transaction to finish."""
        if self.stopped:
            raise protocol.DisplayError("Reader stopped")
        loop = asyncio.get_running_loop()

        async def mark(value):
            await asyncio.wrap_future(
                asyncio.run_coroutine_threadsafe(self.journal(value), loop)
            )

        async def job():
            controller = (self.entry.data[CONF_HOST], self.entry.unique_id)
            if code is None:
                return await installer.restore(*controller, **self.timing)
            return await installer.read(
                *controller,
                code,
                mark,
                change=change,
                boiler=boiler,
                **({"hold": True, "resume": self.expires is not None} if hold else {}),
                **self.timing,
            )

        self.active = loop.run_in_executor(None, asyncio.run, job())
        try:
            return await asyncio.shield(self.active)
        except asyncio.CancelledError:
            while not self.active.done():
                try:
                    await asyncio.wait({self.active})
                except asyncio.CancelledError:
                    continue
            if not self.active.cancelled():
                self.active.exception()
            raise
        finally:
            self.active = None

    async def _record(self, rows):
        await self.log_store.async_save(rows)
        self.history = rows
        self.async_update_listeners()

    async def apply_change(self, change):
        """One transaction, never retried. Keep the lock across all three sessions."""
        if self.lock.locked():
            return "blocked"
        async with self.lock:
            code = self.config.get("password")
            if (
                self.stopped
                or not self.enabled
                or not code
                or self.pending
                or self.expires
                or self.status != "complete"
                or not self.last_update_success
                or self.data.get(change.field) != change.old
            ):
                return "blocked"
            row = None
            try:
                before = await self.run(code)
                if (
                    before[change.field] != change.old
                    or before["control"] != "Außentemperatur"
                ):
                    await self._publish(before)
                    return "stale"
                expected = before | {change.field: change.target}
                row = {
                    "at": datetime.now(UTC).isoformat(),
                    "field": change.field,
                    "old": change.old,
                    "target": change.target,
                    "result": "unconfirmed",
                }
                await self._record([row] + self.history[:99])
                # Invalidate the persistent cache before the first possible edit.
                await self.save(failed=True)
                self.status = "pending"
                self.last_update_success = False
                self.async_update_listeners()
                await self.run(code, change)
                after = await self.run(code)
                result = "verified" if after == expected else "mismatch"
                differences = {k: after[k] for k in expected if expected[k] != after[k]}
                await self._record(
                    [
                        row
                        | {
                            "result": result,
                            "actual": after[change.field],
                            "differences": differences,
                        }
                    ]
                    + self.history[1:]
                )
                await self._publish(after)
                return result
            except (protocol.DisplayError, OSError) as exc:
                self.record_failure(exc, False)
                paused = isinstance(exc, installer.AccessError)
                self.status = (
                    "restore" if self.pending else "paused" if paused else "failed"
                )
                self.last_update_success = False
                self.async_update_listeners()
                await self.save(failed=True, paused=paused)
                return "unconfirmed" if row else "blocked"

    async def _publish(self, snapshot):
        when = datetime.now(UTC)
        await self.save(snapshot=snapshot, when=when.isoformat(), failed=False)
        self.status = "complete"
        self.update_interval = DAY
        self.retry_pending = False
        self.async_set_updated_data({**snapshot, "installation_read": when})

    @property
    def needs_restore(self):
        return self.pending and not self.expires

    def _cancel_timer(self):
        if self.timer:
            self.timer.cancel()
        self.timer = self.expires = None

    def touch(self):
        if self.expires:
            self._arm()
            self.async_update_listeners()

    def _arm(self, started=None):
        self._cancel_timer()
        self.expires = (started or datetime.now(UTC)) + timedelta(hours=1)
        deadline = self.expires

        def expire():
            if not self.stopped and deadline == self.expires:
                self.entry.async_create_background_task(
                    self.hass, self.end_boiler(deadline), "SystaTouch end diagnostics"
                )

        self.timer = asyncio.get_running_loop().call_later(
            max(0, (deadline - datetime.now(UTC)).total_seconds()), expire
        )

    async def end_boiler(self, deadline=None):
        async with self.lock:
            if self.stopped or (deadline and deadline != self.expires):
                return
            if self.expires or self.pending:
                await self._finish()

    async def _finish(self):
        self._cancel_timer()
        self.boiler_status = "closing"
        self.async_update_listeners()
        try:
            await self.recover()
            self.boiler_status = "idle"
        except (protocol.DisplayError, OSError) as exc:
            self.record_failure(exc, False)
            self.boiler_status = "restore"
        finally:
            self.async_update_listeners()

    async def recover(self):
        if self.needs_restore:
            await self.run()
            await self.journal(False)
            if self.boiler_status == "restore":
                self.boiler_status = "idle"
            if not self.enabled:
                await self.forget()
            elif self.status == "restore":
                if (
                    self.data
                    and self.config.get("password")
                    and not self.config.get("failed")
                    and not self.config.get("paused")
                    and set(installer.KEYS) <= self.data.keys()
                ):
                    self.status = "complete"
                    self.last_update_success = True
                    self.async_update_listeners()
                    return
                self.status = (
                    "paused"
                    if self.config.get("paused")
                    else "failed"
                    if self.config.get("password")
                    else "access"
                )
                await self.save(failed=True)
                self.async_update_listeners()

    async def verify(self, code):
        async with self.lock:
            if self.expires:
                await self._finish()
            await self.recover()
            return await self.run(code)

    async def authorize(self, code, values):
        async with self.lock:
            when = datetime.now(UTC)
            await self.save(
                password=code, snapshot=values, when=when.isoformat(), failed=False
            )
            if self.enabled and not self.stopped:
                self.retry_pending = False
                self.status = "complete"
                self.update_interval = DAY
                self.async_set_updated_data({**values, "installation_read": when})

    def record_failure(self, exc, retry):
        self.last_failure = {
            "at": datetime.now(UTC).isoformat(),
            "reason": type(exc).__name__,
            "phase": "restore"
            if self.needs_restore
            else getattr(
                exc,
                "read_phase",
                "access" if isinstance(exc, installer.AccessError) else "session",
            ),
            "retry": retry,
        }

    async def read_boiler(self):
        """One explicit sample. Keep the installation schedule and its cache separate."""
        if self.stopped:
            return
        if self.lock.locked():
            if self.boiler_status in ("reading", "closing"):
                return
            self.boiler_status = "busy"
            self.async_update_listeners()
            return
        async with self.lock:
            code = self.config.get("password")
            if (
                not self.enabled
                or not code
                or self.needs_restore
                or self.config.get("paused")
                or self.status != "complete"
            ):
                self.boiler_status = "blocked"
                self.async_update_listeners()
                return
            started = datetime.now(UTC)
            self.boiler_status = "reading"
            self.async_update_listeners()
            try:
                sample = await self.run(code, boiler=True, hold=True)
                await self.save(boiler_sample=sample)
                self._arm(started)
                self.boiler_status = "complete"
            except (protocol.DisplayError, OSError) as exc:
                self.boiler_status = "failed"
                self.record_failure(exc, False)
                if isinstance(exc, installer.AccessError):
                    self.status = "paused"
                    await self.save(
                        paused=True, failed=True, read_due=None, retry_pending=False
                    )
            finally:
                if self.boiler_status != "complete":
                    if self.expires or self.pending:
                        await self._finish()
                    if not self.pending:
                        self.boiler_status = "failed"
                self.async_update_listeners()

    async def manual_read(self):
        """One explicit read may resume a paused installation reader."""
        async with self.lock:
            if self.stopped or not self.enabled:
                return
            if self.config.get("paused"):
                await self.save(paused=False)
        await self.async_request_refresh()

    async def _async_update_data(self):
        async with self.lock:
            follow_up = self.retry_pending
            self.retry_pending = False
            self.update_interval = DAY
            try:
                await self.recover()
                if self.config.get("paused"):
                    raise UpdateFailed("Installation reads paused until manual refresh")
                if not self.enabled or not (code := self.config.get("password")):
                    raise installer.AccessError("Re-enable installer mode")
                snapshot = await self.run(code)
                when = datetime.now(UTC)
                await self.save(snapshot=snapshot, when=when.isoformat(), failed=False)
            except installer.AccessError as exc:
                paused = bool(self.config.get("password"))
                self.status = (
                    "restore" if self.pending else "paused" if paused else "access"
                )
                self.record_failure(exc, False)
                if not self.last_update_success:
                    self.async_update_listeners()
                await self.save(
                    failed=True, paused=paused, read_due=None, retry_pending=False
                )
                raise UpdateFailed("Installer access requires confirmation") from exc
            except (protocol.DisplayError, OSError) as exc:
                self.status = "restore" if self.pending else "failed"
                if not self.last_update_success:
                    self.async_update_listeners()
                self.retry_pending = (
                    not follow_up
                    and not self.pending
                    and isinstance(
                        exc,
                        (
                            protocol.Busy,
                            protocol.NavigationTimeout,
                            installer.IncompleteData,
                            OSError,
                        ),
                    )
                )
                self.record_failure(exc, self.retry_pending)
                if self.retry_pending:
                    self.update_interval = RETRY
                await self.save(
                    failed=True,
                    retry_pending=self.retry_pending,
                    read_due=(datetime.now(UTC) + self.update_interval).isoformat(),
                )
                raise UpdateFailed(
                    f"Installation data unavailable ({type(exc).__name__})"
                ) from exc
        self.status = "complete"
        return {**snapshot, "installation_read": when}

    async def async_shutdown(self):
        async with self.lock:
            if self.expires:
                await self._finish()
            self.stopped = True
        await super().async_shutdown()
