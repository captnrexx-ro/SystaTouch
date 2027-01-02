"""Expose only sensor entities, with one timestamp per shared read."""

from homeassistant.components.sensor import SensorDeviceClass as Class
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.sensor import SensorStateClass as State
from homeassistant.const import (
    EntityCategory,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, SLOW_KEYS, SystaEntry
from .faults import FIELDS
from .installer import BOILER_KEYS
from .installer import KEYS as INSTALLATION
from .pages import ROUTE

EXTRA = INSTALLATION + BOILER_KEYS + ("installation_read", "installation_status")

DIAGNOSTICS = (
    "mode",
    "probe_fault",
    "boiler_fault",
    "systaweb",
    "building_link",
    "sd_card",
    "software",
    "hardware",
    "base",
    "last_read",
    "scan",
)
KEYS = (
    "pressure",
    "flow_temp",
    "return_temp",
    "boiler_status",
    *(k for page in ROUTE for k in page.values),
    "last_read",
    "scan",
)


async def async_setup_entry(hass, entry: SystaEntry, async_add_entities):
    keys = KEYS + EXTRA if entry.runtime_data.access.enabled else KEYS
    async_add_entities(SystaSensor(entry, k) for k in keys)


class SystaSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry: SystaEntry, key: str):
        super().__init__(
            entry.runtime_data.access if key in EXTRA else entry.runtime_data
        )
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            name="SystaTouch",
            manufacturer="Paradigma",
            model="Compact C",
        )
        if key in DIAGNOSTICS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key.endswith("_temp") or key == "pressure":
            self._attr_device_class = (
                Class.PRESSURE if key == "pressure" else Class.TEMPERATURE
            )
            self._attr_native_unit_of_measurement = (
                UnitOfPressure.BAR if key == "pressure" else UnitOfTemperature.CELSIUS
            )
            self._attr_state_class = State.MEASUREMENT
            self._attr_suggested_display_precision = 1
        elif key in ("hours", "starts"):
            self._attr_state_class = State.TOTAL_INCREASING
            if key == "hours":
                self._attr_device_class = Class.DURATION
                self._attr_native_unit_of_measurement = UnitOfTime.HOURS
        elif key == "pump_phk":
            self._attr_native_unit_of_measurement = "%"
        elif key == "slope":
            self._attr_native_unit_of_measurement = "K/K"
        elif key in ("boiler_lift", "water_delta", "circulation_delta"):
            self._attr_native_unit_of_measurement = "K"
        elif key in ("preheat", "boiler_overrun", "boiler_min_runtime"):
            self._attr_device_class = Class.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.MINUTES
        elif key == "installation_status":
            self._attr_device_class = Class.ENUM
            self._attr_options = [
                "complete",
                "failed",
                "pending",
                "restore",
                "access",
                "paused",
            ]
        elif key in ("last_read", "installation_read"):
            self._attr_device_class = Class.TIMESTAMP
        elif key == "scan":
            self._attr_device_class = Class.ENUM
            self._attr_options = ["complete", "partial"]

    def _handle_coordinator_update(self):
        # Keep the original report time on boiler polls.
        if (
            self.translation_key in SLOW_KEYS
            and self.translation_key not in FIELDS
            and (
                not self.coordinator.last_update_success
                or (self.coordinator.data or {}).get("scope") == "boiler"
            )
        ):
            return
        super()._handle_coordinator_update()

    @property
    def extra_state_attributes(self):
        if self.translation_key in BOILER_KEYS:
            sample = self.coordinator.config.get("boiler_sample", {})
            return {
                "diagnostic_entry": self.coordinator.entry.entry_id
                if self.translation_key == "boiler_demand"
                else None,
                "diagnostic_until": self.coordinator.expires.isoformat()
                if self.coordinator.expires
                else None,
                "restore_required": bool(self.coordinator.needs_restore),
                "sampled_at": sample.get("sampled_at"),
                **(
                    {k: sample.get(k) for k in ("circuit_status", "pump_phk")}
                    if self.translation_key == "boiler_demand"
                    else {}
                ),
                "read_status": self.coordinator.boiler_status,
            }

        if self.translation_key == "water_target_temp":
            data = self.coordinator.data or {}
            if "water_target_temp" in data and data["water_target_temp"] is None:
                return {"warmwasser_gesperrt": True}
        if self.translation_key == "installation_status":
            return {
                "changes": self.coordinator.history[:10],
                "boiler_read_status": self.coordinator.boiler_status,
            }
        if self.translation_key == "scan" and self.coordinator.startup:
            return {
                "startup_pending": self.coordinator.startup.get("pending", []),
                "startup_running": self.coordinator.staging,
                "restored_count": len(
                    (self.coordinator.data or {}).get("restored", [])
                ),
            }
        if self.translation_key not in EXTRA and self.translation_key in (
            self.coordinator.data or {}
        ).get("restored", []):
            return {"systatouch_restored": True}
        if self.translation_key in FIELDS:
            monitor = self.coordinator.faults
            return {
                "checked_at": monitor.checked.isoformat() if monitor.checked else None,
                "history": [
                    e.copy()
                    for e in monitor.events
                    if e["field"] == self.translation_key
                ],
            }
        return None

    @property
    def available(self):
        if self.translation_key in BOILER_KEYS:
            return True
        if self.translation_key == "installation_status":
            return True
        if self.translation_key == "installation_read":
            return self.native_value is not None
        if self.translation_key == "water_target_temp":
            return self.translation_key in (self.coordinator.data or {})
        if self.translation_key in SLOW_KEYS:
            return self.native_value is not None
        return super().available and self.native_value is not None

    @property
    def native_value(self):
        if self.translation_key in BOILER_KEYS:
            return self.coordinator.config.get("boiler_sample", {}).get(
                self.translation_key
            )
        if self.translation_key == "installation_status":
            return self.coordinator.status
        return (self.coordinator.data or {}).get(self.translation_key)
