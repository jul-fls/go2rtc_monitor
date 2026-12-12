# Validation report

Date: 2026-12-13. Workstation: Windows, Python 3.14.0.

## Executed locally

| Check | Result |
| --- | --- |
| `python -m pytest -q` | 54 passed |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed |
| `python -m compileall -q custom_components scripts tests` | Passed |
| JSON parsing, translation key parity | Passed in tests |

The unit suite exercises real aiohttp HTTP calls to an ephemeral loopback server:
endpoint detection, 404 fallback, credentials, malformed responses, HTTP errors,
redirect rejection, network failure and response-size limits. This is not a request
to the user's Frigate instance.

Parsing/statistics tests cover the anonymized four-session/one-IP/sixteen-internal
scenario and its zero-viewer counterpart; MSE/RTSP/WebRTC/unknown classification;
IPv4/IPv6/mapped IPv4 and relay suffixes; explicit exclusions; incomplete fields;
codec allowlisting; grouping, ambiguity, additions/removals; resets/reconnections;
alias deduplication; connection/track byte separation and viewer bitrate.

Device-mapping contract tests use explicit lightweight registry fakes. They check
multi-instance scoping, manual/independent modes, source disappearance and stable
source IDs across display renames. They do **not** validate the actual HA runtime.

Pytest uses asyncio auto mode and function-scoped fixture loops so the HA plugin's
async fixtures are handled by pytest-asyncio. Pure async HTTP tests use
`asyncio.run`. No runtime aiohttp deprecation warnings remain in the suite.

The first Linux CI run supplied by the maintainer collected eight HA tests but
failed during async fixture setup in strict mode; none of those tests ran. Auto
mode corrects that setup configuration. The next supplied Linux run reports
**7 passed, 1 failed**: the remaining failure was a test assertion reading the
deprecated `DeviceEntry.config_entries` property. It now verifies the source's
`config_entry_id` before and after monitor removal using a fresh registry lookup.
A fresh CI run is required to confirm all eight pass. Manifest ordering is now checked
both directly and after rewriting publication metadata.

## Prepared, not executed successfully here

`tests/ha/` contains actual HA framework tests for setup, source linking, multiple
Frigate entries, manual association, discovery, failure handling, diagnostics,
configuration, duplicate prevention, reconfiguration, options reload,
reauthentication and removal without source deletion.

Installing `pytest-homeassistant-custom-component` on Python 3.14/Windows failed
while building HA's pinned `lru-dict` dependency because Microsoft C++ Build Tools
are absent. A Python 3.13 attempt could not resolve a supported complete native
dependency set. No Linux runtime was available in this task. Consequently the
framework suite is **not reported as passing**. The Linux GitHub workflow runs it
with `pytest --ha tests/ha`.

Hassfest and HACS checks are configured in GitHub Actions but have not run here.
The manifest repository/maintainer identity is configured for `jul-fls/go2rtc_monitor`;
see [PUBLISHING.md](PUBLISHING.md). Default-catalog branding is a separate release
step. Workflow files alone do not prove validation or Marketplace acceptance.

## Live acceptance still required

- Install on the user's actual HA; verify device page, room, names and metric IDs.
- Verify counts while opening/closing Advanced Camera Card views and preloads.
- Exercise authenticated Frigate/proxy TLS and cookie expiry in the real deployment.
- Check source device renames, disabling, deletion and monitor uninstall.
- Exercise a go2rtc restart and compare rates. Without a server boot identifier,
  an exact reuse of a connection ID with a higher counter cannot be distinguished
  perfectly from continuity; ordinary ID changes and counter resets are handled.
- Confirm current card rendering. Example syntax was checked against upstream docs,
  not against a live HA browser frontend.

## Final source tree

```text
.
├── custom_components/go2rtc_monitor/
│   ├── __init__.py
│   ├── manifest.json
│   ├── const.py
│   ├── api.py
│   ├── models.py
│   ├── parser.py
│   ├── grouping.py
│   ├── statistics.py
│   ├── coordinator.py
│   ├── config_flow.py
│   ├── device_mapping.py
│   ├── entity.py
│   ├── sensor.py
│   ├── binary_sensor.py
│   ├── diagnostics.py
│   ├── strings.json
│   └── translations/{en,fr}.json
├── tests/
│   ├── conftest.py
│   ├── test_monitoring.py
│   ├── test_api.py
│   ├── test_mapping.py
│   └── ha/{conftest.py,test_integration.py}
├── .github/
│   ├── workflows/validate.yml
│   └── ISSUE_TEMPLATE/{bug_report,feature_request}.yml
├── docs/
│   ├── README.fr.md
│   ├── ARCHITECTURE.md
│   ├── PUBLISHING.md
│   ├── VALIDATION.md
│   └── advanced-camera-card.yaml
├── scripts/prepare_release.py
├── hacs.json
├── pyproject.toml
├── README.md
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
├── LICENSE
└── .gitignore
```

Local tool downloads and caches are ignored and are not part of the integration.
