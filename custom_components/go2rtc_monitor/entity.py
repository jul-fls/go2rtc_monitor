"""Shared entity lifecycle, naming and supported cross-integration linking."""

from urllib.parse import quote

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PRIMARY_METRICS
from .device_mapping import resolve_device


class MonitorEntity(CoordinatorEntity):
    """Attach helper entities directly, never claim ownership of source devices."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, camera, metric):
        super().__init__(coordinator)
        self.camera = camera
        self.metric = metric
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{'camera:' + quote(camera, safe='') if camera else 'instance'}:{metric}"
        self._attr_translation_key = metric
        enabled = coordinator.settings.get("metrics", PRIMARY_METRICS)
        self._attr_entity_registry_enabled_default = metric in enabled or (
            camera is None
            and metric in {"api_available", "sessions", "clients", "cameras", "streams"}
        )
        target = resolve_device(coordinator.hass, coordinator.settings, camera) if camera else None
        self.device_entry = target
        if target is None and not coordinator.settings.get("device_map", {}).get(camera):
            self._attr_device_info = self._own_device_info()

    def _own_device_info(self):
        entry = self.coordinator.entry
        identity = f"{entry.entry_id}:{self.camera}" if self.camera else entry.entry_id
        return DeviceInfo(
            identifiers={(DOMAIN, identity)},
            name=self.camera or entry.title,
            manufacturer="go2rtc",
            model="Stream monitor" if self.camera else "go2rtc Monitor",
        )

    @property
    def values(self):
        if not self.coordinator.data:
            return {}
        return (
            self.coordinator.data.cameras.get(self.camera, {})
            if self.camera
            else self.coordinator.data.totals
        )

    @property
    def available(self):
        if self.metric == "api_available":
            return True
        return super().available and (
            self.camera is None or self.camera in self.coordinator.data.cameras
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self.camera:
            self.async_on_remove(
                self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._registry_changed)
            )
            self.async_on_remove(
                self.hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, self._registry_changed)
            )
            self._relink()

    @callback
    def _registry_changed(self, event):
        # Source rename, deletion, recreation or registry move. Own updates converge.
        if event.data.get("entity_id") != self.entity_id:
            self._relink()

    @callback
    def _relink(self):
        target = resolve_device(self.hass, self.coordinator.settings, self.camera)
        if target is None:
            # Explicitly selected deleted devices leave entities unattached, avoiding
            # an accidental duplicate physical camera while waiting for remapping.
            if self.coordinator.settings.get("device_map", {}).get(self.camera):
                desired = None
            else:
                registry = dr.async_get(self.hass)
                own = self._own_device_info()
                if hasattr(registry, "async_get_or_create_from_info"):
                    target = registry.async_get_or_create_from_info(
                        config_entry_id=self.coordinator.entry.entry_id, device_info=own
                    )
                else:
                    target = registry.async_get_or_create(
                        config_entry_id=self.coordinator.entry.entry_id, **own
                    )
                desired = target.id
        else:
            desired = target.id
            self._attr_device_info = None
        registry = er.async_get(self.hass)
        entry_id = self.coordinator.entry.entry_id
        prefix = f"{entry_id}:camera:{quote(self.camera, safe='')}:"
        old_ids = set()
        # Disabled monitoring entities must move too, otherwise their orphan
        # independent device would remain visible after selecting a source.
        for current in er.async_entries_for_config_entry(registry, entry_id):
            if (
                current.platform == DOMAIN
                and current.unique_id.startswith(prefix)
                and current.device_id != desired
            ):
                if current.device_id:
                    old_ids.add(current.device_id)
                registry.async_update_entity(current.entity_id, device_id=desired)
        devices = dr.async_get(self.hass)
        own_identity = (DOMAIN, f"{entry_id}:{self.camera}")
        for old_id in old_ids:
            old = devices.async_get(old_id)
            if (
                old
                and own_identity in old.identifiers
                and not er.async_entries_for_device(registry, old_id)
            ):
                devices.async_remove_device(old_id)
        self.device_entry = target


@callback
def async_discover(coordinator, async_add_entities, factory):
    """Discover new cameras on every successful update, retain vanished IDs."""
    known = set()

    @callback
    def discover():
        if not coordinator.data:
            return
        new = set(coordinator.data.cameras) - known
        known.update(new)
        async_add_entities([entity for camera in sorted(new) for entity in factory(camera)])

    discover()
    coordinator.entry.async_on_unload(coordinator.async_add_listener(discover))
