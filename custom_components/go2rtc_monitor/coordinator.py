"""One periodic streams GET per configured instance."""

import logging
from datetime import timedelta
from time import monotonic

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ApiError, AuthenticationError
from .const import DEFAULT_INTERVAL, DOMAIN
from .grouping import group_streams
from .statistics import RateTracker, build_snapshot

LOGGER = logging.getLogger(__name__)


class MonitorCoordinator(DataUpdateCoordinator):
    """Own sanitized snapshots and ephemeral rate state."""

    def __init__(self, hass, entry, client):
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=entry.options.get("interval", DEFAULT_INTERVAL)),
        )
        self.entry = entry
        self.client = client
        self.settings = {**entry.data, **entry.options}
        self.tracker = RateTracker()
        self.configured_groups = {}
        self.next_config_refresh = 0.0
        self.groups = {}

    async def _async_update_data(self):
        try:
            streams, response_time = await self.client.streams()
            now = monotonic()
            # Configuration changes do not require a HA restart. Never poll per entity.
            if now >= self.next_config_refresh:
                self.configured_groups = await self.client.camera_groups()
                self.next_config_refresh = now + 300
            self.groups = group_streams(
                streams,
                self.configured_groups,
                self.settings.get("stream_groups"),
                self.settings.get("suffixes", []),
            )
            rates = self.tracker.update(streams, now)
            return build_snapshot(streams, self.groups, rates, response_time)
        except AuthenticationError:
            self.tracker.clear()
            raise ConfigEntryAuthFailed("Authentication rejected") from None
        except ApiError:
            self.tracker.clear()
            raise UpdateFailed("Monitoring API unavailable") from None
