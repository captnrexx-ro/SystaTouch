"""Manual, serialized parameter read. No arbitrary navigation service."""

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.access.enabled:
        async_add_entities([ReadButton(entry), BoilerButton(entry), EndButton(entry)])


class ReadButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "read_installation"
    _attr_icon = "mdi:refresh"

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = f"{entry.unique_id}_{self._attr_translation_key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.unique_id)})
        self.task = None

    def read(self):
        return self.entry.runtime_data.access.manual_read()

    async def async_press(self):
        if self.task is None or self.task.done():
            self.task = self.entry.async_create_background_task(
                self.hass,
                self.read(),
                "SystaTouch manual read",
            )


class BoilerButton(ReadButton):
    _attr_translation_key = "read_boiler"
    _attr_icon = "mdi:water-boiler"

    def read(self):
        return self.entry.runtime_data.access.read_boiler()


class EndButton(ReadButton):
    _attr_translation_key = "end_boiler"
    _attr_icon = "mdi:stop-circle-outline"

    def read(self):
        return self.entry.runtime_data.access.end_boiler()
