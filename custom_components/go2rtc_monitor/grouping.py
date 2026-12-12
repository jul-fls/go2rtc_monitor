"""Resolve physical cameras from Frigate configuration and explicit overrides."""

from urllib.parse import unquote, urlsplit


def frigate_groups(config):
    """Extract names only, never retain URLs or camera credentials."""
    result = {}
    cameras = config.get("cameras", {})
    if not isinstance(cameras, dict):
        return result
    for name, camera in cameras.items():
        if not isinstance(camera, dict):
            continue
        live = camera.get("live") or {}
        streams = live.get("streams", {}) if isinstance(live, dict) else {}
        names = list(streams.values()) if isinstance(streams, dict) else []
        ffmpeg = camera.get("ffmpeg") or {}
        inputs = ffmpeg.get("inputs", []) if isinstance(ffmpeg, dict) else []
        for item in inputs if isinstance(inputs, list) else []:
            path = item.get("path", "") if isinstance(item, dict) else ""
            if not isinstance(path, str):
                continue
            try:
                url = urlsplit(path)
                if url.hostname in {"127.0.0.1", "localhost", "::1"} and url.port == 8554:
                    names.append(unquote(url.path.lstrip("/")))
            except ValueError:
                continue
        result[name] = list(dict.fromkeys([n for n in names if isinstance(n, str)] or [name]))
    return result


def group_streams(streams, configured=None, manual=None, suffixes=()):
    """Explicit grouping wins. Ambiguous automatic memberships stay separate."""
    overrides = manual or {}
    candidates = {}
    for camera, names in (configured or {}).items():
        for name in names:
            candidates.setdefault(name, set()).add(camera)
    groups = {}
    for name in streams:
        matches = candidates.get(name, set())
        camera = overrides.get(name)
        if not camera:
            camera = next(iter(matches)) if len(matches) == 1 else name
            if not matches:
                for suffix in suffixes:
                    if suffix and name.endswith(suffix) and name[: -len(suffix)] in streams:
                        camera = name[: -len(suffix)]
                        break
        groups.setdefault(camera, []).append(name)
    # Preserve configured order for main/secondary, then explicit camera name.
    for camera, names in groups.items():
        order = (configured or {}).get(camera, [])
        groups[camera] = sorted(
            names,
            key=lambda n: (
                0 if n == camera else 1,
                order.index(n) if n in order else len(order),
                n,
            ),
        )
    return groups
