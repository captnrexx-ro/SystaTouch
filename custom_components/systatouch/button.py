"""Manual, serialized parameter read. No arbitrary navigation service."""

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.access.enabled:
        async_add_entities([ReadButton(entry)])


class ReadButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "read_installation"
    _attr_icon = "mdi:refresh"

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = f"{entry.unique_id}_read_installation"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.unique_id)})
        self.task = None

    async def async_press(self):
        if self.task is None or self.task.done():
            self.task = self.entry.async_create_background_task(
                self.hass,
                self.entry.runtime_data.access.manual_read(),
                "SystaTouch manual read",
            )
