"""Cold Core boot with a real config entry, cached data and an occupied display."""

import asyncio
import shutil
import tempfile
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

from homeassistant import bootstrap, core, loader
from homeassistant.config_entries import SOURCE_USER


async def run(folder):
    hass = core.HomeAssistant(folder)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"homeassistant": {"language": "de", "time_zone": "Europe/Berlin"}}, hass
    )
    from custom_components.systatouch import protocol, startup

    seen = []

    async def sample(*args, section, **kwargs):
        assert hass.state is core.CoreState.running
        seen.append(section)
        vals = {
            k: 1.0
            if k.endswith("_temp") or k in ("pressure", "hours", "starts")
            else "OK"
            for k in protocol.SECTION_KEYS[section]
        }
        return {**vals, "last_read": datetime.now(UTC), "complete": True}

    offsets = {
        "boiler": 0.12,
        "heating": 0.36,
        "water": 0.5,
        "system": 0.64,
        "installation": 0.8,
    }
    try:
        with (
            patch.object(protocol, "identify", return_value="test-identity"),
            patch.object(startup, "OFFSETS", offsets),
            patch.object(startup, "READ_WINDOW", 0.08),
            patch.object(startup.worker, "read_snapshot", side_effect=sample),
        ):
            flow = hass.config_entries.flow
            r = await flow.async_init("systatouch", context={"source": SOURCE_USER})
            r = await flow.async_configure(r["flow_id"], {"host": "192.168.1.10"})
            await hass.async_block_till_done()
            entry = r["result"]
            c = entry.runtime_data
            assert c.staging and not c.start_task and not seen
            await c.access.lock.acquire()
            await hass.async_start()
            await asyncio.sleep(0.2)
            assert not seen
            c.access.lock.release()
            await asyncio.wait_for(c.start_task, 4)
            assert c.startup["attempts"][0]["start_s"] > 0.2
            # All slots expired while the display was occupied.
            starts = [item["start_s"] for item in c.startup["attempts"]]
            assert all(b - a >= 0.07 for a, b in pairwise(starts)), starts
            assert c.startup["attempts"][-1]["result"] == "disabled"
            assert seen == ["boiler", "heating", "water", "system"], seen
            assert c.data["scan"] == "complete" and not c.staging
            assert c.startup["pending"] == []
            assert c.update_interval.total_seconds() > 0
            assert hass.states.get("sensor.systatouch_abfrage").state == "complete"
            await asyncio.sleep(2.2)
            disk = await startup.cache(hass, entry).async_load()
            assert not startup.restore(disk, "another-device")
            for invalid in ([], "bad", {"identity": entry.unique_id, "values": None}):
                assert startup.restore(invalid, entry.unique_id) == {}
            restored = startup.restore(disk, entry.unique_id)
            assert restored["last_read"] == c.data["last_read"]
            assert startup.KEYS <= restored.keys()
            assert all(restored[k] == c.data[k] for k in startup.KEYS)
            assert await hass.config_entries.async_unload(entry.entry_id)
            print(
                "OK real started event, display priority, four sessions and regular polling"
            )
    finally:
        await hass.async_stop()


with tempfile.TemporaryDirectory() as folder:
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "custom_components",
        Path(folder) / "custom_components",
    )
    asyncio.run(run(folder))
