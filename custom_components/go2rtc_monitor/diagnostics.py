"""Diagnostics use an allowlist; never export config, names, URLs or addresses."""


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    totals = coordinator.data.totals if coordinator.data else {}
    return {
        "api_available": coordinator.last_update_success,
        "installation": coordinator.client.mode,
        "interval": coordinator.update_interval.total_seconds(),
        "counts": {
            key: totals.get(key)
            for key in (
                "cameras",
                "streams",
                "sessions",
                "clients",
                "internal",
                "producers",
                "consumers",
            )
        },
        "association": coordinator.settings.get("association", "auto"),
    }
