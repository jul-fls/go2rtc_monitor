# Architecture and upstream references

Reviewed 2026-12-13. No network request starts, creates, modifies or deletes media
streams. Authentication supplied by users is used only on GET requests.

## Data path

`ApiClient → parse_streams → group_streams → RateTracker → Snapshot → coordinator entities`

- `api.py`: bounded JSON responses, timeout, request-local auth, TLS, endpoint detection.
- `parser.py`, `models.py`: strict metadata allowlist, IP normalization and ephemeral HMACs.
- `grouping.py`: Frigate configuration associations, explicit overrides and opt-in suffixes.
- `statistics.py`: connection deltas, per-camera metrics and global peer union.
- `coordinator.py`: one streams request per update, optional configuration refresh every 300s.
- `device_mapping.py`: entry-scoped stable source IDs; never takes device ownership.
- `entity.py`: naming, registry event relinking, dynamic discovery and stale-device handling.
- `config_flow.py`: connection flows and UI options; no YAML setup path.
- `diagnostics.py`: count-only allowlist independent of raw API payloads.

The periodic API response timer measures the monitoring GET and parsing, not the
optional configuration refresh. Configuration failures gracefully fall back to
explicit/manual grouping. No version endpoint is assumed for Frigate.

## Device ownership decision

Home Assistant's [July 2025 helper-entity guidance](https://contributors.home-assistant.io/blog/2025/07/18/updated-pattern-for-helpers-linking-to-devices/)
specifies assigning `Entity.device_entry` to a source device. In
[Core 2026.8, devices became owned by a single config entry](https://contributors.home-assistant.io/blog/2026/07/21/device-registry-single-config-entry/).
The integration follows the helper pattern, does not add its config entry to the
source device, and does not put Frigate identifiers into its `device_info`.
It creates `DeviceInfo` only for its own instance and unassociated camera devices.

`async_entity_id_to_device` lives in `homeassistant.helpers.device`, not the device
registry module. Manual association uses the device registry's documented ID lookup.
Registry updates move only this integration's entity entries. Cleanup may remove
an orphan monitor camera device only after verifying its own namespaced identifier
and the absence of remaining entities. No source device is removed.

Stable camera group names form part of unique IDs, scoped by monitor entry ID.
Stream/group renames cannot be inferred reliably and intentionally create a new
identity. Deleted stream entities are retained unavailable to avoid history loss.

## Official sources

- [HA device registry](https://contributors.home-assistant.io/core/integrations/device-registry/)
- [HA entity model](https://developers.home-assistant.io/docs/entity/)
- [HA coordinator](https://contributors.home-assistant.io/core/integrations/fetching-data/)
- [HA config flows](https://contributors.home-assistant.io/core/integrations/config-flow/)
- [HA device helpers source](https://github.com/home-assistant/core/blob/dev/homeassistant/helpers/device.py)
- [Frigate integration camera source and stable IDs](https://github.com/blakeblackshear/frigate-hass-integration/blob/master/custom_components/frigate/camera.py)
- [Frigate streams endpoint and authentication](https://docs.frigate.video/integrations/api/go-2-rtc-streams-go-2-rtc-streams-get/)
- [Frigate restream configuration](https://docs.frigate.video/configuration/restream/)
- [go2rtc 1.9.14 connection JSON](https://github.com/AlexxIT/go2rtc/blob/v1.9.14/pkg/core/connection.go)
- [go2rtc codec JSON](https://github.com/AlexxIT/go2rtc/blob/v1.9.14/pkg/core/codec.go)
- [go2rtc inactive producer representation](https://github.com/AlexxIT/go2rtc/blob/v1.9.14/internal/streams/producer.go)
- [go2rtc MP4/MSE implementation](https://github.com/AlexxIT/go2rtc/blob/v1.9.14/internal/mp4/mp4.go)
- [go2rtc format matrix](https://github.com/AlexxIT/go2rtc/blob/master/pkg/README.md)
- [HA-managed go2rtc implementation](https://github.com/home-assistant/core/blob/dev/homeassistant/components/go2rtc/__init__.py)
- [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/)
- [HACS publishing](https://www.hacs.xyz/docs/publish/start/)
- [Advanced Camera Card status bar](https://github.com/dermotduffy/advanced-camera-card/blob/main/docs/configuration/status-bar.md)
- [Advanced Camera Card custom elements](https://github.com/dermotduffy/advanced-camera-card/blob/main/docs/configuration/elements/custom/README.md)
- [Advanced Camera Card templates](https://github.com/dermotduffy/advanced-camera-card/blob/main/docs/configuration/templates.md)

## Deliberate first-release limits

No HA-internal go2rtc access, active health probes, media requests, packet/FPS
inference, native Frigate login POST, automatic cookie refresh, custom frontend,
client-detail export or durable raw counter storage. No statistics claim user identity.
Connection graphs without identifiable technical clients require user exclusions.
Only immediate snapshot counters are available, not server-lifetime traffic totals.
