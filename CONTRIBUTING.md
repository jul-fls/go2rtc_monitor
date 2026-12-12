# Contributing

Use Python 3.13+ for pure tests and the Python version required by the current HA
test plugin for framework tests. Install `pytest aiohttp voluptuous ruff`, then run:

```sh
pytest
ruff check .
ruff format --check .
```

On Linux, additionally install `pytest-homeassistant-custom-component` and run
`pytest --ha tests/ha`. Keep parsing and statistics independent of HA imports.
All network calls must be asynchronous, read-only and bounded. Preserve one
monitoring request per coordinator poll. Config discovery can be refreshed separately.

Add regression fixtures for new protocol formats and record their upstream source.
Never commit production responses, addresses, tokens, FFmpeg commands or camera
credentials. Use RFC 5737 / RFC 3849 example addresses and synthetic identities.
Keep English `strings.json`, `translations/en.json` and French translations aligned.

Do not copy source-integration identifiers into our device info or add our config
entry to another integration's device. Test source rename, deletion, manual mapping,
multiple instances and removal without source deletion when changing association.

Before a release, run the GitHub checks and the manual checklist in
`docs/README.fr.md`. Update `CHANGELOG.md` and `manifest.json` together.
