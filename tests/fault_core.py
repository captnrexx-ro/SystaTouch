"""Local HA instance with simulated Modbus, S-Touch and notify target."""

import asyncio
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from homeassistant import bootstrap, core, loader
from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import entity_registry


async def run(folder):
    h = core.HomeAssistant(folder)
    loader.async_setup(h)
    h.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"homeassistant": {"language": "de", "time_zone": "Europe/Berlin"}}, h
    )
    await h.async_start()
    from custom_components.systatouch import protocol
    from custom_components.systatouch.faults import FIELDS

    source = "sensor.modbus_fault"
    target = "notify.local_sink"
    h.states.async_set(source, "no_error")
    h.states.async_set(target, "unknown")
    sent = []
    events = []
    reads = []

    @core.callback
    def capture(call):
        sent.append(call.data["message"])

    h.services.async_register("notify", "send_message", capture)

    @core.callback
    def record(event):
        events.append(event.data["kind"])

    h.bus.async_listen("systatouch_fault", record)
    fields = dict(FIELDS, complete=True)

    async def read(host, identity, **kw):
        reads.append(kw.get("section", "regular"))
        if kw.get("section"):
            return fields.copy()
        return dict(fields, pressure=1.5, flow_temp=45)

    try:
        with (
            patch.object(protocol, "identify", return_value="abcd12345678"),
            patch.object(protocol, "read_snapshot", side_effect=read),
        ):
            flow = h.config_entries.flow
            f = await flow.async_init("systatouch", context={"source": SOURCE_USER})
            f = await flow.async_configure(f["flow_id"], {"host": "192.168.1.10"})
            entry = f["result"]

            async def ready():
                await h.async_block_till_done()
                async with asyncio.timeout(6):
                    while not entry.runtime_data.data:
                        await asyncio.sleep(0.05)

            await ready()
            options = h.config_entries.options
            f = await options.async_init(entry.entry_id)
            f = await options.async_configure(f["flow_id"], {"fault_setup": True})
            assert f["step_id"] == "faults", f
            f = await options.async_configure(
                f["flow_id"],
                {
                    "source": source,
                    "notify": target,
                    "nt": True,
                    "recovery": True,
                    "measurements": True,
                    "interval": 15,
                    "remind": 0,
                },
            )
            assert f["type"] == "create_entry", f
            await ready()
            c = entry.runtime_data
            m = c.faults
            assert not m.task and not events
            state = entity_registry.async_get(h).async_get_entity_id(
                "sensor", "systatouch", entry.unique_id + "_boiler_fault"
            )
            original = (c.data["last_read"], c.data["last_full"], c.update_interval)

            async def trigger(v):
                m.next_allowed = 0
                h.states.async_set(source, v)
                await asyncio.sleep(0.05)
                await asyncio.wait_for(m.task, 4)
                await h.async_block_till_done()
                assert original == (
                    c.data["last_read"],
                    c.data["last_full"],
                    c.update_interval,
                )

            fields.update(boiler_fault="E:34")
            await trigger("12")
            assert h.states.get(state).state == "E:34"
            assert (
                events == ["started"]
                and len(sent) == 1
                and "Gebläse" in sent[0]
                and "1.5 bar" in sent[0]
            ), (events, sent)
            n = len(reads)
            for s in ("unavailable", "unknown", "12"):
                h.states.async_set(source, s)
                await asyncio.sleep(0.01)
            assert not m.pending and len(reads) == n
            fields.update(complete=False, boiler_fault="----")
            await trigger("13")
            assert events == ["started"] and h.states.get(state).state == "E:34"
            assert m.retry and not m.retry.cancelled()
            m.retry.cancel()
            m.next_allowed = 0
            m.request("retry")
            await asyncio.wait_for(m.task, 4)
            assert m.retry.cancelled() and events == ["started"]
            c.full_retry_pending = True
            await c.async_refresh()
            assert (
                c.data["boiler_fault"] == "E:34" and c.saved["boiler_fault"] == "E:34"
            )
            assert events == ["started"]
            original = (c.data["last_read"], c.data["last_full"], c.update_interval)
            fields["complete"] = True
            await trigger("no_error")
            assert events == ["started", "cleared"] and len(sent) == 2
            assert h.states.get(state).attributes["history"][0]["end"]
            assert m.retry is None
            await asyncio.sleep(1.2)
            assert await h.config_entries.async_reload(entry.entry_id)
            await ready()
            c = entry.runtime_data
            m = c.faults
            assert m.events[0]["end"] and len(sent) == 2
            async with c.access.lock:
                m.next_allowed = 0
                h.states.async_set(source, "14")
                await asyncio.sleep(1.2)
                assert m.status == "deferred" and reads.count("faults") == 4
            assert await h.config_entries.async_unload(entry.entry_id)
            assert m.stopped
            print(
                "OK simulated Modbus, isolated notify, fault-only read, partial, recovery, timing and lock",
                reads,
            )
    finally:
        await h.async_stop()


with tempfile.TemporaryDirectory() as folder:
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "custom_components",
        Path(folder) / "custom_components",
    )
    asyncio.run(run(folder))
