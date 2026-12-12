"""Read-only REST client. No response bodies or URLs appear in errors."""

import json
import secrets
from base64 import b64encode
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

import aiohttp

from .const import ENDPOINTS
from .grouping import frigate_groups
from .parser import parse_streams


class ApiError(Exception):
    """Sanitized communication failure."""


class AuthenticationError(ApiError):
    """Credentials rejected."""


class NotFoundError(ApiError):
    """Endpoint does not exist."""


def normalize_url(value):
    """Accept base URLs and documented stream endpoints, reject embedded secrets."""
    try:
        parts = urlsplit(value.strip())
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            raise ValueError
        port = parts.port
        host = parts.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        netloc = (
            host
            if port is None or (parts.scheme, port) in {("http", 80), ("https", 443)}
            else f"{host}:{port}"
        )
        path = parts.path.rstrip("/")
        for endpoint in ENDPOINTS.values():
            if path.endswith(endpoint):
                path = path[: -len(endpoint)]
                break
        return urlunsplit((parts.scheme, netloc, path, "", ""))
    except (ValueError, AttributeError):
        raise ValueError("Invalid base URL") from None


class ApiClient:
    """Use HA's shared session, keep authentication request-local."""

    def __init__(self, session, settings):
        self.session = session
        self.base = normalize_url(settings["url"])
        self.mode = settings.get("installation", "auto")
        self.settings = settings
        self.salt = secrets.token_bytes(32)

    async def get_json(self, path):
        headers = {"Accept": "application/json"}
        method = self.settings.get("auth_type", "none")
        if method == "basic":
            credentials = f"{self.settings.get('username', '')}:{self.settings.get('password', '')}"
            headers["Authorization"] = "Basic " + b64encode(credentials.encode("utf-8")).decode(
                "ascii"
            )
        elif method == "bearer":
            headers["Authorization"] = f"Bearer {self.settings.get('token', '')}"
        elif method == "frigate_cookie":
            headers["Cookie"] = f"frigate_token={self.settings.get('token', '')}"
        try:
            async with self.session.get(
                self.base + path,
                headers=headers,
                ssl=self.settings.get("verify_ssl", True),
                timeout=aiohttp.ClientTimeout(total=10),
                allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise AuthenticationError("Authentication rejected")
                if response.status == 404:
                    raise NotFoundError("Endpoint not found")
                if response.status != 200:
                    raise ApiError("API request failed")
                # Bound memory before JSON decoding; never store the raw response.
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    body.extend(chunk)
                    if len(body) > 8 * 1024 * 1024:
                        raise ApiError("API response too large")
                return json.loads(body)
        except (TimeoutError, aiohttp.ClientError, ValueError, UnicodeError):
            raise ApiError("Unable to read API response") from None

    async def streams(self):
        started = monotonic()
        modes = ("standalone", "frigate") if self.mode == "auto" else (self.mode,)
        for mode in modes:
            try:
                raw = await self.get_json(ENDPOINTS[mode])
            except NotFoundError:
                if mode == modes[-1]:
                    raise
                continue
            try:
                parsed = parse_streams(
                    raw,
                    self.salt,
                    self.settings.get("excluded_agents", []),
                    self.settings.get("excluded_networks", []),
                )
            except (TypeError, ValueError, KeyError):
                raise ApiError("Invalid stream response") from None
            self.mode = mode
            return parsed, (monotonic() - started) * 1000
        raise ApiError("No monitoring endpoint")

    async def camera_groups(self):
        if self.mode != "frigate":
            return {}
        try:
            raw = await self.get_json("/api/config")
            return frigate_groups(raw) if isinstance(raw, dict) else {}
        except ApiError:
            # Viewer accounts may be allowed to monitor but not read configuration.
            return {}
