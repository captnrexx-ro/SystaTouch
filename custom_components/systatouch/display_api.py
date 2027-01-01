"""HA admin-only subscription. Tie ownership to one websocket and subscription."""

import asyncio
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend
from homeassistant.components import websocket_api as ws
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback

from . import protocol
from .display import Live
from .explore import Explorer
from .week import PLANS, Week

URL = "/systatouch-static/display-0100b3.js"


async def register(hass):
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL, str(Path(__file__).with_name("display-card.js")), False)]
    )
    frontend.add_extra_js_url(hass, URL)
    ws.async_register_command(hass, subscribe)
    ws.async_register_command(hass, navigate)
    ws.async_register_command(hass, diagnosis)


def resolve(hass, msg):
    entries = [
        e
        for e in hass.config_entries.async_entries("systatouch")
        if e.state == ConfigEntryState.LOADED
        and (not msg.get("entry_id") or e.entry_id == msg["entry_id"])
    ]
    return entries[0] if len(entries) == 1 else None


class Viewer:
    def __init__(self, entry, conn, sub, explore=False, week=None):
        self.entry = entry
        self.conn = conn
        self.sub = sub
        self.screen = (
            Week(self.send, week)
            if week
            else (Explorer if explore else Live)(self.send)
        )
        self.closed = False
        self.task = None

    def send(self, data):
        if not self.closed:
            if data["state"] in ("page", "unknown", "explore"):
                data = {**data, "menu": self.entry.runtime_data.menu.observe(data)}
                coordinator = self.entry.runtime_data
                if coordinator.menu.dirty:
                    coordinator.menu.dirty = False
                    coordinator.menu_store.async_delay_save(
                        coordinator.menu.snapshot, 1
                    )
            self.conn.send_event(self.sub, {**data, "subscription": self.sub})

    @callback
    def close(self):
        self.closed = True
        if self.task and not self.task.done():
            self.task.cancel()

    async def run(self):
        coordinator = self.entry.runtime_data
        access = coordinator.access
        reason = "closed"
        try:
            if access.lock.locked() or access.needs_restore or coordinator.stopping:
                reason = "busy"
                return
            async with access.lock:
                self.send({"state": "starting"})
                async with asyncio.timeout(300):
                    await protocol._session(
                        self.entry.data["host"], self.entry.unique_id, self.screen
                    )
                if isinstance(self.screen, Week):
                    reason = "incomplete"
                    if self.screen.result:
                        self.send(self.screen.result)
                        self.closed = True
        except protocol.Busy:
            reason = "busy"
        except TimeoutError:
            reason = "expired" if self.screen.expired else "timeout"
        except (protocol.DisplayError, OSError):
            reason = "failed"
        finally:
            if coordinator.viewer is self:
                coordinator.viewer = None
            self.send({"state": reason})


@ws.websocket_command(
    {
        "type": "systatouch/display",
        vol.Optional("explore"): bool,
        vol.Optional("week"): vol.In(tuple(PLANS)),
        vol.Optional("entry_id"): str,
    }
)
@ws.require_admin
@callback
def subscribe(hass, connection, msg):
    entry = resolve(hass, msg)
    if entry is None:
        connection.send_error(
            msg["id"], "not_found", "SystaTouch nicht eindeutig verfügbar"
        )
        return
    c = entry.runtime_data
    if (
        c.access.needs_restore
        or c.stopping
        or c.access.lock.locked()
        or (c.viewer and not c.viewer.task.done())
    ):
        connection.send_error(
            msg["id"], "busy", "Display belegt. Bitte später erneut versuchen."
        )
        return
    viewer = Viewer(
        entry, connection, msg["id"], msg.get("explore", False), msg.get("week")
    )
    c.viewer = viewer
    connection.subscriptions[msg["id"]] = viewer.close
    connection.send_result(msg["id"])
    viewer.task = entry.async_create_background_task(
        hass, viewer.run(), "SystaTouch live display"
    )


@ws.websocket_command(
    {
        "type": "systatouch/navigate",
        vol.Optional("entry_id"): str,
        vol.Required("subscription"): int,
        vol.Required("revision"): int,
        vol.Required("target"): int,
    }
)
@ws.require_admin
@callback
def navigate(hass, connection, msg):
    entry = resolve(hass, msg)
    viewer = entry.runtime_data.viewer if entry else None
    if (
        not viewer
        or viewer.closed
        or viewer.conn is not connection
        or viewer.sub != msg["subscription"]
        or not viewer.screen.choose(msg["target"], msg["revision"])
    ):
        connection.send_error(
            msg["id"], "stale", "Seite hat sich geändert. Bitte erneut wählen."
        )
        return
    entry.runtime_data.access.touch()
    connection.send_result(msg["id"])


@ws.websocket_command(
    {
        "type": "systatouch/diagnosis",
        vol.Required("entry_id"): str,
        vol.Required("action"): vol.In(("read", "end")),
    }
)
@ws.require_admin
@callback
def diagnosis(hass, connection, msg):
    entry = resolve(hass, msg)
    if (
        not entry
        or not entry.runtime_data.access.enabled
        or entry.runtime_data.stopping
    ):
        connection.send_error(msg["id"], "unavailable", "Diagnose nicht verfügbar")
        return
    access = entry.runtime_data.access
    action = access.end_boiler if msg["action"] == "end" else access.read_boiler
    entry.async_create_background_task(hass, action(), "SystaTouch diagnostics")
    connection.send_result(msg["id"])
