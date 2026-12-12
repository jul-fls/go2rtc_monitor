"""Parse go2rtc connections using a strict field allowlist."""

import hashlib
import hmac
import ipaddress
import re

from .models import Connection, Stream

KNOWN_CODECS = {
    "H264",
    "H265",
    "HEVC",
    "AV1",
    "VP8",
    "VP9",
    "MJPEG",
    "JPEG",
    "AAC",
    "OPUS",
    "PCMA",
    "PCMU",
    "PCM_ALAW",
    "PCM_MULAW",
    "PCM_S16LE",
    "PCM_S16BE",
    "MP3",
}
OTHER_FORMATS = {
    "mp4",
    "hls",
    "hls/mpegts",
    "hls/fmp4",
    "mpegts",
    "mjpeg",
    "mpjpeg",
    "flv",
    "rtmp",
    "homekit",
    "adts",
}


def remote_ip(value):
    """Normalize IPv4, bracketed IPv6 and ICE candidate suffixes."""
    if not isinstance(value, str) or not value.strip():
        return None
    address = value.split()[0]
    if address.startswith("[") and "]" in address:
        address = address[1 : address.index("]")]
    else:
        try:
            ipaddress.ip_address(address.split("%", 1)[0])
        except ValueError:
            if address.count(":") == 1:
                address = address.rsplit(":", 1)[0]
    try:
        parsed = ipaddress.ip_address(address.split("%", 1)[0])
        if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped:
            parsed = parsed.ipv4_mapped
        return str(parsed)
    except ValueError:
        return None


def classify(raw, excluded_agents=(), excluded_networks=()):
    """RTSP alone and loopback alone are never evidence of internal traffic."""
    agent = str(raw.get("user_agent") or "").lower()
    address = remote_ip(raw.get("remote_addr"))
    if any(token.lower() in agent for token in excluded_agents if token):
        return "internal"
    if address and any(
        ipaddress.ip_address(address) in ipaddress.ip_network(net) for net in excluded_networks
    ):
        return "internal"
    if "ffmpeg frigate/" in agent:
        return "internal"
    if (
        address
        and ipaddress.ip_address(address).is_loopback
        and ("ffmpeg" in agent or "go2rtc" in agent)
    ):
        return "internal"
    fmt = str(raw.get("format_name") or "").lower()
    if fmt == "webrtc" or fmt.startswith("webrtc/"):
        return "webrtc"
    # go2rtc 1.9.x reports MSE as mp4 over websocket, not necessarily "mse".
    if fmt in {"mse", "mse/fmp4"} or (
        fmt == "mp4" and str(raw.get("protocol") or "").lower() == "ws"
    ):
        return "mse"
    if fmt == "rtsp":
        return "rtsp"
    if fmt in OTHER_FORMATS:
        return "other"
    return "unknown"


def counter(value):
    """Discard invalid counters rather than invent measurements."""
    return value if type(value) is int and value >= 0 else None


def parse_streams(payload, salt, excluded_agents=(), excluded_networks=()):
    """Sanitize at the API boundary, HMAC addresses for transient deduplication."""
    if not isinstance(payload, dict) or any(
        not isinstance(v, (dict, type(None))) for v in payload.values()
    ):
        raise ValueError("Invalid stream response")
    result = {}
    for name, stream in payload.items():
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 200
            or not re.fullmatch(r"[\w .-]+", name)
        ):
            continue
        stream = stream or {}
        sides = {}
        for side in ("producers", "consumers"):
            rows = stream.get(side)
            connections = []
            for raw in rows if isinstance(rows, list) else []:
                if not isinstance(raw, dict):
                    continue
                # Inactive go2rtc Producer.MarshalJSON emits only {"url": ...}.
                # A configured source is not an active producer connection.
                if (
                    side == "producers"
                    and not any(
                        raw.get(key)
                        for key in ("id", "format_name", "receivers", "senders", "medias")
                    )
                    and raw.get("bytes_recv") is None
                    and raw.get("bytes_send") is None
                ):
                    continue
                address = remote_ip(raw.get("remote_addr"))
                client = (
                    hmac.new(salt, address.encode(), hashlib.sha256).hexdigest()
                    if address
                    else None
                )
                codecs = set()
                tracks = [
                    track
                    for side_name in ("receivers", "senders")
                    for track in (raw[side_name] if isinstance(raw.get(side_name), list) else [])
                ]
                for track in tracks:
                    if not isinstance(track, dict) or not isinstance(track.get("codec"), dict):
                        continue
                    codec = track["codec"]
                    codec_name = str(codec.get("codec_name") or "").upper()
                    media = codec.get("codec_type")
                    if codec_name in KNOWN_CODECS and media in {"audio", "video"}:
                        codecs.add((media, codec_name))
                identity = raw.get("id")
                # Unknown IDs must not create fabricated rates or merge sessions.
                identity = (
                    str(identity)
                    if type(identity) in (str, int) and re.fullmatch(r"[\w-]{1,100}", str(identity))
                    else None
                )
                connections.append(
                    Connection(
                        identity,
                        classify(raw, excluded_agents, excluded_networks),
                        client,
                        counter(raw.get("bytes_recv")),
                        counter(raw.get("bytes_send")),
                        tuple(sorted(codecs)),
                    )
                )
            sides[side] = tuple(connections)
        result[name] = Stream(**sides)
    return result
