# Security policy

Report vulnerabilities privately through the published repository's GitHub
Security Advisories once enabled. Do not post credentials or raw API responses
in public issues. Until the repository is published, use a private channel with
the maintainer, never the public bug template.

The initial supported release line is 0.1.x. There is no remote telemetry.
Monitoring uses GET requests only. TLS certificate verification defaults to on;
disabling it is an explicit per-instance setting. Authentication remains scoped to
the configured origin and redirects are not followed.

go2rtc API responses can contain plaintext camera credentials even inside FFmpeg
source commands. The parser constructs new allowlisted models and discards raw
JSON after each request. Responses are size-limited. Logs and errors use fixed
messages without API bodies, URLs or exception chaining. Diagnostics expose only
counts and non-sensitive operational settings.

Client IPs are normalized, HMACed with a random per-client instance key and retained
only in the current in-memory sample for global deduplication. No IP hashes are
written to entity states or diagnostics. Counters live only between polls; no raw
monitoring payload is persisted. HA itself persists config-entry authentication
data: secure your host and backups.
