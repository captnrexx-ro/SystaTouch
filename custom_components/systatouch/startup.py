"""One independent session per section, anchored to HA's started event."""

import asyncio
import heapq
import logging
from datetime import UTC, datetime, timedelta
from time import monotonic

from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry
from homeassistant.helpers.storage import Store

from . import protocol, worker
from .faults import FIELDS as FAULT_FIELDS
from .faults import confirmed_pair

LOG = logging.getLogger(__name__)
OFFSETS = {
    "boiler": 30,
    "heating": 90,
    "water": 150,
    "system": 210,
    "installation": 300,
}
KEYS = frozenset().union(*protocol.SECTION_KEYS.values())
RETRY = (60, 120, 240)
READ_WINDOW = 35


def cache(hass, entry):
    return Store(
        hass,
        1,
        f"systatouch.readings.{entry.entry_id}",
        private=True,
        atomic_writes=True,
    )


def remember(c, values):
    # Never replace the most recent good reading with an unavailable state.
    if not values.get("last_read"):
        return
    c.saved.update({k: values[k] for k in KEYS if values.get(k) is not None})
    if "water_target_temp" in values and values["water_target_temp"] is None:
        c.saved.pop("water_target_temp", None)
    c.saved["last_read"] = values["last_read"].isoformat()
    c.cache.async_delay_save(
        lambda: {"identity": c.config_entry.unique_id, "values": c.saved.copy()}, 2
    )


def restore(data, identity):
    values = {}
    if (
        isinstance(data, dict)
        and data.get("identity") == identity
        and isinstance(data.get("values"), dict)
    ):
        for k, v in data.get("values", {}).items():
            if k in KEYS and isinstance(v, (str, float, int)):
                values[k] = v
            if k == "last_read" and isinstance(v, str):
                try:
                    ts = datetime.fromisoformat(v)
                    if ts.tzinfo:
                        values[k] = ts
                except ValueError:
                    pass
    return values


async def migrate(hass, entry):
    """First upgrade only. Read existing sensor history in HA's recorder pool."""
    if "recorder" not in hass.config.components:
        return {}
    from homeassistant.components.recorder import get_instance, history

    registry = entity_registry.async_get(hass)
    names = {
        registry.async_get_entity_id(
            "sensor", "systatouch", f"{entry.unique_id}_{k}"
        ): k
        for k in KEYS | {"last_read"}
    }
    names.pop(None, None)
    if not names:
        return {}

    def fetch():
        values = {}
        records = history.get_significant_states(
            hass, datetime.now(UTC) - timedelta(days=1), entity_ids=list(names)
        )
        for entity, rows in records.items():
            k = names[entity]
            for row in reversed(rows):
                v = row.state
                if v in ("unknown", "unavailable", ""):
                    continue
                try:
                    if k == "last_read":
                        v = datetime.fromisoformat(v)
                        if not v.tzinfo:
                            continue
                    elif k.endswith("_temp") or k == "pressure":
                        if row.attributes.get("unit_of_measurement") != (
                            "bar" if k == "pressure" else "°C"
                        ):
                            continue
                        v = float(v)
                    elif k in ("hours", "starts"):
                        v = int(v)
                except (TypeError, ValueError):
                    continue
                values[k] = v
                break
        return values

    return await get_instance(hass).async_add_executor_job(fetch)


async def attempt(entry, options, section):
    c = entry.runtime_data
    report = {}
    async with c.access.lock:
        try:
            await c.access.recover()
        except (protocol.DisplayError, OSError) as exc:
            c.access.record_failure(exc, False)
            raise
        result = await worker.read_snapshot(
            entry.data[CONF_HOST],
            entry.unique_id,
            section=section,
            boiler_only=section == "boiler",
            report=report,
            page_delay=options["page_delay_ms"] / 1000,
            page_timeout=options["page_timeout_s"],
        )
    c.reports[section] = [report]
    c.reports["latest"] = section
    report.update(
        scope=section,
        result="complete" if result.get("complete") else "partial",
        finished=result["last_read"].isoformat(),
    )
    return result, report


async def run(hass, entry, options, origin, resume):
    c = entry.runtime_data
    state = c.startup
    if not c.saved:
        try:
            async with asyncio.timeout(15):
                old = await migrate(hass, entry)
            if old:
                remember(c, old)
                c.async_set_updated_data({**c.data, **old, "restored": sorted(old)})
        except Exception as exc:  # noqa: BLE001 - optional history must not block live reads
            LOG.warning("SystaTouch history unavailable (%s)", type(exc).__name__)
            state["history_error"] = type(exc).__name__
    state["restored"] = len(c.data.get("restored", []))
    todo = [(delay, 0, name) for name, delay in OFFSETS.items()]
    heapq.heapify(todo)
    finished = set()
    while todo:
        due, number, name = heapq.heappop(todo)
        # A long display session may leave several overdue slots.
        earliest = max(origin + due, c.next_read_after)
        await asyncio.sleep(max(0, earliest - monotonic()))
        if c.stopping:
            return
        while c.access.lock.locked() or (c.viewer and not c.viewer.closed):
            await asyncio.sleep(1)
            if c.stopping:
                return
        start = monotonic()
        item = {
            "section": name,
            "due_s": due,
            "start_s": round(start - origin, 2),
            "attempt": number + 1,
            "result": "running",
        }
        state["attempts"].append(item)
        if name == "installation":
            a = c.access
            if not a.enabled or not a.config.get("password") or a.config.get("paused"):
                item["result"] = "disabled" if not a.enabled else "paused"
            elif a.update_interval is None:
                c.next_read_after = start + READ_WINDOW
                await a.async_request_refresh()
                item["result"] = a.status
            else:
                item["result"] = "not_due"
            item["seconds"] = round(monotonic() - start, 2)
            continue
        c.next_read_after = start + READ_WINDOW
        retry = True
        result = {}
        try:
            result, report = await attempt(entry, options, name)
            item.update(
                steps=len(report.get("steps", [])),
                max_gap_ms=report.get("max_gap_ms"),
                worker_lag_ms=report.get("worker_loop", {}).get("max_lag_ms"),
            )
            if result.get("complete") and protocol.SECTION_KEYS[name] <= result.keys():
                finished.add(name)
                item["result"] = "complete"
            else:
                item.update(result="partial", page=result.get("incomplete_page"))
        except (protocol.DisplayError, OSError) as exc:
            item["result"] = type(exc).__name__
            retry = isinstance(
                exc, (protocol.Busy, protocol.NavigationTimeout, OSError)
            )
        item["seconds"] = round(monotonic() - start, 2)
        if (
            name not in finished
            and retry
            and number < min(len(RETRY), options["retries"] + 1)
        ):
            # Leave the display free while waiting. First passes take precedence.
            later = round(monotonic() - origin + RETRY[number], 2)
            for slot in sorted(t for t, _, _ in todo):
                if slot - READ_WINDOW < later < slot + READ_WINDOW:
                    later = slot + READ_WINDOW
            heapq.heappush(todo, (later, number + 1, name))
            item["retry_s"] = later
        values = c.data.copy()
        fresh = {
            k: result[k]
            for k in protocol.SECTION_KEYS[name]
            if result.get(k) is not None or (k == "water_target_temp" and k in result)
        }
        if name == "boiler" and result.get("pressure") is not None:
            c.faults.boiler = result.copy()
        if name == "system":
            for key in FAULT_FIELDS:
                fresh.pop(key, None)
            if item["result"] == "complete":
                fresh.update(confirmed_pair(result, {}))
                c.faults.accept(result)
        if fresh:
            values.update(fresh, last_read=result["last_read"])
            values["restored"] = sorted(
                set(values["restored"]) - fresh.keys() - {"last_read"}
            )
            remember(c, {**fresh, "last_read": result["last_read"]})
        complete = finished == set(protocol.SECTIONS)
        values.update(
            scope="startup",
            scan="complete" if complete else "partial",
            complete=complete,
            full_complete=complete,
        )
        if complete:
            values["last_full"] = values["last_read"]
            c.last_complete_full = values["last_read"].isoformat()
        state["pending"] = sorted(set(protocol.SECTIONS) - finished)
        c.async_set_updated_data(values)
    state["finished_s"] = round(monotonic() - origin, 2)
    resume(origin)
