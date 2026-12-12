"""UI configuration, reconfiguration, reauthentication and graphical mappings."""

import ipaddress

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ApiClient, ApiError, AuthenticationError, normalize_url
from .const import ALL_METRICS, DEFAULT_INTERVAL, DOMAIN, PRIMARY_METRICS
from .grouping import group_streams


def connection_schema(defaults):
    """Keep secrets in masked GUI fields; no credentials in URLs."""
    schema = {}
    for key, default in (("name", "go2rtc Monitor"), ("url", "http://")):
        schema[vol.Required(key, default=defaults.get(key, default))] = str
    schema[vol.Required("installation", default=defaults.get("installation", "auto"))] = (
        selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=["auto", "frigate", "standalone"], translation_key="installation"
            )
        )
    )
    schema[vol.Required("auth_type", default=defaults.get("auth_type", "none"))] = (
        selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=["none", "basic", "bearer", "frigate_cookie"], translation_key="auth_type"
            )
        )
    )
    for key in ("username", "password", "token"):
        schema[vol.Optional(key, default=defaults.get(key, ""))] = selector.TextSelector(
            selector.TextSelectorConfig(
                type=selector.TextSelectorType.PASSWORD
                if key != "username"
                else selector.TextSelectorType.TEXT
            )
        )
    schema[vol.Required("verify_ssl", default=defaults.get("verify_ssl", True))] = bool
    return vol.Schema(schema)


def preferences_schema(hass, defaults):
    """All polling and classification settings have UI controls."""
    entries = [{"value": "", "label": "Automatic / Automatique"}] + [
        {"value": entry.entry_id, "label": entry.title}
        for entry in hass.config_entries.async_entries("frigate")
    ]
    return vol.Schema(
        {
            vol.Required("interval", default=defaults.get("interval", DEFAULT_INTERVAL)): vol.All(
                vol.Coerce(int), vol.Range(min=2, max=3600)
            ),
            vol.Required(
                "association", default=defaults.get("association", "auto")
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=["auto", "manual", "independent"], translation_key="association"
                )
            ),
            vol.Optional(
                "frigate_entry", default=defaults.get("frigate_entry", "")
            ): selector.SelectSelector(selector.SelectSelectorConfig(options=entries)),
            vol.Required(
                "metrics", default=defaults.get("metrics", PRIMARY_METRICS)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=ALL_METRICS, multiple=True, translation_key="metrics"
                )
            ),
            vol.Optional("suffixes", default=defaults.get("suffixes", [])): selector.TextSelector(
                selector.TextSelectorConfig(multiple=True)
            ),
            vol.Optional(
                "excluded_agents", default=defaults.get("excluded_agents", [])
            ): selector.TextSelector(selector.TextSelectorConfig(multiple=True)),
            vol.Optional(
                "excluded_networks", default=defaults.get("excluded_networks", [])
            ): selector.TextSelector(selector.TextSelectorConfig(multiple=True)),
        }
    )


async def validate_connection(hass, data):
    """Return normalized settings only after a successful monitoring GET."""
    data = dict(data)
    data["url"] = normalize_url(data["url"])
    for key in ("username", "password", "token"):
        if any(c in data.get(key, "") for c in ("\r", "\n")):
            raise ValueError("Invalid credentials")
    if data.get("auth_type") == "basic" and not data.get("username"):
        raise ValueError("Missing username")
    if data.get("auth_type") == "basic" and ":" in data.get("username", ""):
        raise ValueError("Invalid username")
    if data.get("auth_type") in {"bearer", "frigate_cookie"} and not data.get("token"):
        raise ValueError("Missing token")
    client = ApiClient(async_get_clientsession(hass), data)
    await client.streams()
    data["installation"] = client.mode
    # Do not keep irrelevant old authentication material.
    if data.get("auth_type") != "basic":
        data.pop("password", None)
        data.pop("username", None)
    if data.get("auth_type") not in {"bearer", "frigate_cookie"}:
        data.pop("token", None)
    return data


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure independent instances without YAML."""

    VERSION = 1

    def __init__(self):
        self.pending = {}
        self.edit_entry = None

    async def async_step_user(self, user_input=None):
        errors = {}
        defaults = self.edit_entry.data if self.edit_entry else {}
        if user_input is not None:
            try:
                self.pending = await validate_connection(self.hass, user_input)
                unique = self.pending["url"]
                for entry in self._async_current_entries():
                    if (
                        entry.entry_id != (self.edit_entry.entry_id if self.edit_entry else None)
                        and entry.unique_id == unique
                    ):
                        return self.async_abort(reason="already_configured")
                if self.edit_entry:
                    return self.async_update_reload_and_abort(
                        self.edit_entry,
                        data=self.pending,
                        unique_id=unique,
                        title=self.pending["name"],
                    )
                await self.async_set_unique_id(unique)
                self._abort_if_unique_id_configured()
                return await self.async_step_preferences()
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except ApiError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_input"
            defaults = user_input
        return self.async_show_form(
            step_id="user", data_schema=connection_schema(defaults), errors=errors
        )

    async def async_step_preferences(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                for network in user_input.get("excluded_networks", []):
                    ipaddress.ip_network(network)
            except ValueError:
                errors["base"] = "invalid_network"
            else:
                return self.async_create_entry(
                    title=self.pending["name"], data=self.pending, options=user_input
                )
        return self.async_show_form(
            step_id="preferences",
            data_schema=preferences_schema(self.hass, user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input=None):
        self.edit_entry = self._get_reconfigure_entry()
        return await self.async_step_user(user_input)

    async def async_step_reauth(self, entry_data):
        self.edit_entry = self._get_reauth_entry()
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlow()


class OptionsFlow(config_entries.OptionsFlowWithReload):
    """Graphical stream grouping and association to any existing camera device."""

    def __init__(self):
        self.pending = {}
        self.streams = {}
        self.configured = {}

    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                for network in user_input.get("excluded_networks", []):
                    ipaddress.ip_network(network)
                self.pending = {**self.config_entry.options, **user_input}
                client = ApiClient(
                    async_get_clientsession(self.hass), {**self.config_entry.data, **self.pending}
                )
                self.streams, _ = await client.streams()
                self.configured = await client.camera_groups()
                return await self.async_step_groups()
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except ApiError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_network"
        return self.async_show_form(
            step_id="init",
            data_schema=preferences_schema(self.hass, user_input or self.config_entry.options),
            errors=errors,
        )

    async def async_step_groups(self, user_input=None):
        if user_input is not None:
            self.pending["stream_groups"] = {
                key: value.strip() for key, value in user_input.items() if value.strip()
            }
            return await self.async_step_devices()
        groups = group_streams(
            self.streams,
            self.configured,
            self.pending.get("stream_groups"),
            self.pending.get("suffixes", []),
        )
        defaults = {stream: camera for camera, names in groups.items() for stream in names}
        return self.async_show_form(
            step_id="groups",
            data_schema=vol.Schema(
                {vol.Required(name, default=defaults[name]): str for name in sorted(self.streams)}
            ),
        )

    async def async_step_devices(self, user_input=None):
        if user_input is not None:
            self.pending["device_map"] = user_input
            return self.async_create_entry(title="", data=self.pending)
        groups = group_streams(
            self.streams,
            self.configured,
            self.pending.get("stream_groups"),
            self.pending.get("suffixes", []),
        )
        if self.pending.get("association") == "independent":
            self.pending["device_map"] = {}
            return self.async_create_entry(title="", data=self.pending)
        fields = {}
        for camera in sorted(groups):
            default = self.pending.get("device_map", {}).get(camera)
            key = (
                vol.Optional(camera, description={"suggested_value": default})
                if default
                else vol.Optional(camera)
            )
            fields[key] = selector.DeviceSelector()
        return self.async_show_form(step_id="devices", data_schema=vol.Schema(fields))
