"""Resolve existing devices by stable Frigate unique IDs and entry identity."""

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device import async_entity_id_to_device

from .api import normalize_url


def matching_frigate_entries(hass, settings):
    """Require exact normalized URL or an explicitly selected Frigate entry."""
    entries = hass.config_entries.async_entries("frigate")
    selected = settings.get("frigate_entry")
    if selected:
        return {entry.entry_id for entry in entries if entry.entry_id == selected}
    matches = set()
    for entry in entries:
        try:
            if normalize_url(entry.data.get("url", "")) == normalize_url(settings["url"]):
                matches.add(entry.entry_id)
        except ValueError:
            continue
    return matches


def resolve_device(hass, settings, camera):
    """No identifiers copied and no config entry ownership changed."""
    mode = settings.get("association", "auto")
    if mode == "independent":
        return None
    if device_id := settings.get("device_map", {}).get(camera):
        return dr.async_get(hass).async_get(device_id)
    if mode == "manual":
        return None
    registry = er.async_get(hass)
    devices = {}
    for entry_id in matching_frigate_entries(hass, settings):
        entity_id = registry.async_get_entity_id("camera", "frigate", f"{entry_id}:camera:{camera}")
        if entity_id:
            device = async_entity_id_to_device(hass, entity_id)
            if device is not None:
                devices[device.id] = device
    return next(iter(devices.values())) if len(devices) == 1 else None
