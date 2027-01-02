"""Isolated HA Core smoke test. Use --live HOST for an actual read."""

import asyncio
import json
import shutil
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, patch

import yaml
from homeassistant import bootstrap, core, loader
from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import entity_registry

root = Path(__file__).resolve().parents[1]
dashboard = yaml.safe_load((root / "dashboard.yaml").read_text())
translations = [
    json.loads(path.read_text())["entity"]["sensor"]
    for path in (root / "custom_components" / "systatouch" / "translations").glob(
        "*.json"
    )
]


async def run(folder):
    hass = core.HomeAssistant(folder)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"homeassistant": {"language": "de", "time_zone": "Europe/Berlin"}}, hass
    )
    await hass.async_start()
    try:
        from custom_components.systatouch import protocol

        with ExitStack() as stack:
            demo = {
                "pressure": 0.4,
                "starts": 17,
                "hours": 33,
                "normal_temp": 20.0,
                "water_follows_heating": "Nein",
                "circulation_follows_water": "Ja",
                "complete": True,
            }
            host = "192.168.1.10"
            if sys.argv[1:2] == ["--live"]:
                host = sys.argv[2]
                from custom_components.systatouch import DEFAULTS

                stack.enter_context(patch.dict(DEFAULTS, diagnostic_mode=True))
                if "--stall" in sys.argv:
                    main_loop = asyncio.get_running_loop()
                    original = protocol.Trace.step

                    def delayed_main(trace, screen, now, reason=None):
                        original(trace, screen, now, reason)
                        if screen.stage == "route" and screen.step == 25 and not reason:
                            # Only the disposable test Core's loop sleeps.
                            main_loop.call_soon_threadsafe(time.sleep, 4.8)

                    stack.enter_context(
                        patch.object(protocol.Trace, "step", delayed_main)
                    )
            else:
                stack.enter_context(
                    patch.object(protocol, "identify", return_value="abcd12345678")
                )
                stack.enter_context(
                    patch.object(protocol, "read_snapshot", return_value=demo)
                )
            flow = hass.config_entries.flow
            if sys.argv[1:2] != ["--live"]:
                from urllib.parse import parse_qs, urlsplit

                for label in (b"SystaComfort-II", b"private"):
                    error = protocol.UnsupportedController(label, (b"V1.23", b"secret"))
                    with patch.object(protocol, "identify", side_effect=error):
                        f = await flow.async_init(
                            "systatouch", context={"source": SOURCE_USER}
                        )
                        f = await flow.async_configure(f["flow_id"], {"host": host})
                        assert f["step_id"] == error.step, f
                        fields = f["description_placeholders"]
                        body = parse_qs(urlsplit(fields["issue"]).query)["body"][0]
                        assert fields["report"] in body and "V1.23" in body
                        assert all(x not in body for x in (host, "private", "secret"))
                        f = await flow.async_configure(f["flow_id"], {})
                        assert f["step_id"] == "user"
                        with patch.object(
                            protocol, "identify", side_effect=TimeoutError
                        ):
                            f = await flow.async_configure(f["flow_id"], {"host": host})
                        assert f["errors"] == {"base": "cannot_connect"}
                        flow.async_abort(f["flow_id"])
                        assert not hass.config_entries.async_entries("systatouch")
            r = await flow.async_init("systatouch", context={"source": SOURCE_USER})
            assert r["type"] == "form"
            r = await flow.async_configure(r["flow_id"], {"host": host})
            assert r["type"] == "create_entry", r.get("errors")
            await hass.async_block_till_done()
            entry = r["result"]
            assert entry.state.value == "loaded", entry.state
            if sys.argv[1:2] != ["--live"]:
                from unittest.mock import Mock

                from custom_components.systatouch.display_api import Viewer

                async def chart(host, expected, screen):
                    assert entry.runtime_data.access.lock.locked()
                    assert not screen.choose(25, 1)
                    screen.result = {"state": "week", "kind": screen.kind, "rows": []}

                with patch.object(protocol, "_session", chart):
                    for kind in ("heat", "heat2", "heat3", "water", "pump"):
                        conn = Mock()
                        viewer = Viewer(entry, conn, 71, week=kind)
                        entry.runtime_data.viewer = viewer
                        await viewer.run()
                        events = [c.args[1] for c in conn.send_event.call_args_list]
                        assert [e["state"] for e in events] == ["starting", "week"]
                        assert (
                            events[-1]["kind"] == kind
                            and events[-1]["subscription"] == 71
                        )
                        assert entry.runtime_data.viewer is None
                        assert not entry.runtime_data.access.lock.locked()
                    async with entry.runtime_data.access.lock:
                        await Viewer(entry, conn, 72, week="pump").run()
                        assert conn.send_event.call_args.args[1]["state"] == "busy"
                print("OK week viewer, delivery, busy, release")
            entities = entity_registry.async_entries_for_config_entry(
                entity_registry.async_get(hass), entry.entry_id
            )
            from custom_components.systatouch.diagnostics import (
                async_get_config_entry_diagnostics,
            )
            from custom_components.systatouch.sensor import EXTRA, KEYS

            assert len(entities) == len(KEYS) == len(set(KEYS)) == 32
            assert all(e.entity_id.startswith("sensor.") for e in entities)
            assert len(translations) == 2 and all(
                set(t) == set(KEYS + EXTRA) for t in translations
            )
            referenced = {
                row["entity"] if isinstance(row, dict) else row
                for section in dashboard["views"][0]["sections"]
                for card in section["cards"]
                for row in card.get("entities", [])
            }
            assert referenced == {e.entity_id for e in entities}
            sensor = next(
                e.entity_id for e in entities if e.unique_id.endswith("_pressure")
            )
            assert sensor == "sensor.systatouch_kesseldruck"
            async with asyncio.timeout(175):
                while (
                    not entry.runtime_data.data
                    and not entry.runtime_data.last_exception
                ):
                    await asyncio.sleep(0.2)
            assert entry.runtime_data.last_update_success, (
                entry.runtime_data.last_exception
            )
            if sys.argv[1:2] != ["--live"]:
                assert (
                    hass.states.get(
                        "sensor.systatouch_warmwasser_nach_heizzeitprogramm"
                    ).state
                    == "Nein"
                )
                assert (
                    hass.states.get(
                        "sensor.systatouch_zirkulation_nach_warmwasserprogramm"
                    ).state
                    == "Ja"
                )
            print("Snapshot", entry.runtime_data.data)
            if sys.argv[1:2] == ["--live"]:
                diag = await async_get_config_entry_diagnostics(hass, entry)
                report = diag["attempts"][0]
                print("Diagnostics", json.dumps(report, ensure_ascii=False))
                if "--stall" in sys.argv:
                    assert report["ha_loop"]["max_lag_ms"] > 4500
                    assert report["worker_loop"]["max_lag_ms"] < 500
                    assert report["steps"][30]["step"] == 28
                    assert report["steps"][30]["ms"] < 2000
                assert entry.runtime_data.data["scan"] == "complete"
                assert all(
                    hass.states.get(e.entity_id).state not in ("unknown", "unavailable")
                    for e in entities
                ), [
                    e.entity_id
                    for e in entities
                    if hass.states.get(e.entity_id).state in ("unknown", "unavailable")
                ]
            assert host not in json.dumps(
                await async_get_config_entry_diagnostics(hass, entry)
            )
            state = hass.states.get(sensor)
            print(sensor, state.state, state.attributes)
            assert state.attributes["unit_of_measurement"] == "bar"
            assert state.attributes["device_class"] == "pressure"
            assert 0 <= float(state.state) < 10
            if sys.argv[1:2] != ["--live"]:
                import custom_components.systatouch as component

                slow = "sensor.systatouch_raumsoll_normal"
                initial = hass.states.get(slow)
                assert float(initial.state) == 20
                start = component.monotonic()
                with (
                    patch.object(component, "monotonic") as clock,
                    patch.object(protocol, "read_snapshot") as read,
                ):
                    for tick in range(1, 25):
                        clock.return_value = start + tick * 900
                        read.return_value = {
                            "pressure": 0.6,
                            "starts": 18,
                            "complete": True,
                        }
                        if tick == 24:
                            read.return_value["normal_temp"] = 21
                        await entry.runtime_data.async_refresh()
                        assert read.call_args.kwargs["boiler_only"] == (tick < 24)
                        assert float(hass.states.get(sensor).state) == 0.6
                        if tick < 24:
                            assert (
                                hass.states.get(slow).last_reported
                                == initial.last_reported
                            )
                            assert float(hass.states.get(slow).state) == 20
                    assert float(hass.states.get(slow).state) == 21
                    # The normal six-hour grid must survive partial readings.
                    partial = {"pressure": 0.6, "incomplete_page": "water_normal_temp"}
                    for tick, snapshot, full, pending in (
                        (48, partial, True, True),
                        (49, demo, True, False),
                        (50, demo, False, False),
                        (72, partial, True, True),
                        (73, partial, True, False),
                        (74, demo, False, False),
                        (96, demo, True, False),
                    ):
                        clock.return_value = start + tick * 900
                        read.return_value = (
                            dict(snapshot, normal_temp=21)
                            if snapshot is demo
                            else partial
                        )
                        await entry.runtime_data.async_refresh()
                        diag = await async_get_config_entry_diagnostics(hass, entry)
                        assert read.call_args.kwargs["boiler_only"] is not full
                        assert diag["full_retry_pending"] is pending
                        if tick in (48, 72, 73, 74):
                            assert not diag["full_complete"]
                            assert diag["incomplete_page"] == "water_normal_temp"
                            assert hass.states.get(slow).state == "unavailable"
                        else:
                            assert diag["last_complete_full"] and diag["full_complete"]
                            assert float(hass.states.get(slow).state) == 21
                    print("OK full retry, bounded partial retries and regular grid")
            with patch.object(
                protocol, "read_snapshot", side_effect=protocol.Busy("simulated")
            ):
                await entry.runtime_data.async_refresh()
                assert hass.states.get(sensor).state == "unavailable"
                if sys.argv[1:2] != ["--live"]:
                    assert float(hass.states.get(slow).state) == 21
            with patch.object(
                protocol, "read_snapshot", return_value={"pressure": 0.8}
            ):
                await entry.runtime_data.async_refresh()
                assert float(hass.states.get(sensor).state) == 0.8
                assert entry.runtime_data.data["scan"] == "partial"
                assert (
                    hass.states.get("sensor.systatouch_kesselstarts").state
                    == "unavailable"
                )
            assert await hass.config_entries.async_unload(entry.entry_id)
            # SystaPi #13: restarting before the LAN is up must not require
            # reinstalling the integration or produce a made-up value.
            with patch.object(
                protocol, "read_snapshot", side_effect=OSError("offline simulation")
            ):
                assert await hass.config_entries.async_setup(entry.entry_id)
                async with asyncio.timeout(5):
                    while not entry.runtime_data.last_exception:
                        await asyncio.sleep(0.05)
                assert hass.states.get(sensor).state == "unavailable"
            with patch.object(protocol, "read_snapshot", return_value=demo.copy()):
                await entry.runtime_data.async_refresh()
                assert float(hass.states.get(sensor).state) == 0.4
            if sys.argv[1:2] != ["--live"]:
                from probatio import to_field_list as convert

                options_flow = hass.config_entries.options
                form = await options_flow.async_init(entry.entry_id)
                assert form["type"] == "form", form
                fields = convert(form["data_schema"])
                assert {f["name"]: f["default"] for f in fields} == dict(
                    component.DEFAULTS, installer_enabled=False, fault_setup=False
                )
                invalid = dict(component.DEFAULTS, boiler_minutes=120, full_hours=1)
                form = await options_flow.async_configure(form["flow_id"], invalid)
                assert form["errors"]["full_hours"] == "interval_order"
                custom = {
                    "boiler_minutes": 17,
                    "full_hours": 2,
                    "retries": 1,
                    "page_delay_ms": 1200,
                    "page_timeout_s": 8,
                    "diagnostic_mode": True,
                }
                previous = entry.runtime_data
                with (
                    patch.object(
                        protocol,
                        "read_snapshot",
                        side_effect=[{"pressure": 0.5}, demo.copy()],
                    ) as read,
                    patch.object(component, "asyncio", new=AsyncMock()),
                ):
                    result = await options_flow.async_configure(form["flow_id"], custom)
                    assert result["type"] == "create_entry", result
                    await hass.async_block_till_done()
                    async with asyncio.timeout(5):
                        while (
                            entry.runtime_data is previous
                            or not entry.runtime_data.data
                        ):
                            await asyncio.sleep(0.05)
                    assert dict(entry.options) == custom
                    assert read.call_count == 2, read.call_count
                    assert read.call_args.kwargs == {
                        "boiler_only": False,
                        "report": read.call_args.kwargs["report"],
                        "page_delay": 1.2,
                        "page_timeout": 8,
                    }
                    assert (
                        1018
                        <= entry.runtime_data.update_interval.total_seconds()
                        <= 1020
                    )
                    diag = await async_get_config_entry_diagnostics(hass, entry)
                    assert [x["result"] for x in diag["attempts"]] == [
                        "partial",
                        "complete",
                    ]
                    assert diag["last_failure"]["result"] == "partial"
                    assert host not in json.dumps(diag)
                with (
                    patch.object(
                        component,
                        "monotonic",
                        return_value=component.monotonic() + 7200,
                    ),
                    patch.object(
                        protocol, "read_snapshot", return_value=demo.copy()
                    ) as read,
                ):
                    await entry.runtime_data.async_refresh()
                    assert not read.call_args.kwargs["boiler_only"]
                with patch.object(
                    protocol,
                    "read_snapshot",
                    side_effect=protocol.DisplayError("refused"),
                ) as read:
                    await entry.runtime_data.async_refresh()
                    assert read.call_count == 1
                    diag = await async_get_config_entry_diagnostics(hass, entry)
                    assert diag["last_failure"]["result"] == "DisplayError"
                    assert not diag["last_update_success"]
                print("OK options, validation, reload, retries, timing, diagnostics")
                running = threading.Event()
                closed = threading.Event()

                async def blocked(*args, **kwargs):
                    running.set()
                    try:
                        await asyncio.sleep(90)
                    finally:
                        closed.set()

                async with asyncio.timeout(5):
                    with patch.object(
                        protocol, "read_snapshot", side_effect=blocked
                    ) as read:
                        coordinator = entry.runtime_data
                        refresh = asyncio.create_task(coordinator.async_refresh())
                        while not running.is_set():
                            await asyncio.sleep(0.01)
                        other = asyncio.create_task(coordinator.async_refresh())
                        await asyncio.sleep(0.05)
                        assert read.call_count == 1
                        assert await hass.config_entries.async_unload(entry.entry_id)
                        assert closed.is_set()
                        await asyncio.gather(refresh, other, return_exceptions=True)
                        assert read.call_count == 1
                        print("OK concurrent refresh and unload during active read")
                from datetime import UTC, datetime

                from custom_components.systatouch import startup

                async def stages(fail):
                    seen = []

                    async def sample(*args, section, **kwargs):
                        seen.append(section)
                        if fail and section == "water" and seen.count(section) == 1:
                            raise protocol.NavigationTimeout("simulated")
                        vals = {
                            k: 1.0
                            if k.endswith("_temp")
                            or k in ("pressure", "hours", "starts")
                            else "OK"
                            for k in protocol.SECTION_KEYS[section]
                        }
                        return dict(vals, last_read=datetime.now(UTC), complete=True)

                    old = {"pressure": 1.8, "last_read": datetime.now(UTC)}
                    with (
                        patch.object(component, "CoreState"),
                        patch.object(
                            startup,
                            "OFFSETS",
                            {
                                "boiler": 0.25,
                                "heating": 0.35,
                                "water": 0.45,
                                "system": 0.55,
                                "installation": 0.65,
                            },
                        ),
                        patch.object(startup, "RETRY", (0.1, 0.2)),
                        patch.object(startup, "READ_WINDOW", 0.04),
                        patch.object(startup, "migrate", return_value=old),
                        patch.object(
                            startup.worker, "read_snapshot", side_effect=sample
                        ),
                        patch.object(startup, "restore", return_value={}),
                    ):
                        assert await hass.config_entries.async_setup(entry.entry_id)
                        c = entry.runtime_data
                        await asyncio.sleep(0.08)
                        assert c.staging and not seen
                        assert hass.states.get(sensor).attributes["systatouch_restored"]
                        assert float(hass.states.get(sensor).state) == 1.8
                        await asyncio.wait_for(c.start_task, 3)
                        assert not c.staging and c.data["scan"] == "complete", c.startup
                        assert c.data["restored"] == []
                        assert (
                            "systatouch_restored"
                            not in hass.states.get(sensor).attributes
                        )
                        assert len(seen) == 4 + int(fail) and seen.count(
                            "water"
                        ) == 1 + int(fail), seen
                        assert c.update_interval.total_seconds() > 0
                        assert await hass.config_entries.async_unload(entry.entry_id)
                    print(
                        "OK staged startup, restored flags, schedule, isolated retry",
                        seen,
                    )

                await stages(False)
                await stages(True)
            else:
                assert await hass.config_entries.async_unload(entry.entry_id)
            print(
                "OK setup, read, busy, partial recovery, offline startup, recovery and unload"
            )
    finally:
        await hass.async_stop()


with tempfile.TemporaryDirectory() as folder:
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "custom_components",
        Path(folder) / "custom_components",
    )
    asyncio.run(run(folder))
