"""go2rtc Monitor integration."""

from homeassistant.const import Platform
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ApiClient
from .const import PRIMARY_METRICS
from .coordinator import MonitorCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass, entry):
    """Set up monitoring after testing the endpoint."""
    client = ApiClient(async_get_clientsession(hass), {**entry.data, **entry.options})
    coordinator = MonitorCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # Apply metric selection to integration-disabled entries, respecting explicit
    # user/device/config-entry disabling in the entity registry.
    registry = er.async_get(hass)
    selected = entry.options.get("metrics", PRIMARY_METRICS)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        metric = entity.unique_id.rsplit(":", 1)[-1]
        global_default = ":instance:" in entity.unique_id and metric in {
            "api_available",
            "sessions",
            "clients",
            "cameras",
            "streams",
        }
        enabled = metric in selected or global_default
        if enabled and entity.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
            registry.async_update_entity(entity.entity_id, disabled_by=None)
        elif not enabled and entity.disabled_by is None:
            registry.async_update_entity(
                entity.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    """HA removes platform listeners; never delete another integration's device."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(hass, entry, device_entry):
    """Allow removing only vanished devices owned by this integration."""
    owned = {
        identifier for identifier in device_entry.identifiers if identifier[0] == "go2rtc_monitor"
    }
    return bool(owned) and all(
        identifier[1]
        not in {entry.entry_id, *(f"{entry.entry_id}:{name}" for name in entry.runtime_data.groups)}
        for identifier in owned
    )
