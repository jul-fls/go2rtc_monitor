# go2rtc Monitor

Passive, local monitoring for [Home Assistant](https://www.home-assistant.io/),
using the REST API of [go2rtc](https://github.com/AlexxIT/go2rtc) or the go2rtc
instance bundled with [Frigate](https://docs.frigate.video/configuration/restream/).
Domain: `go2rtc_monitor`. License: MIT. [Documentation française](docs/README.fr.md).

This integration counts viewing **sessions**, not authenticated users. It can
attach its entities directly to existing Frigate camera devices, without modifying
Frigate, copying its device identifiers or taking ownership of its devices.

## Features

- UI setup, connection validation, options, reconfiguration and reauthentication.
- Multiple isolated instances, automatic endpoint detection, TLS verification on by default.
- HTTP Basic, Bearer and existing Frigate session-cookie authentication.
- One coordinator and one periodic stream-list GET per instance, shared by every entity.
- Frigate configuration discovery at setup and every five minutes; explicit stream grouping.
- Automatic Frigate device association scoped to the matching config entry;
  graphical manual selection of devices from any integration; independent devices.
- Dynamic stream discovery. Removed cameras become unavailable and recover under
  their existing entity IDs if they reappear. No HA restart is needed.
- Connection-aware bitrate calculations, global IP deduplication, French and English names.
- Allowlisted parsing and diagnostics. No camera URLs, source commands, user agents,
  client addresses or authentication material are exposed in entity attributes.

## Compatibility and status

Target minimum: **Home Assistant Core 2026.2**. The official helper-entity device
linking pattern also accommodates the single-owner device registry introduced in
2026.8. The implementation uses `Entity.device_entry`; it does not depend on device
merging. See [architecture and sources](docs/ARCHITECTURE.md).

The parser follows go2rtc **1.9.14**'s connection schema and the documented Frigate
REST endpoints. It tolerates missing optional fields and unknown formats. Newer
versions require the normal regression checks; a future release is not implicitly
certified. The local test report is in [VALIDATION.md](docs/VALIDATION.md).

This is a custom integration prepared for publication. It is **not listed or
accepted** in HACS / Marketplace. The repository is
[jul-fls/go2rtc_monitor](https://github.com/jul-fls/go2rtc_monitor); see
[publishing](docs/PUBLISHING.md) for the remaining release checks.

The go2rtc process managed internally by HA uses a private Unix socket, random
credentials and a restricted API. This mode is deliberately not accessed. Do not
enable an insecure debug API for this integration. A separately managed, securely
reachable go2rtc instance is supported.

## Installation

### Manual (available immediately)

1. Copy `custom_components/go2rtc_monitor` into your HA configuration directory:
   `/config/custom_components/go2rtc_monitor/`.
2. Restart Home Assistant once to discover the new integration.
3. Open **Settings → Devices & services → Add integration → go2rtc Monitor**.
4. Enter an instance name, installation type and base URL. Full documented
   `/api/streams` and `/api/go2rtc/streams` URLs are accepted and normalized too.
5. Choose authentication and leave certificate verification enabled unless you
   intentionally use an untrusted local certificate.
6. Choose polling interval (default 5 seconds), association mode and metrics.

No YAML is required to configure the integration. YAML below is optional dashboard
and automation configuration only.

### HACS / Marketplace custom repository (after publication)

Open HACS → menu → Custom repositories, paste the **actual published repository
URL** (`https://github.com/jul-fls/go2rtc_monitor`), choose **Integration**, then download go2rtc Monitor and restart HA. Follow
the UI setup above. There is no default-store listing to search for yet.

## Connections and authentication

| Installation | Base URL example | Monitoring path |
| --- | --- | --- |
| Frigate internal API | `http://frigate.example:5000` | `/api/go2rtc/streams` |
| Frigate authenticated API | `https://frigate.example:8971` | `/api/go2rtc/streams` |
| Standalone go2rtc | `http://go2rtc.example:1984` | `/api/streams` |
| Reverse proxy | `https://video.example/prefix` | Same path appended after prefix |

Automatic mode tries the standalone path first, and the Frigate path only on 404.
Authentication failures, invalid JSON and HTML login pages are reported as errors,
not silently treated as an empty instance. Redirects are rejected to prevent sending
credentials to an unintended endpoint; use the final API URL directly.

Frigate's native API uses a `frigate_token` cookie issued by its login mechanism.
Choose **Frigate session cookie** and paste the existing cookie value only. Cookie
expiry triggers reauthentication. This release intentionally makes no login POSTs,
refresh-token calls or stream mutations. Native username/password login renewal and
arbitrary proxy authentication headers are not supported. HTTP Basic is intended
for go2rtc or proxies that implement Basic, not Frigate's native login form. Use
HTTPS for credential-bearing connections. HA stores config-entry credentials in
its configuration storage: protect your HA backups.

## Grouping and device association

Open **Configure** to adjust polling, metrics, grouping and device mappings.

1. Select the Frigate integration entry explicitly if the monitor and Frigate
   integration use different base URLs or proxy aliases. Automatic matching uses
   exact normalized URLs, never a camera display name or host-only guess.
2. The grouping page contains one field per discovered stream. Give related
   streams the same physical-camera group name. Configuration discovered from
   Frigate's `cameras.*.live.streams` **values** and local RTSP input paths supplies
   defaults. Ambiguous shared streams remain independent until explicitly grouped.
3. The devices page lets you select an existing device for each group. Leave a
   selection empty for automatic association in automatic mode, or an independent
   device in manual mode. Independent mode ignores all device mappings.

Automatic association looks up Frigate's stable camera unique ID
`<config_entry_id>:camera:<camera_name>` in the entity registry, then resolves the
source device with `async_entity_id_to_device`. Camera entity IDs such as
`camera.yard_2` may be renamed without breaking this association. The group name
must match the Frigate configuration camera key for automatic association.

Suffix grouping is opt-in. For example, entering `_sub` groups an otherwise
unmapped `yard_sub` with `yard` only when `yard` exists. It is never assumed for
all installations. Frigate's first configured live stream is considered primary,
unless a stream has exactly the camera's name, which takes precedence. Other
variants are secondary; adjust the grouping if this does not describe your setup.

Source device/entity registry events re-evaluate links. Source names and areas
remain owned by their integration, with HA's native entity naming. Deleting a
manually selected device leaves its monitoring entities unassigned until you
choose a replacement. A missing automatic source falls back to an independent
monitor device. Unloading or removing the monitor never removes Frigate devices.
Disabled source entities do not stop passive API monitoring.

Options metric selection controls integration-enabled entities; explicit user
disabling is respected. The five core instance entities remain enabled. Other
entities can always be enabled individually in HA. Group renames create new
physical-camera identities: old entities remain unavailable for registry cleanup.

## Entities

Every camera group exposes the following sensors. Most secondary metrics are
disabled by default to limit Recorder writes.

| Metric | Meaning / unit |
| --- | --- |
| Viewing sessions | Recognized non-internal consumer connections |
| Distinct IP clients | Unique observable network peers of viewing sessions |
| WebRTC / MSE / RTSP / Other connections | Recognized external consumers per format |
| Unidentified connections | Unknown formats, excluded from the viewing estimate |
| Internal connections | Frigate or recognized local technical clients and exclusions |
| Total connections / Active producers | Deduplicated consumers / producers |
| Incoming / Outgoing bitrate | Producer receive / all consumer send rates, bit/s |
| Viewing bitrate | Recognized viewing consumer send rate, bit/s |
| Video codec / Audio codec | Allowlisted observed track codecs, unknown if absent |
| Protocols | Classified consumer formats currently present |
| Connected bytes received / sent | Snapshot sum for current connections, B |

Binary sensors: **Viewing active**, **Main stream active**, **Secondary stream
active** (unknown when no secondary exists), and **Stream available**. Availability
means at least one producer is connected. An idle on-demand camera may have no
producer while being perfectly healthy; this is not an active camera health probe.

The instance device exposes viewing/connection/producer counts, global bitrates,
camera and stream totals, number of cameras being viewed, API response time (ms)
and API connectivity. Global IP clients are deduplicated across all cameras.

Rates use monotonic elapsed time and stable connection IDs. First samples, new
connections, resets and samples after outages are unknown until a valid delta
exists. Disconnecting consumers cannot produce negative rates. Track byte counters
are never added to connection byte counters. Connected byte sums can decrease on
disconnect and use measurement semantics, not lifetime total-increasing semantics.

Packets, resolution, FPS and go2rtc version are not synthesized from this endpoint.
This release omits them rather than guessing values or fetching media.

## Counting limits and exclusion rules

`FFmpeg Frigate/…` user agents are internal. Other FFmpeg/go2rtc user agents are
internal when the observed peer is loopback. RTSP or loopback alone is not evidence
of internal traffic. MSE is recognized as `mse`, `mse/fmp4`, or go2rtc 1.9.x's
`mp4` over `ws`; plain HTTP MP4 is classified as another supported viewer format.
Unknown formats are counted separately.

Use the options fields for user-agent substring exclusions and client CIDR
exclusions for additional technical clients. These are explicit rules, not user
identity checks. Cross-stream connections with different IDs cannot reliably be
inferred from anonymized/missing metadata: inspect your deployment and exclude
its technical clients. The same connection ID is deduplicated across aliases.

One person can have multiple sessions. NAT can hide many people behind one IP.
Reverse proxies and TURN relays may expose the relay IP instead of the original
client; this integration counts the observable peer and does not trust forwarded
addresses as authenticated identity. Browser preloading and thumbnails can hold
connections open. Polling can miss sessions shorter than the interval. None of
these counters represent authenticated Home Assistant users.

## Dashboard and automation examples

Replace the example entity IDs with those in your HA entity registry. Translated
names, existing device names and user customizations affect generated entity IDs.

### Entities card

```yaml
type: entities
title: Yard viewing
entities:
  - sensor.yard_viewing_sessions
  - sensor.yard_distinct_ip_clients
  - binary_sensor.yard_viewing_active
```

### Sections view

```yaml
type: sections
title: Cameras
sections:
  - type: grid
    cards:
      - type: tile
        entity: sensor.yard_viewing_sessions
      - type: tile
        entity: binary_sensor.yard_viewing_active
```

### Advanced Camera Card

The existing card supports stock state labels for a simple dynamic overlay:

```yaml
type: custom:advanced-camera-card
cameras:
  - camera_entity: camera.yard
    live_provider: go2rtc
elements:
  - type: state-label
    entity: sensor.yard_viewing_sessions
    prefix: '👁 '
    style:
      bottom: 8px
      right: 12px
      top: auto
      left: auto
      transform: none
      color: white
      background: 'rgba(0,0,0,0.65)'
```

For a true dynamic **status bar**, use the card's current state triggers and
templated status-bar actions; see [the complete example](docs/advanced-camera-card.yaml).
No new frontend component is required. Card syntax is taken from upstream
documentation, not verified in a live browser. Older card versions may only support
the stock state-label example.

### Notify on start and end of viewing

```yaml
alias: Yard viewing changed
triggers:
  - trigger: state
    entity_id: binary_sensor.yard_viewing_active
    from: 'off'
    to: 'on'
  - trigger: state
    entity_id: binary_sensor.yard_viewing_active
    from: 'on'
    to: 'off'
actions:
  - action: persistent_notification.create
    data:
      title: Camera viewing
      message: "Yard viewing is now {{ trigger.to_state.state }}"
```

## Troubleshooting

- **Cannot connect:** verify the final base URL, proxy prefix, network reachability
  from HA and certificate chain. A login HTML page is not the monitoring endpoint.
- **Authentication rejected:** renew the supplied cookie/token or verify proxy
  Basic credentials. The unauthenticated Frigate port must not be internet-exposed.
- **Duplicate camera devices:** verify the chosen Frigate entry and group name;
  use manual selection if matching is ambiguous or a proxy alias differs.
- **Too many viewers:** examine preloading and technical clients, then add narrow
  exclusion rules. Do not exclude all RTSP if external RTSP viewers matter.
- **Unknown bitrate/codecs:** these fields require counters/track metadata from
  active connections. Open a stream, wait two polls and check again.
- **Removed camera still listed:** retained unavailable entities preserve history.
  Remove obsolete entities/devices through HA after confirming the stream is gone.
- Download integration diagnostics for safe count-only reporting. Never attach
  raw API responses or HA config-entry files to public issues.

## Development and security

Run `python -m pip install pytest aiohttp voluptuous ruff`, then `pytest`,
`ruff check .` and `ruff format --check .`. On a supported Linux environment install
`pytest-homeassistant-custom-component` and run `pytest --ha tests/ha` for actual HA
framework tests. GitHub Actions also defines Hassfest and HACS checks.

Read [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md),
[CHANGELOG.md](CHANGELOG.md) and [the validation report](docs/VALIDATION.md).
