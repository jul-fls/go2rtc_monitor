"""Viewing activity and passive availability indicators."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .const import BINARY_METRICS
from .entity import MonitorEntity, async_discover

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([MonitorBinarySensor(coordinator, None, "api_available")])
    async_discover(
        coordinator,
        async_add_entities,
        lambda camera: [MonitorBinarySensor(coordinator, camera, key) for key in BINARY_METRICS],
    )


class MonitorBinarySensor(MonitorEntity, BinarySensorEntity):
    """A disconnected idle stream is inactive, not proven faulty."""

    def __init__(self, coordinator, camera, metric):
        super().__init__(coordinator, camera, metric)
        if metric in {"api_available", "stream_available"}:
            self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        else:
            self._attr_icon = "mdi:eye" if metric == "watching" else "mdi:video"

    @property
    def is_on(self):
        return (
            self.coordinator.last_update_success
            if self.metric == "api_available"
            else self.values.get(self.metric)
        )
