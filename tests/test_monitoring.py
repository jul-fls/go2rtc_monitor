"""Reference scenarios, malformed data, classification, privacy and rate math."""

import copy
import json
from pathlib import Path

import pytest

from custom_components.go2rtc_monitor.grouping import frigate_groups, group_streams
from custom_components.go2rtc_monitor.parser import classify, parse_streams, remote_ip
from custom_components.go2rtc_monitor.statistics import RateTracker, build_snapshot

SALT = b"test-only-salt"


def reference(viewing=True):
    """Eight anonymous cameras, sixteen permanent Frigate consumers."""
    data = {}
    for index in range(8):
        for suffix in ("", "_low"):
            data[f"camera_{index}{suffix}"] = {
                "producers": [],
                "consumers": [
                    {
                        "id": 100 + len(data),
                        "format_name": "rtsp",
                        "protocol": "rtsp+tcp",
                        "remote_addr": "127.0.0.1:42000",
                        "user_agent": "FFmpeg Frigate/0.18.4",
                    }
                ],
            }
    if viewing:
        for index, count in ((0, 2), (1, 1), (2, 1)):
            for number in range(count):
                data[f"camera_{index}"]["consumers"].append(
                    {
                        "id": 200 + index * 10 + number,
                        "format_name": "webrtc",
                        "protocol": "ws+udp",
                        "remote_addr": "192.0.2.10:59752 prflx",
                        "user_agent": "Mozilla/5.0",
                    }
                )
    return data


@pytest.mark.parametrize("viewing,expected", [(True, 4), (False, 0)])
def test_reference(viewing, expected):
    streams = parse_streams(reference(viewing), SALT)
    groups = group_streams(streams, suffixes=["_low"])
    stats = build_snapshot(streams, groups, RateTracker().update(streams, 1), 2)
    assert len(groups) == 8
    assert stats.totals["sessions"] == expected
    assert stats.totals["webrtc"] == expected
    assert stats.totals["internal"] == 16
    assert stats.totals["clients"] == bool(expected)
    assert stats.cameras["camera_0"]["sessions"] == (2 if viewing else 0)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ({"format_name": "rtsp", "remote_addr": "192.0.2.10:8554"}, "rtsp"),
        ({"format_name": "rtsp", "remote_addr": "127.0.0.1:8554"}, "rtsp"),
        ({"format_name": "mp4", "protocol": "ws"}, "mse"),
        ({"format_name": "mp4", "protocol": "http"}, "other"),
        ({"format_name": "mse/fmp4"}, "mse"),
        ({"format_name": "webrtc"}, "webrtc"),
        ({"format_name": "rtsp", "user_agent": "FFmpeg Frigate/0.18.4"}, "internal"),
        ({"format_name": "rtsp", "user_agent": "ffmpeg", "remote_addr": "[::1]:10"}, "internal"),
        ({"format_name": "unfamiliar"}, "unknown"),
        ({}, "unknown"),
    ],
)
def test_classification(raw, expected):
    assert classify(raw) == expected


def test_exclusions():
    assert classify({"user_agent": "Backend Client"}, ["backend"]) == "internal"
    assert (
        classify({"remote_addr": "192.0.2.1:5"}, excluded_networks=["192.0.2.0/24"]) == "internal"
    )


@pytest.mark.parametrize(
    "address,expected",
    [
        ("192.0.2.10:59752 prflx", "192.0.2.10"),
        ("[2001:db8::1]:123 relay", "2001:db8::1"),
        ("2001:db8::1", "2001:db8::1"),
        ("[::ffff:192.0.2.10]:123", "192.0.2.10"),
        ("::ffff:192.0.2.10", "192.0.2.10"),
        ("192.0.2.1:123 forwarded 198.51.100.1", "192.0.2.1"),
        (None, None),
        ("garbage", None),
    ],
)
def test_addresses(address, expected):
    assert remote_ip(address) == expected


@pytest.mark.parametrize("payload", [[], None, "no", {"camera": []}, {"error": "denied"}])
def test_invalid(payload):
    with pytest.raises(ValueError, match="Invalid stream"):
        parse_streams(payload, SALT)


def test_incomplete_and_secrets():
    raw = {
        "camera": {
            "producers": [
                None,
                {
                    "source": "ffmpeg:rtsp://synthetic:secret@example.invalid",
                    "url": "secret",
                    "receivers": {"bad": 1},
                    "senders": [None],
                },
            ],
            "consumers": None,
        },
        "empty": None,
    }
    streams = parse_streams(raw, SALT)
    assert "secret" not in repr(streams)
    assert streams["empty"].consumers == ()
    assert parse_streams({}, SALT) == {}


def test_codec_allowlist():
    streams = parse_streams(
        {
            "cam": {
                "producers": [
                    {
                        "receivers": [
                            {"codec": {"codec_name": "h264", "codec_type": "video"}},
                            {"codec": {"codec_name": "synthetic-secret", "codec_type": "audio"}},
                        ]
                    }
                ]
            }
        },
        SALT,
    )
    assert streams["cam"].producers[0].codecs == (("video", "H264"),)


def test_inactive_configured_sources_are_not_active_producers():
    streams = parse_streams(
        {
            "cam": {
                "producers": [{"url": "rtsp://synthetic:secret@example.invalid"}],
                "consumers": None,
            }
        },
        SALT,
    )
    assert streams["cam"].producers == ()
    snapshot = build_snapshot(streams, group_streams(streams), RateTracker().update(streams, 1), 0)
    assert snapshot.cameras["cam"]["producers"] == 0
    assert snapshot.cameras["cam"]["stream_available"] is False


def test_frigate_grouping():
    configuration = {
        "cameras": {
            "yard": {
                "live": {"streams": {"High": "yard_hd", "Low": "yard_sd"}},
                "ffmpeg": {"inputs": [{"path": "rtsp://127.0.0.1:8554/yard_detect"}]},
            }
        }
    }
    groups = frigate_groups(configuration)
    assert groups == {"yard": ["yard_hd", "yard_sd", "yard_detect"]}
    assert group_streams({"yard_hd": None, "yard_sd": None}, groups) == {
        "yard": ["yard_hd", "yard_sd"]
    }
    assert group_streams({"odd": None, "odd_low": None}) == {"odd": ["odd"], "odd_low": ["odd_low"]}
    assert group_streams({"odd": None, "odd_low": None}, manual={"odd_low": "odd"}) == {
        "odd": ["odd", "odd_low"]
    }


def test_ambiguous_grouping():
    assert group_streams({"shared": None}, {"a": ["shared"], "b": ["shared"]}) == {
        "shared": ["shared"]
    }


def test_rate_lifecycle():
    tracker = RateTracker()

    def poll(identity, value, now):
        streams = parse_streams(
            {"cam": {"producers": [{"id": identity, "bytes_recv": value}]}}, SALT
        )
        return tracker.update(streams, now)["cam"]["incoming"]

    assert poll(1, 100, 1) is None
    assert poll(1, 600, 3) == 2000
    assert poll(1, 0, 4) is None
    assert poll(1, 100, 5) == 800
    assert poll(2, 1000000000, 6) is None
    assert tracker.update({}, 7) == {}
    assert poll(2, 1000000001, 8) is None
    tracker.clear()
    assert poll(2, 1000000002, 9) is None


def test_connection_and_global_ip_deduplication():
    raw = reference()
    raw["camera_0_low"]["consumers"].append(copy.deepcopy(raw["camera_0"]["consumers"][-1]))
    streams = parse_streams(raw, SALT)
    stats = build_snapshot(
        streams, group_streams(streams, suffixes=["_low"]), RateTracker().update(streams, 1), 3
    )
    assert stats.totals["sessions"] == 4
    assert stats.totals["clients"] == 1
    assert "192.0.2.10" not in repr(streams)
    assert "192.0.2.10" not in repr(stats)
    assert parse_streams(raw, b"other-salt") != streams


def test_added_and_removed_streams():
    for names in (("one",), ("one", "two"), ("two",), ()):
        streams = parse_streams(dict.fromkeys(names), SALT)
        snapshot = build_snapshot(
            streams, group_streams(streams), RateTracker().update(streams, 1), 0
        )
        assert set(snapshot.cameras) == set(names)


def test_alias_rates_and_track_counters_not_double_counted():
    def streams(value):
        raw = {
            "one": {
                "producers": [
                    {"id": 1, "bytes_recv": value, "receivers": [{"bytes_recv": 10000000}]}
                ],
                "consumers": [{"id": 2, "format_name": "webrtc", "bytes_send": value}],
            }
        }
        raw["alias"] = copy.deepcopy(raw["one"])
        return parse_streams(raw, SALT)

    tracker = RateTracker()
    tracker.update(streams(100), 1)
    sample = streams(200)
    snapshot = build_snapshot(sample, {"one": ["one", "alias"]}, tracker.update(sample, 2), 0)
    assert snapshot.totals["incoming"] == 800
    assert snapshot.totals["outgoing"] == 800
    assert snapshot.totals["viewer_outgoing"] == 800
    assert snapshot.totals["bytes_recv"] == 200
    assert snapshot.totals["bytes_send"] == 200
    assert snapshot.totals["sessions"] == 1


def test_translations_and_metadata():
    root = Path(__file__).resolve().parents[1] / "custom_components/go2rtc_monitor"
    english = json.loads((root / "strings.json").read_text())
    french = json.loads((root / "translations/fr.json").read_text(encoding="utf-8"))
    assert english["entity"]["sensor"].keys() == french["entity"]["sensor"].keys()
    assert json.loads((root / "manifest.json").read_text())["domain"] == "go2rtc_monitor"
