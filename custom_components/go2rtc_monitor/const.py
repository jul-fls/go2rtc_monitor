"""Constants, deliberately independent of Home Assistant."""

DOMAIN = "go2rtc_monitor"
DEFAULT_INTERVAL = 5
ENDPOINTS = {"frigate": "/api/go2rtc/streams", "standalone": "/api/streams"}
PRIMARY_METRICS = ["sessions", "clients", "webrtc", "internal", "watching", "stream_available"]
COUNT_METRICS = [
    "sessions",
    "clients",
    "webrtc",
    "mse",
    "rtsp",
    "other",
    "unknown",
    "internal",
    "consumers",
    "producers",
]
CAMERA_METRICS = COUNT_METRICS + [
    "incoming",
    "outgoing",
    "viewer_outgoing",
    "video_codec",
    "audio_codec",
    "protocols",
    "bytes_recv",
    "bytes_send",
]
GLOBAL_METRICS = COUNT_METRICS + [
    "incoming",
    "outgoing",
    "viewer_outgoing",
    "cameras",
    "streams",
    "watched",
    "response_time",
]
BINARY_METRICS = ["watching", "main_active", "secondary_active", "stream_available"]
ALL_METRICS = list(
    dict.fromkeys(CAMERA_METRICS + GLOBAL_METRICS + BINARY_METRICS + ["api_available"])
)
