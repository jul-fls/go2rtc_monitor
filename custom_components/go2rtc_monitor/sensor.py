"""Camera and instance measurements."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfDataRate, UnitOfInformation, UnitOfTime

from .const import CAMERA_METRICS, GLOBAL_METRICS
from .entity import MonitorEntity, async_discover

PARALLEL_UPDATES = 0
ICONS = {
    "sessions": "mdi:eye",
    "clients": "mdi:account-group",
    "webrtc": "mdi:video-wireless",
    "mse": "mdi:video",
    "rtsp": "mdi:lan-connect",
    "other": "mdi:connection",
    "unknown": "mdi:help-network",
    "internal": "mdi:server-network",
    "consumers": "mdi:network",
    "producers": "mdi:video-input-component",
    "incoming": "mdi:download-network",
    "outgoing": "mdi:upload-network",
    "viewer_outgoing": "mdi:upload-network",
    "video_codec": "mdi:video",
    "audio_codec": "mdi:music",
    "cameras": "mdi:camera",
    "streams": "mdi:video",
    "watched": "mdi:eye",
}


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([MonitorSensor(coordinator, None, key) for key in GLOBAL_METRICS])
    async_discover(
        coordinator,
        async_add_entities,
        lambda camera: [MonitorSensor(coordinator, camera, key) for key in CAMERA_METRICS],
    )


class MonitorSensor(MonitorEntity, SensorEntity):
    """Safe attributes: entity state only, no raw connection metadata."""

    def __init__(self, coordinator, camera, metric):
        super().__init__(coordinator, camera, metric)
        self._attr_icon = ICONS.get(metric, "mdi:chart-line")
        if metric in {"incoming", "outgoing", "viewer_outgoing"}:
            self._attr_device_class = SensorDeviceClass.DATA_RATE
            self._attr_native_unit_of_measurement = UnitOfDataRate.BITS_PER_SECOND
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_suggested_display_precision = 0
        elif metric == "response_time":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_suggested_display_precision = 1
        elif metric in {"bytes_recv", "bytes_send"}:
            self._attr_device_class = SensorDeviceClass.DATA_SIZE
            self._attr_native_unit_of_measurement = UnitOfInformation.BYTES
            # Sum of currently connected counters can decrease on disconnect.
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif metric not in {"video_codec", "audio_codec", "protocols"}:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if metric not in {"sessions", "clients", "webrtc"}:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        return self.values.get(
            self.metric,
            0
            if self.metric
            in {
                "sessions",
                "clients",
                "producers",
                "consumers",
                "webrtc",
                "mse",
                "rtsp",
                "other",
                "unknown",
                "internal",
            }
            else None,
        )
