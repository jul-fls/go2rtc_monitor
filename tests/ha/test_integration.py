"""Real HA flows, devices, dynamic discovery, diagnostics and unloading."""

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.go2rtc_monitor.api import ApiError, AuthenticationError
from custom_components.go2rtc_monitor.const import DOMAIN
from custom_components.go2rtc_monitor.device_mapping import resolve_device
from custom_components.go2rtc_monitor.diagnostics import async_get_config_entry_diagnostics
from custom_components.go2rtc_monitor.parser import parse_streams

DATA = {
    "name": "Test monitor",
    "url": "http://example.invalid:5000",
    "installation": "frigate",
    "auth_type": "none",
    "verify_ssl": True,
}


async def setup_monitor(hass, options=None):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Test monitor", unique_id=DATA["url"], data=DATA, options=options or {}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.usefixtures("api")
async def test_setup_discovery_diagnostics_unload(hass):
    entry = await setup_monitor(hass)
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    sessions = next(e for e in entities if e.unique_id.endswith(":camera:yard:sessions"))
    assert hass.states.get(sessions.entity_id).state == "1"
    coordinator = entry.runtime_data
    assert len(coordinator.data.cameras) == 1
    with patch.object(
        coordinator.client, "streams", return_value=(parse_streams({"new": {}}, b"salt"), 1)
    ):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(sessions.entity_id).state == "unavailable"
    assert any(
        e.unique_id.endswith(":camera:new:sessions")
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    )
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert "example.invalid" not in str(diagnostics)
    assert "yard" not in str(diagnostics)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("api")
async def test_existing_frigate_device_multiple_instances(hass):
    devices, registry = dr.async_get(hass), er.async_get(hass)
    expected = None
    expected_owner = None
    for number in (1, 2):
        source = MockConfigEntry(
            domain="frigate",
            data={"url": DATA["url"] if number == 1 else "http://other.invalid:5000"},
        )
        source.add_to_hass(hass)
        device = devices.async_get_or_create(
            config_entry_id=source.entry_id,
            identifiers={("frigate", f"{source.entry_id}:yard")},
            name="Yard",
        )
        registry.async_get_or_create(
            "camera",
            "frigate",
            f"{source.entry_id}:camera:yard",
            config_entry=source,
            device_id=device.id,
        )
        if number == 1:
            expected = device
            expected_owner = source.entry_id
    assert resolve_device(hass, DATA, "yard").id == expected.id
    entry = await setup_monitor(hass)
    own = er.async_entries_for_config_entry(registry, entry.entry_id)
    linked = [entity for entity in own if ":camera:yard:" in entity.unique_id]
    assert linked and all(entity.device_id == expected.id for entity in linked)
    # Source ownership must remain unchanged, including on removal.
    assert devices.async_get(expected.id).config_entry_id == expected_owner
    assert expected_owner != entry.entry_id
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert devices.async_get(expected.id) is not None
    assert devices.async_get(expected.id).config_entry_id == expected_owner
    assert any(e.platform == "frigate" for e in er.async_entries_for_device(registry, expected.id))


@pytest.mark.usefixtures("api")
async def test_manual_other_integration_device(hass):
    source = MockConfigEntry(domain="demo")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("demo", "camera")}, name="Any camera"
    )
    entry = await setup_monitor(hass, {"association": "manual", "device_map": {"yard": device.id}})
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert all(e.device_id == device.id for e in entities if ":camera:yard:" in e.unique_id)


@pytest.mark.usefixtures("api")
async def test_network_failure_marks_api_off(hass):
    entry = await setup_monitor(hass)
    coordinator = entry.runtime_data
    with patch.object(coordinator.client, "streams", side_effect=ApiError("safe error")):
        await coordinator.async_refresh()
    assert not coordinator.last_update_success
    with (
        patch.object(coordinator.client, "streams", side_effect=ApiError("safe error")),
        pytest.raises(UpdateFailed),
    ):
        await coordinator._async_update_data()
    assert not coordinator.tracker.previous


@pytest.mark.usefixtures("api")
async def test_config_flow_duplicate_and_reconfigure(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["step_id"] == "preferences"
    with patch("custom_components.go2rtc_monitor.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"interval": 5, "association": "auto", "metrics": ["sessions"]}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    duplicate = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=DATA
    )
    assert duplicate["reason"] == "already_configured"
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    with patch.object(hass.config_entries, "async_reload", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**DATA, "name": "Renamed"}
        )
    assert result["reason"] == "reconfigure_successful"
    assert entry.title == "Renamed"


async def test_invalid_auth_flow(hass):
    with patch(
        "custom_components.go2rtc_monitor.api.ApiClient.streams",
        side_effect=AuthenticationError("safe"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}, data=DATA
        )
    assert result["errors"] == {"base": "invalid_auth"}


@pytest.mark.usefixtures("api")
async def test_options_grouping_manual_selection_and_reload(hass):
    entry = await setup_monitor(hass)
    source = MockConfigEntry(domain="demo")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("demo", "manual")}, name="Manual target"
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"interval": 10, "association": "manual", "metrics": ["sessions"]}
    )
    assert result["step_id"] == "groups"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"yard": "yard", "yard_low": "yard"}
    )
    assert result["step_id"] == "devices"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"yard": device.id}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 10
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert all(
        e.device_id == device.id
        for e in entities
        if ":camera:yard:" in e.unique_id and not e.disabled
    )


@pytest.mark.usefixtures("api")
async def test_reauthentication(hass):
    entry = await setup_monitor(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**DATA, "auth_type": "bearer", "token": "synthetic-token"}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data["token"] == "synthetic-token"
