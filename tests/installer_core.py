"""Isolated options, cache and entity test. --live HOST prompts for a real code."""

import asyncio
import getpass
import json
import shutil
import sys
import tempfile
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import yaml
from homeassistant import bootstrap, core, loader
from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import entity_registry

ROOT = Path(__file__).resolve().parents[1]
LIVE = sys.argv[1:2] == ["--live"]


async def run(folder):
    hass = core.HomeAssistant(folder)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"homeassistant": {"language": "de", "time_zone": "Europe/Berlin"}}, hass
    )
    await hass.async_start()
    from custom_components.systatouch import installer, protocol
    from custom_components.systatouch.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    values = dict(
        zip(
            installer.KEYS,
            [35, 1.3, "Außentemperatur", 70, 20, 10, 2, 120, 0, 5, 5],
            strict=True,
        )
    )
    host = sys.argv[2] if LIVE else "192.0.2.1"
    pin = getpass.getpass("Code: ") if LIVE else "0037"
    calls = []

    async def simulate(host, identity, code, journal, **kwargs):
        calls.append(True)
        await journal(True)
        await journal(False)
        if code != pin:
            raise installer.AccessError("Rejected")
        return values.copy()

    try:
        with ExitStack() as stack:
            if not LIVE:
                stack.enter_context(
                    patch.object(protocol, "identify", return_value="test-identity")
                )
                stack.enter_context(
                    patch.object(installer, "read", side_effect=simulate)
                )
            stack.enter_context(
                patch.object(
                    protocol,
                    "read_snapshot",
                    return_value={"pressure": 1.8, "complete": True},
                )
            )
            flow = hass.config_entries.flow
            f = await flow.async_init("systatouch", context={"source": SOURCE_USER})
            result = await flow.async_configure(f["flow_id"], {"host": host})
            entry = result["result"]
            options = hass.config_entries.options
            await hass.async_block_till_done()
            f = await options.async_init(entry.entry_id)
            fid = f["flow_id"]
            form = await options.async_configure(fid, {"installer_enabled": True})
            assert form["step_id"] == "installer"
            form = await options.async_configure(fid, {"password": "x"})
            assert form["errors"]["password"] == "invalid_format"

            async def submit(password):
                wait = await options.async_configure(fid, {"password": password})
                assert wait["type"] == "progress", wait["type"]
                async with asyncio.timeout(360):
                    while True:
                        state = options._progress[fid].cur_step
                        if state["type"] == "progress_done":
                            break
                        await asyncio.sleep(0.1)
                return await options.async_configure(fid)

            if not LIVE:
                fail = await submit("0043")
                assert fail["errors"]["base"] == "not_verified"
                assert not entry.runtime_data.access.config.get("password")
            prior = entry.runtime_data
            done = await submit(pin)
            assert done["type"] == "create_entry", done.get("errors")
            await hass.async_block_till_done()
            async with asyncio.timeout(10):
                while entry.runtime_data is prior or not entry.runtime_data.data:
                    await asyncio.sleep(0.1)
            access = entry.runtime_data.access
            assert (
                not access.pending
                and access.enabled
                and access.config["password"] == pin
            )
            assert access.update_interval.total_seconds() > 86000
            assert "password" not in entry.options
            assert "password" not in json.dumps(
                await async_get_config_entry_diagnostics(hass, entry)
            )
            registry = entity_registry.async_entries_for_config_entry(
                entity_registry.async_get(hass), entry.entry_id
            )
            refs = {
                row
                for sec in yaml.safe_load((ROOT / "dashboard.yaml").read_text())[
                    "views"
                ][1]["sections"]
                for card in sec["cards"]
                for row in card.get("entities", [])
            }
            ids = {r.entity_id for r in registry}
            assert refs <= ids, refs - ids
            assert len(ids) == 54
            assert (
                hass.states.get("sensor.systatouch_anlagendaten_status").state
                == "complete"
            )
            print(
                "OK verified, reloaded, 54 entities, dashboard and diagnostics",
                access.data,
            )
            if not LIVE:
                assert len(calls) == 2
                demand = "sensor.systatouch_letzte_kesselanforderung"
                assert hass.states.get(demand).state == "unknown"
                sample = dict(
                    zip(
                        installer.BOILER_KEYS,
                        [
                            1,
                            5,
                            "Gasbrennwert Modula NT/III",
                            "Ein Heizung",
                            "Heizbetrieb",
                            100,
                        ],
                        strict=True,
                    )
                )
                before = (
                    access.config["when"],
                    access.data.copy(),
                    access.update_interval,
                )
                sample["sampled_at"] = "2026-12-31T08:08:50+00:00"
                async with access.lock:
                    await access.read_boiler()
                    assert access.boiler_status == "busy"
                with patch.object(installer, "read", return_value=sample) as read:
                    await hass.services.async_call(
                        "button",
                        "press",
                        {"entity_id": "button.systatouch_kesseldiagnose_lesen"},
                        blocking=True,
                    )
                    async with asyncio.timeout(5):
                        while access.boiler_status != "complete":
                            await asyncio.sleep(0.05)
                    assert (
                        read.await_count == 1
                        and read.await_args.kwargs["boiler"]
                        and read.await_args.kwargs["change"] is None
                    )
                assert before == (
                    access.config["when"],
                    access.data,
                    access.update_interval,
                )
                assert hass.states.get(demand).state == "Ein Heizung"
                stamp = hass.states.get(demand).attributes["sampled_at"]
                assert stamp == sample["sampled_at"]
                assert (
                    hass.states.get("sensor.systatouch_letzter_heizkreisstatus").state
                    == "Heizbetrieb"
                )
                assert (
                    hass.states.get(
                        "sensor.systatouch_letzte_pumpenansteuerung_phk"
                    ).state
                    == "100"
                )
                assert access.expires and read.await_args.kwargs["hold"]
                assert not read.await_args.kwargs["resume"]
                with patch.object(installer, "restore") as restore:
                    # An existing master is never switched back to Heizkreis.
                    await access.end_boiler()
                    restore.assert_not_awaited()
                    assert not access.expires and not access.timer

                    async def held(host, identity, code, journal, **kwargs):
                        if not kwargs["resume"]:
                            await journal(True)
                        return sample

                    with patch.object(installer, "read", side_effect=held) as diag:
                        await access.read_boiler()
                        assert access.pending and not access.needs_restore
                        old = access.expires
                        assert (
                            3590
                            < access.timer.when() - asyncio.get_running_loop().time()
                            <= 3600
                        )
                        await access.recover()
                        assert old == access.expires
                        await access.read_boiler()
                        assert diag.await_args.kwargs["resume"]
                        assert access.expires > old
                        await access.end_boiler(old)
                        restore.assert_not_awaited()
                        assert access.expires
                        access.touch()
                        access._arm(access.expires - timedelta(hours=2))
                        async with asyncio.timeout(5):
                            while access.expires or access.pending:
                                await asyncio.sleep(0.05)
                        restore.assert_awaited_once()
                        assert not access.pending and not access.timer
                        await access.read_boiler()
                        restore.side_effect = installer.RestoreError("offline")
                        await hass.services.async_call(
                            "button",
                            "press",
                            {"entity_id": "button.systatouch_kesseldiagnose_beenden"},
                            blocking=True,
                        )
                        async with asyncio.timeout(5):
                            while access.boiler_status != "restore":
                                await asyncio.sleep(0.05)
                        assert (
                            access.needs_restore
                            and (await access.store.async_load())["pending"]
                        )
                        restore.side_effect = None
                        await access.end_boiler()
                        assert not access.pending
                        await access.read_boiler()
                print(
                    "OK held role, refresh, original master, timeout, manual end, offline recovery"
                )
                with (
                    patch.object(
                        installer,
                        "read",
                        side_effect=protocol.NavigationTimeout("test"),
                    ),
                    patch.object(installer, "restore"),
                ):
                    await access.read_boiler()
                assert access.boiler_status == "failed" and access.status == "complete"
                assert hass.states.get(demand).attributes["sampled_at"] == stamp
                assert hass.states.get(demand).attributes["read_status"] == "failed"
                print(
                    "OK isolated boiler demand, timestamp, failed read and unchanged schedule"
                )
                await hass.services.async_call(
                    "button",
                    "press",
                    {"entity_id": "button.systatouch_anlagendaten_aktualisieren"},
                    blocking=True,
                )
                async with asyncio.timeout(12):
                    while len(calls) < 3 or access.active:
                        await asyncio.sleep(0.1)
                assert len(calls) == 3
                await access.journal(True)
                with patch.object(installer, "restore", return_value=None) as restore:
                    assert await hass.config_entries.async_reload(entry.entry_id)
                    async with asyncio.timeout(10):
                        while not entry.runtime_data.data:
                            await asyncio.sleep(0.05)
                    access = entry.runtime_data.access
                    restore.assert_awaited_once()
                    assert not access.pending
                    assert access.status == "complete"
                    assert access.data["slope"] == 1.3 and len(calls) == 3
                    assert hass.states.get(demand).attributes["sampled_at"] == stamp
                print("OK restored after reload, retained cache")

                # Simulate the cached nine-field snapshot from 0.6.1.
                legacy = {key: values[key] for key in installer.HEATING_KEYS}
                await access.save(snapshot=legacy, failed=False)
                assert await hass.config_entries.async_reload(entry.entry_id)
                access = entry.runtime_data.access
                async with asyncio.timeout(12):
                    while not access.data or access.active:
                        await asyncio.sleep(0.05)
                assert len(calls) == 4 and access.config["password"] == pin
                for field in ("water_delta", "circulation_delta"):
                    assert access.data[field] == 5
                assert await hass.config_entries.async_reload(entry.entry_id)
                access = entry.runtime_data.access
                await hass.async_block_till_done()
                assert access.data["water_delta"] == 5 and len(calls) == 4
                for suffix in ("warmwasser", "zirkulationspumpe"):
                    state = hass.states.get(
                        f"sensor.systatouch_schaltdifferenz_{suffix}"
                    )
                    assert (
                        float(state.state) == 5
                        and state.attributes["unit_of_measurement"] == "K"
                    )
                print("OK upgraded legacy cache once and retained access")

                from custom_components.systatouch.curve import Change

                await access.async_refresh()

                current = entry.runtime_data.data
                tested = "V2.20 25.01.22"

                async def edit(confirm, expired=False, *, warn=True, changed=False):
                    f = await options.async_init(entry.entry_id)
                    fid = f["flow_id"]
                    form = await options.async_configure(
                        fid, {"installer_enabled": True, "adjust": True}
                    )
                    assert form["step_id"] == "adjust", form
                    assert (
                        bool(form["description_placeholders"]["version_notice"]) == warn
                    )
                    form = await options.async_configure(
                        fid, {"field": "slope", "target": "2.2"}
                    )
                    assert form["errors"]["target"] == "invalid_target"
                    form = await options.async_configure(
                        fid, {"field": "slope", "target": "1,4"}
                    )
                    assert form["step_id"] == "confirm_change"
                    assert (
                        bool(form["description_placeholders"]["version_notice"]) == warn
                    )
                    if changed:
                        entry.runtime_data.data = dict(current, software="V2.21")
                        form = await options.async_configure(fid, {"confirm": True})
                        assert form["step_id"] == "confirm_change"
                        assert form["description_placeholders"]["version_notice"]
                    if expired:
                        with patch(
                            "custom_components.systatouch.config_flow.monotonic",
                            return_value=float("inf"),
                        ):
                            result = await options.async_configure(
                                fid, {"confirm": confirm}
                            )
                        return result["reason"]
                    result = await options.async_configure(fid, {"confirm": confirm})
                    if confirm:
                        async with asyncio.timeout(10):
                            while (
                                options._progress[fid].cur_step["type"]
                                != "progress_done"
                            ):
                                await asyncio.sleep(0.05)
                        result = await options.async_configure(fid)
                    return result["reason"]

                revised = values | {"slope": 1.4}

                async def act(*args, change=None, **kwargs):
                    if change:
                        assert access.history[0]["old"] == 1.3
                        assert access.history[0]["result"] == "unconfirmed"
                        assert access.config["failed"]
                    return values.copy() if reader.await_count == 1 else revised.copy()

                with patch.object(installer, "read", side_effect=act) as reader:
                    for software, restored in [
                        (None, []),
                        ("V2.21", []),
                        ("V2.20", []),
                        ("V2.20 26.01.22", []),
                        (tested, ["software"]),
                    ]:
                        entry.runtime_data.data = dict(
                            current, software=software, restored=restored
                        )
                        assert await edit(False) == "cancelled"
                    entry.runtime_data.data = dict(current, software=tested)
                    assert await edit(False, warn=False) == "cancelled"
                    assert await edit(False, warn=False, changed=True) == "cancelled"
                    entry.runtime_data.data = dict(current, software="V2.21")
                    assert await edit(True, expired=True) == "cancelled"
                    async with access.lock:
                        assert (
                            await access.apply_change(Change("slope", 1.3, 1.4))
                            == "blocked"
                        )
                    reader.assert_not_awaited()
                    assert await edit(True) == "verified"
                    assert reader.await_count == 3
                    print(
                        "OK confirmed software, advisory warning and permitted edit on untested firmware"
                    )
                    assert [
                        bool(x.kwargs.get("change")) for x in reader.await_args_list
                    ] == [False, True, False]
                    assert access.history[0]["result"] == "verified"
                    assert access.data["slope"] == 1.4
                    assert "adjust" not in entry.options
                    from homeassistant.helpers.template import Template

                    card = yaml.safe_load((ROOT / "dashboard.yaml").read_text())[
                        "views"
                    ][1]["sections"][-1]["cards"][-1]
                    content = Template(card["content"], hass).async_render()
                    assert (
                        "Steilheit" in content
                        and "bestätigt" in content
                        and "1.3 → 1.4" in content
                    ), content
                plan = Change("slope", 1.4, 1.3)
                with patch.object(installer, "read", return_value=values) as reader:
                    assert await access.apply_change(plan) == "stale"
                    reader.assert_awaited_once()
                plan = Change("slope", 1.3, 1.4)
                with patch.object(
                    installer,
                    "read",
                    side_effect=[values, revised, revised | {"preheat": 130}],
                ):
                    assert await access.apply_change(plan) == "mismatch"
                    assert access.history[0]["actual"] == 1.4
                    assert access.history[0]["differences"] == {"preheat": 130}
                with patch.object(
                    installer, "read", side_effect=[revised, TimeoutError()]
                ) as reader:
                    back = Change("slope", 1.4, 1.3)
                    assert await access.apply_change(back) == "unconfirmed"
                    assert await access.apply_change(back) == "blocked"
                    assert reader.await_count == 2
                    assert not access.retry_pending
                    assert (await access.log_store.async_load())[0][
                        "result"
                    ] == "unconfirmed"
                print(
                    "OK one-off changes, cancellation, stale values, mismatch, interruption"
                )

                async def reload_access():
                    assert await hass.config_entries.async_reload(entry.entry_id)
                    async with asyncio.timeout(10):
                        while not entry.runtime_data.data:
                            await asyncio.sleep(0.05)
                    reloaded = entry.runtime_data.access
                    assert reloaded.config.get("password") == pin
                    return reloaded

                timeout = protocol.NavigationTimeout("test")
                timeout.read_phase = "access"
                with patch.object(installer, "read", side_effect=timeout) as failed:
                    await access.async_refresh()
                    assert (
                        access.retry_pending
                        and access.update_interval.total_seconds() == 300
                    )
                    assert access.last_failure["phase"] == "access"
                    access = await reload_access()
                    assert (
                        access.retry_pending
                        and 0 < access.update_interval.total_seconds() <= 300
                    )
                    await access.async_refresh()
                    assert (
                        not access.retry_pending
                        and access.update_interval.total_seconds() == 86400
                    )
                    assert failed.await_count == 2
                    assert all(
                        c.args[2] == pin and c.kwargs["change"] is None
                        for c in failed.await_args_list
                    )
                    assert (await access.store.async_load())["password"] == pin
                with patch.object(installer, "read", return_value=values):
                    await access.async_refresh()
                diag = (await async_get_config_entry_diagnostics(hass, entry))[
                    "installation"
                ]
                assert diag["status"] == "complete"
                assert diag["last_failure"]["reason"] == "NavigationTimeout"
                assert "test" not in json.dumps(diag)
                await access.journal(True)
                with (
                    patch.object(
                        installer, "restore", side_effect=installer.RestoreError()
                    ),
                    patch.object(protocol, "read_snapshot") as reader,
                ):
                    await entry.runtime_data.async_refresh()
                    assert access.pending and not entry.runtime_data.last_update_success
                    assert access.status == "restore"
                    assert access.last_failure["phase"] == "restore"
                    assert not access.last_update_success
                    reader.assert_not_awaited()
                with patch.object(installer, "restore", return_value=None):
                    await entry.runtime_data.async_refresh()
                    assert not access.pending and entry.runtime_data.last_update_success
                print("OK timed retry, diagnostic history and restoration barrier")
                with patch.object(
                    installer, "read", side_effect=installer.AccessError()
                ) as failed:
                    await access.async_refresh()
                    assert (
                        access.status == "paused" and access.config["password"] == pin
                    )
                    access = await reload_access()
                    assert access.status == "paused"
                    await access.async_refresh()
                    assert not access.retry_pending
                    failed.assert_awaited_once()
                    assert (
                        hass.states.get("sensor.systatouch_heizkurve_steilheit").state
                        == "unavailable"
                    )
                    assert (
                        hass.states.get("sensor.systatouch_anlagendaten_status").state
                        == "paused"
                    )
                    assert (
                        hass.states.get("sensor.systatouch_kesseldruck").state
                        != "unavailable"
                    )
                with patch.object(installer, "read", return_value=values) as resumed:
                    await hass.services.async_call(
                        "button",
                        "press",
                        {"entity_id": "button.systatouch_anlagendaten_aktualisieren"},
                        blocking=True,
                    )
                    async with asyncio.timeout(12):
                        while access.status != "complete":
                            await asyncio.sleep(0.05)
                    resumed.assert_awaited_once()
                    assert resumed.await_args.args[2] == pin
                    assert not access.config["paused"]
                with patch.object(
                    installer, "read", side_effect=[values, installer.AccessError()]
                ) as writer:
                    assert (
                        await access.apply_change(Change("slope", 1.3, 1.4))
                        == "unconfirmed"
                    )
                    assert access.status == "paused"
                    assert not access.retry_pending
                    access = await reload_access()
                    assert (
                        await access.apply_change(Change("slope", 1.3, 1.4))
                        == "blocked"
                    )
                    await access.async_refresh()
                    assert writer.await_count == 2
                    assert "password" not in json.dumps(
                        await async_get_config_entry_diagnostics(hass, entry)
                    )
                print(
                    "OK saved code across reload, bounded retries, pause, manual resume and no write replay"
                )
            f = await options.async_init(entry.entry_id)
            result = await options.async_configure(
                f["flow_id"], {"installer_enabled": False}
            )
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            async with asyncio.timeout(10):
                while (
                    entry.runtime_data.access is access or not entry.runtime_data.data
                ):
                    await asyncio.sleep(0.1)
            assert not entry.runtime_data.access.enabled
            assert not await entry.runtime_data.access.store.async_load()
            assert await hass.config_entries.async_unload(entry.entry_id)
            print("OK disabled and credential removed")
    finally:
        await hass.async_stop()


with tempfile.TemporaryDirectory() as folder:
    shutil.copytree(ROOT / "custom_components", Path(folder) / "custom_components")
    asyncio.run(run(folder))
