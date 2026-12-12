"""Small allowlisted in-memory monitoring models. Never retain raw API JSON."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Connection:
    """Only data required to classify and measure a connection."""

    identity: str | None
    kind: str
    client: str | None
    received: int | None
    sent: int | None
    codecs: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Stream:
    """Sanitized stream snapshot."""

    producers: tuple[Connection, ...] = ()
    consumers: tuple[Connection, ...] = ()


@dataclass
class Snapshot:
    """Computed values exposed to entities; no connection details."""

    cameras: dict[str, dict] = field(default_factory=dict)
    totals: dict = field(default_factory=dict)
