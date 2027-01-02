"""Optional additional display reads and HA notification events."""

import asyncio
import logging
from datetime import timedelta
from time import monotonic

from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt

from . import protocol, worker
from .faults import FIELDS, describe, modbus_value, observe, sample

_LOG = logging.getLogger(__name__)


def storage(hass, entry):
    return Store(
        hass, 1, f"systatouch.faults.{entry.entry_id}", private=True, atomic_writes=True
    )


class FaultMonitor:
    def __init__(self, hass, entry, options):
        self.hass = hass
        self.entry = entry
        self.options = options
        self.cfg = options.get("fault_monitor", {})
        self.store = storage(hass, entry)
        self.events = []
        self.checked = None
        self.status = "pending"
        self.task = None
        self.pending = False
        self.next_allowed = 0
        self.last_signal = None
        self.stopped = False
        self.retry = None
        self.boiler = {}

    async def setup(self):
        saved = await self.store.async_load()
        if saved and saved.get("identity") == self.entry.unique_id:
            self.events = saved["events"]
        if minutes := self.cfg.get("interval"):
            self.entry.async_on_unload(
                async_track_time_interval(
                    self.hass, self.request, timedelta(minutes=minutes)
                )
            )
        if source := self.cfg.get("source"):
            self.entry.async_on_unload(
                async_track_state_change_event(self.hass, [source], self.signal)
            )
            self.signal(None)
        self.entry.async_on_unload(self.stop)

    @callback
    def stop(self):
        self.stopped = True
        self.cancel_retry()
        if self.task:
            self.task.cancel()

    @callback
    def signal(self, event):
        state = self.hass.states.get(self.cfg["source"])
        if not state or state.attributes.get("restored"):
            return
        value = modbus_value(state.state)
        if value is None or value == self.last_signal:
            return
        old, self.last_signal = self.last_signal, value
        if old is not None or value != "0":
            self.request()

    def cancel_retry(self):
        if self.retry:
            self.retry.cancel()
            self.retry = None

    def retry_once(self):
        if not self.pending and not self.retry and not self.stopped:
            # Keep the handle after firing until success or a new signal.
            self.retry = self.hass.loop.call_later(120, self.request, "retry")

    @callback
    def request(self, _now=None):
        if self.stopped:
            return
        if _now != "retry":
            self.cancel_retry()
        self.pending = True
        if not self.task or self.task.done():
            self.task = self.entry.async_create_background_task(
                self.hass, self.run(), "SystaTouch fault check"
            )

    async def run(self):
        c = self.entry.runtime_data
        while self.pending and not self.stopped and not c.stopping:
            await asyncio.sleep(max(1, self.next_allowed - monotonic()))
            if (
                c.staging
                or c.viewer
                or c.access.lock.locked()
                or c.access.pending
                or c.access.expires
                or c.read_task
            ):
                self.status = "deferred"
                await asyncio.sleep(30)
                continue
            self.pending = False
            self.next_allowed = monotonic() + 60
            try:
                async with c.access.lock:
                    result = await worker.read_snapshot(
                        self.entry.data[CONF_HOST],
                        self.entry.unique_id,
                        section="faults",
                        page_delay=self.options["page_delay_ms"] / 1000,
                        page_timeout=self.options["page_timeout_s"],
                    )
                    if self.stopped or c.stopping:
                        return
                    if not result.get("complete") or not (fields := sample(result)):
                        self.status = "partial"
                        self.retry_once()
                        continue
                    self.accept(result)
                    # Preserve both poll deadlines, last boiler timestamp and scan status.
                    data = c.data or {}
                    c.data = {
                        **data,
                        **fields,
                        "restored": sorted(
                            set(data.get("restored", [])) - FIELDS.keys()
                        ),
                    }
                    c.saved.update(fields)
                    c.cache.async_delay_save(
                        lambda: {
                            "identity": self.entry.unique_id,
                            "values": c.saved.copy(),
                        },
                        2,
                    )
                    c.async_update_listeners()
            except (protocol.DisplayError, OSError) as exc:
                self.status = type(exc).__name__
                if isinstance(
                    exc, (protocol.Busy, protocol.NavigationTimeout, OSError)
                ):
                    self.retry_once()
                _LOG.debug("Fault check: %s", self.status)

    @callback
    def accept(self, data):
        if self.stopped or not (fields := sample(data)):
            return
        self.cancel_retry()
        self.checked = now = data["last_read"]
        self.status = "complete"
        changes = observe(self.events, fields, now, self.cfg.get("remind", 0))
        if not changes:
            return
        self.store.async_delay_save(
            lambda: {"identity": self.entry.unique_id, "events": self.events}, 1
        )
        for kind, event in changes:
            title, check, manual = describe(
                event["field"], event["code"], self.cfg.get("nt")
            )
            channel = "Kessel" if event["field"] == "boiler_fault" else "Fühler"
            label = {
                "started": "Störung",
                "changed": "Codewechsel",
                "reminder": "Erinnerung",
                "cleared": "Entwarnung",
            }[kind]
            subject = f"SystaTouch · {label} · {channel} {event['code']}"
            body = [subject, dt.as_local(now).isoformat(timespec="seconds"), title]
            if kind == "cleared":
                body.append(
                    f"Seit erster Erkennung: {event['seconds'] // 60} min. Anzeige für {channel} wieder frei."
                )
            else:
                body.extend(
                    [
                        "Code am Gerät abgleichen und dem Fachbetrieb melden.",
                        f"Prüfung durch Fachbetrieb: {check}.",
                        manual,
                    ]
                )
            if self.cfg.get("measurements"):
                values = self.boiler
                if (
                    values.get("last_read")
                    and values.get("pressure") is not None
                    and not values.get("restored")
                ):
                    body.append(
                        f"Letzte Kesselwerte ({dt.as_local(values['last_read']).isoformat(timespec='seconds')})"
                    )
                    for key, name, unit in (
                        ("pressure", "Druck", "bar"),
                        ("flow_temp", "Vorlauf", "°C"),
                        ("return_temp", "Rücklauf", "°C"),
                    ):
                        if values.get(key) is not None:
                            body.append(f"{name} {values[key]} {unit}")
            message = "\n".join(body)
            self.hass.bus.async_fire(
                "systatouch_fault",
                dict(
                    event,
                    kind=kind,
                    entry_id=self.entry.entry_id,
                    observed=now.isoformat(),
                    title=subject,
                    message=message,
                ),
            )
            if (target := self.cfg.get("notify")) and (
                kind != "cleared" or self.cfg.get("recovery")
            ):
                self.entry.async_create_background_task(
                    self.hass, self.send(target, message), "SystaTouch notify"
                )

    async def send(self, target, message):
        try:
            if not self.hass.states.get(target):
                _LOG.warning("Configured SystaTouch notify entity is missing")
                return
            await self.hass.services.async_call(
                "notify",
                "send_message",
                {"entity_id": target, "message": message},
                blocking=True,
            )
        except Exception:  # noqa: BLE001 - isolate third-party notification services
            _LOG.exception("Could not send SystaTouch notification")
