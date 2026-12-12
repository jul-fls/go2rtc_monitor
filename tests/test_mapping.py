"""Registry contract tests with explicitly scoped fakes, not a HA runtime."""

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def mapping(monkeypatch):
    devices = {"one": SimpleNamespace(id="one"), "two": SimpleNamespace(id="two")}
    entities = {}
    registry = SimpleNamespace(
        async_get_entity_id=lambda domain, platform, unique: entities.get(unique)
    )
    device_module = types.ModuleType("homeassistant.helpers.device")
    device_module.async_entity_id_to_device = lambda hass, entity: devices.get(entity)
    helpers = types.ModuleType("homeassistant.helpers")
    helpers.device_registry = SimpleNamespace(
        async_get=lambda hass: SimpleNamespace(async_get=devices.get)
    )
    helpers.entity_registry = SimpleNamespace(async_get=lambda hass: registry)
    for name, module in {
        "homeassistant": types.ModuleType("homeassistant"),
        "homeassistant.helpers": helpers,
        "homeassistant.helpers.device": device_module,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    path = (
        Path(__file__).resolve().parents[1] / "custom_components/go2rtc_monitor/device_mapping.py"
    )
    spec = importlib.util.spec_from_file_location(
        "custom_components.go2rtc_monitor.mapping_contract", path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    entries = [
        SimpleNamespace(entry_id="a", data={"url": "http://first.invalid:5000"}),
        SimpleNamespace(entry_id="b", data={"url": "http://second.invalid:5000"}),
    ]
    hass = SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda domain: entries))
    return module, hass, entities, devices


def test_automatic_multiple_instances(mapping):
    module, hass, entities, devices = mapping
    entities.update({"a:camera:yard": "one", "b:camera:yard": "two"})
    assert (
        module.resolve_device(hass, {"url": "http://first.invalid:5000"}, "yard") is devices["one"]
    )
    assert (
        module.resolve_device(hass, {"url": "http://second.invalid:5000"}, "yard") is devices["two"]
    )
    assert (
        module.resolve_device(hass, {"url": "http://proxy.invalid", "frigate_entry": "b"}, "yard")
        is devices["two"]
    )
    assert module.resolve_device(hass, {"url": "http://unknown.invalid"}, "yard") is None


def test_manual_and_independent(mapping):
    module, hass, _, devices = mapping
    settings = {"association": "manual", "device_map": {"yard": "two"}}
    assert module.resolve_device(hass, settings, "yard") is devices["two"]
    assert module.resolve_device(hass, {**settings, "association": "independent"}, "yard") is None
    devices.pop("two")
    assert module.resolve_device(hass, settings, "yard") is None


def test_rename_keeps_stable_source_unique_id(mapping):
    module, hass, entities, devices = mapping
    settings = {"url": "http://first.invalid:5000"}
    entities["a:camera:yard"] = "one"
    assert module.resolve_device(hass, settings, "yard") is devices["one"]
    # Registry lookup is keyed by source unique ID, unrelated to the display name.
    devices["one"].name = "Renamed camera"
    assert module.resolve_device(hass, settings, "yard").name == "Renamed camera"
    entities.clear()
    assert module.resolve_device(hass, settings, "yard") is None
