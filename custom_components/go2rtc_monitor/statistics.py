"""Connection-aware rate deltas and deduplicated session totals."""

from .models import Snapshot


class RateTracker:
    """Retain only the previous successful poll; no durable history."""

    def __init__(self):
        self.previous = {}
        self.timestamp = None

    def clear(self):
        self.previous = {}
        self.timestamp = None

    def update(self, streams, now):
        elapsed = now - self.timestamp if self.timestamp is not None else 0
        current, rates = {}, {}
        measured_connections = set()
        for name, stream in streams.items():
            values = {"incoming": 0.0, "outgoing": 0.0, "viewer_outgoing": 0.0}
            measured = {key: False for key in values}
            for side, connections in (
                ("producers", stream.producers),
                ("consumers", stream.consumers),
            ):
                seen = set()
                for connection in connections:
                    if connection.identity is None or connection.identity in seen:
                        continue
                    seen.add(connection.identity)
                    global_key = (side, connection.identity)
                    if global_key in measured_connections:
                        continue
                    measured_connections.add(global_key)
                    key = (name, side, connection.identity)
                    current[key] = (connection.received, connection.sent)
                    previous = self.previous.get(key)
                    if not previous or elapsed <= 0:
                        continue
                    index = 0 if side == "producers" else 1
                    value, old = current[key][index], previous[index]
                    if value is None or old is None or value < old:
                        continue
                    metric = "incoming" if index == 0 else "outgoing"
                    delta = (value - old) * 8 / elapsed
                    values[metric] += delta
                    measured[metric] = True
                    if side == "consumers" and connection.kind not in {"internal", "unknown"}:
                        values["viewer_outgoing"] += delta
                        measured["viewer_outgoing"] = True
            rates[name] = {key: value if measured[key] else None for key, value in values.items()}
        self.previous, self.timestamp = current, now
        return rates


def summarize(names, streams, rates):
    """Count connection IDs once within a physical camera."""
    result = dict.fromkeys(
        (
            "sessions",
            "webrtc",
            "mse",
            "rtsp",
            "other",
            "unknown",
            "internal",
            "consumers",
            "producers",
        ),
        0,
    )
    clients, codecs, seen = set(), set(), set()
    byte_values = {"bytes_recv": [], "bytes_send": []}
    for name in names:
        stream = streams[name]
        for side, connections in (("producers", stream.producers), ("consumers", stream.consumers)):
            for index, connection in enumerate(connections):
                key = (side, connection.identity) if connection.identity else (name, side, index)
                if key in seen:
                    continue
                seen.add(key)
                result[side] += 1
                if side == "producers" and connection.received is not None:
                    byte_values["bytes_recv"].append(connection.received)
                elif side == "consumers" and connection.sent is not None:
                    byte_values["bytes_send"].append(connection.sent)
                codecs.update(connection.codecs)
                if side == "producers":
                    continue
                result[connection.kind] += 1
                if connection.kind not in {"internal", "unknown"}:
                    result["sessions"] += 1
                    if connection.client:
                        clients.add(connection.client)
    result["clients"] = len(clients)
    result["protocols"] = (
        ", ".join(k for k in ("webrtc", "mse", "rtsp", "other", "unknown") if result[k]) or None
    )
    for media in ("video", "audio"):
        result[f"{media}_codec"] = (
            ", ".join(sorted(codec for kind, codec in codecs if kind == media)) or None
        )
    for metric in ("incoming", "outgoing", "viewer_outgoing"):
        values = [rates[name][metric] for name in names if rates[name][metric] is not None]
        result[metric] = sum(values) if values else None
    for metric, values in byte_values.items():
        result[metric] = sum(values) if values else None
    result.update(
        watching=result["sessions"] > 0,
        stream_available=any(streams[n].producers for n in names),
        main_active=bool(streams[names[0]].producers),
        secondary_active=any(streams[n].producers for n in names[1:]) if len(names) > 1 else None,
    )
    return result, clients


def build_snapshot(streams, groups, rates, response_time):
    """Global IP count is a union, never a sum of camera IP counts."""
    snapshot = Snapshot()
    clients = set()
    for camera, names in groups.items():
        values, addresses = summarize(names, streams, rates)
        snapshot.cameras[camera] = values
        clients.update(addresses)
    totals, _ = (
        summarize(list(streams), streams, rates)
        if streams
        else (
            dict.fromkeys(
                (
                    "sessions",
                    "webrtc",
                    "mse",
                    "rtsp",
                    "other",
                    "unknown",
                    "internal",
                    "consumers",
                    "producers",
                ),
                0,
            ),
            set(),
        )
    )
    totals.update(
        clients=len(clients),
        cameras=len(groups),
        streams=len(streams),
        watched=sum(v["watching"] for v in snapshot.cameras.values()),
        response_time=response_time,
    )
    snapshot.totals = totals
    return snapshot
