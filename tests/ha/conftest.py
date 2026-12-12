"""Fixtures using real Home Assistant on Linux."""

from unittest.mock import patch

import pytest

from custom_components.go2rtc_monitor.parser import parse_streams


@pytest.fixture(autouse=True)
def enable_integration(enable_custom_integrations):
    """Allow the integration under test."""


@pytest.fixture
def api():
    streams = parse_streams(
        {
            "yard": {
                "producers": [{"id": 1, "bytes_recv": 100}],
                "consumers": [{"id": 2, "format_name": "webrtc", "remote_addr": "192.0.2.1:5000"}],
            },
            "yard_low": {},
        },
        b"test-salt",
    )
    with (
        patch(
            "custom_components.go2rtc_monitor.api.ApiClient.streams", return_value=(streams, 1)
        ) as poll,
        patch(
            "custom_components.go2rtc_monitor.api.ApiClient.camera_groups",
            return_value={"yard": ["yard", "yard_low"]},
        ),
    ):
        yield poll
