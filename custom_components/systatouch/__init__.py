"""SystaTouch local, read-only sensor platform."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import fault_monitor, protocol, startup, worker
from .access import Access, history_store, storage
from .faults import FIELDS as FAULT_FIELDS
from .faults import confirmed_pair
from .menu import Menu
from .pages import ROUTE

SLOW_KEYS = frozenset(
    k for page in ROUTE if page.name != "counters" for k in page.values
)
# Key, default, minimum, maximum. All durations in the UI carry units.
LIMITS = {
    "boiler_minutes": (15, 5, 120),
    "full_hours": (6, 1, 24),
    "retries": (0, 0, 2),
    "page_delay_ms": (850, 500, 3000),
    "page_timeout_s": (5, 4, 30),
}
DEFAULTS = {key: limits[0] for key, limits in LIMITS.items()} | {
    "diagnostic_mode": False
}
_LOGGER = logging.getLogger(__name__)

DOMAIN = "systatouch"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR, Platform.BUTTON]


class SystaCoordinator(DataUpdateCoordinator[dict]):
    """Remember both schedules and the last failure even after a good retry."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reports = {}
        self.full_retry_pending = False
        self.last_complete_full = None
        self.read_task = None
        self.stopping = False
        self.viewer = None
        self.startup = {}
        self.staging = False
        self.next_read_after = 0.0
        self.start_task = None

    async def async_shutdown(self):
        self.stopping = True
        if self.start_task and not self.start_task.done():
            self.start_task.cancel()
            await asyncio.gather(self.start_task, return_exceptions=True)
        if viewer := self.viewer:
            viewer.send({"state": "closed"})
            viewer.close()
            await asyncio.gather(viewer.task, return_exceptions=True)
            self.viewer = None
        await super().async_shutdown()
        if task := self.read_task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


type SystaEntry = ConfigEntry[SystaCoordinator]


async def async_setup(hass, config):
    if (
        "frontend" in hass.config.components
        and "websocket_api" in hass.config.components
    ):
        from .display_api import register

        await register(hass)
    return True


def menu_store(hass, entry):
    return Store(
        hass, 1, f"systatouch.menu.{entry.entry_id}", private=True, atomic_writes=True
    )


async def async_setup_entry(hass: HomeAssistant, entry: SystaEntry) -> bool:
    """One shared session per refresh. Never hold up HA startup on a display."""

    options = DEFAULTS | dict(entry.options)
    access = Access(hass, entry, options)
    await access.load()
    staged = hass.state is not CoreState.running
    if (
        staged
        and access.enabled
        and (
            not access.data
            or access.update_interval.total_seconds()
            <= startup.OFFSETS["installation"] + 30
        )
    ):
        access.update_interval = None
    period = options["boiler_minutes"] * 60
    full_period = options["full_hours"] * 3600
    next_full = 0.0
    next_tick = 0.0

    def score(snapshot):
        return len(snapshot.keys() - {"missing", "incomplete_page", "complete"})

    async def read(full):
        best = None
        scope = "full" if full else "boiler"
        reports = entry.runtime_data.reports
        attempts = []
        for attempt in range(1 + options["retries"]):
            if attempt:
                await asyncio.sleep(10)
            report = {} if options["diagnostic_mode"] else None
            outcome = "cancelled"
            began = monotonic()
            try:
                result = await worker.read_snapshot(
                    entry.data[CONF_HOST],
                    entry.unique_id,
                    boiler_only=not full,
                    report=report,
                    page_delay=options["page_delay_ms"] / 1000,
                    page_timeout=options["page_timeout_s"],
                )
                outcome = "complete" if result.get("complete") else "partial"
                if result.get("pressure") is not None and (
                    best is None
                    or result.get("complete")
                    or score(result) >= score(best)
                ):
                    best = result
            except (protocol.Busy, protocol.NavigationTimeout, OSError) as exc:
                outcome = type(exc).__name__
            except protocol.DisplayError as exc:
                outcome = type(exc).__name__
                # A changed controller or a refused session must not be retried.
                if best is not None:
                    break
                raise UpdateFailed(f"S-Touch: {exc}") from exc
            finally:
                if report is not None:
                    report.update(
                        result=outcome,
                        seconds=round(monotonic() - began, 2),
                        scope=scope,
                        attempt=attempt + 1,
                        finished=datetime.now(UTC).isoformat(),
                    )
                    attempts.append(report)
                    reports[scope] = attempts.copy()
                    reports["latest"] = scope
                    if outcome not in ("complete", "cancelled"):
                        reports["last_failure"] = report
                    _LOGGER.info(
                        "S-Touch %s attempt %s: %s (%s), %s packets, %s s",
                        scope,
                        attempt + 1,
                        outcome,
                        report.get("reason", "-"),
                        report.get("packets"),
                        report["seconds"],
                    )
            if best and best.get("complete"):
                break
        if best is None:
            raise UpdateFailed(f"S-Touch: {outcome}, no pressure")
        return best

    async def poll():
        coordinator = entry.runtime_data
        if coordinator.stopping:
            raise asyncio.CancelledError
        if coordinator.staging:
            return coordinator.data
        if coordinator.read_task is not None:
            return await asyncio.shield(coordinator.read_task)
        coordinator.read_task = entry.async_create_background_task(
            hass, scheduled_read(), "SystaTouch display session"
        )
        try:
            return await coordinator.read_task
        finally:
            coordinator.read_task = None

    async def scheduled_read():
        nonlocal next_full, next_tick
        start = monotonic()
        coordinator = entry.runtime_data
        regular_full = start + 2 >= next_full
        full = regular_full or coordinator.full_retry_pending
        if not next_full:
            next_full = start
        if not next_tick:
            next_tick = start
        while start + 2 >= next_tick:
            next_tick += period
        try:
            async with access.lock:
                try:
                    await access.recover()
                except (protocol.DisplayError, OSError) as exc:
                    access.record_failure(exc, False)
                    if access.enabled and access.status != "restore":
                        access.status = "restore"
                        access.last_update_success = False
                        access.async_update_listeners()
                    raise UpdateFailed("SystaTouch role restoration pending") from exc
                coordinator.full_retry_pending = False
                values = await read(full)
            if full:
                # One follow-up at the next poll, independent of the regular grid.
                coordinator.full_retry_pending = regular_full and not values.get(
                    "complete"
                )
                if values.get("complete"):
                    coordinator.last_complete_full = values["last_read"].isoformat()
                while next_full <= start + 2:
                    next_full += full_period
        finally:
            # A failed full read retries at the next boiler slot. Preserve
            # independent deadlines even for intervals such as 17 min / 6 h.
            due = min(next_tick, next_full) if next_full > start + 2 else next_tick
            entry.runtime_data.update_interval = timedelta(
                seconds=max(1, due - monotonic())
            )
        if values.get("pressure") is not None:
            coordinator.faults.boiler = values.copy()
        previous = coordinator.data or {}
        fallback = {}
        if full:
            pair = confirmed_pair(values, {})
            if pair:
                coordinator.faults.accept(values)
            else:
                fallback = confirmed_pair(values, previous)
            for key in FAULT_FIELDS:
                values.pop(key, None)
            values.update(pair)
        startup.remember(coordinator, values)
        if fallback:
            values.update(fallback)
            values["restored"] = sorted(
                set(previous.get("restored", [])) & fallback.keys()
            )
        values["scope"] = "full" if full else "boiler"
        if full:
            values["last_full"] = values["last_read"]
            values["full_complete"] = bool(values.get("complete"))
            values["full_incomplete_page"] = values.get("incomplete_page")
        else:
            values["restored"] = sorted(set(previous.get("restored", [])) & SLOW_KEYS)
            for key in (
                *SLOW_KEYS,
                "last_full",
                "full_complete",
                "full_incomplete_page",
            ):
                if key in previous:
                    values[key] = previous[key]
        values["scan"] = (
            "complete"
            if values.get("complete") and values["full_complete"]
            else "partial"
        )
        return values

    entry.runtime_data = SystaCoordinator(
        hass,
        _LOGGER,
        name=DOMAIN,
        config_entry=entry,
        update_interval=None if staged else timedelta(seconds=period),
        update_method=poll,
    )
    c = entry.runtime_data
    c.staging = staged
    c.cache = startup.cache(hass, entry)
    previous = startup.restore(await c.cache.async_load(), entry.unique_id)
    c.saved = {
        k: v.isoformat() if isinstance(v, datetime) else v for k, v in previous.items()
    }
    if staged:
        c.data = {
            **previous,
            "scan": "partial",
            "scope": "startup",
            "full_complete": False,
            "restored": sorted(previous),
        }
        c.startup = {"attempts": [], "pending": list(protocol.SECTIONS)}
    entry.runtime_data.access = access
    entry.runtime_data.menu_store = menu_store(hass, entry)
    entry.runtime_data.menu = Menu(await entry.runtime_data.menu_store.async_load())
    c.faults = fault_monitor.FaultMonitor(hass, entry, options)
    await c.faults.setup()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if staged:

        def resume(origin):
            nonlocal next_tick, next_full
            next_tick = origin + startup.OFFSETS["boiler"] + period
            next_full = origin + startup.OFFSETS["boiler"] + full_period
            c.staging = False
            c.update_interval = timedelta(
                seconds=max(
                    1, max(c.next_read_after, min(next_tick, next_full)) - monotonic()
                )
            )
            c.startup["next_boiler_s"] = round(next_tick - origin)
            c.startup["next_full_s"] = round(next_full - origin)
            c.async_set_updated_data(c.data)

        @callback
        def start(_hass):
            if c.stopping:
                return
            origin = monotonic()
            c.startup["started"] = datetime.now(UTC).isoformat()

            async def boot():
                try:
                    await startup.run(hass, entry, options, origin, resume)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    c.startup["error"] = type(exc).__name__
                    _LOGGER.exception("SystaTouch staged startup interrupted")
                    c.full_retry_pending = True
                    resume(origin)

            c.start_task = entry.async_create_background_task(
                hass, boot(), "SystaTouch staged reads"
            )

        entry.async_on_unload(async_at_started(hass, start))
        return True
    entry.async_create_background_task(
        hass, entry.runtime_data.async_request_refresh(), "SystaTouch initial read"
    )
    if access.enabled and not access.data and access.config.get("password"):
        entry.async_create_background_task(
            hass, access.async_request_refresh(), "SystaTouch installation"
        )
    return True


async def async_remove_entry(hass, entry):
    await storage(hass, entry).async_remove()
    await history_store(hass, entry).async_remove()
    await menu_store(hass, entry).async_remove()
    await startup.cache(hass, entry).async_remove()
    await fault_monitor.storage(hass, entry).async_remove()


async def async_unload_entry(hass: HomeAssistant, entry: SystaEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
