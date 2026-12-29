# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `3.0.x` | Yes |
| `< 3.0` | No |

## Security Architecture

ZOD Download Manager is designed as a **local-first** application with zero telemetry:

- **Localhost-only API:** Binds exclusively to `127.0.0.1` on an ephemeral port, enforces strict HTTP `Host` header validation against DNS rebinding, authenticates every API call with a constant-time `X-Token` check (`hmac.compare_digest`), and restricts CORS preflight headers exclusively to `chrome-extension://` and `moz-extension://` origins.
- **Hardened Networking:** Refuses `HTTPS → HTTP` redirect downgrades and validates TLS certificates by default.
- **Safe File I/O:** Sanitizes untrusted remote filenames against path traversal and Windows reserved device names (`CON`, `NUL`, `COM1`…), publishes completed files atomically via the Rust core without overwriting existing files, and guards automatic `.zip` extraction against Zip-Slip path traversal.
- **Optional LAN Remote:** Disabled by default on desktop; when enabled, requires a 6-digit pairing PIN checked in constant time.

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately using GitHub Security Advisories:

- https://github.com/zodlx216/zod-download-manager/security/advisories/new

Include:
1. A clear description of the vulnerability and affected component (`core-rust`, `backend-python`, `frontend-web`, `desktop-native`, `extensions`, or `installer`).
2. Steps to reproduce or a minimal proof of concept.
3. Affected version and operating system.

You can expect an initial acknowledgement within a few days, and coordinated disclosure once a fix is released.
