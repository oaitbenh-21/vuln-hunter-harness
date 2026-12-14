---
description: Header, CORS, cookie, TLS and disclosure review; separates hardening gaps from exploitable issues. Usage: /vh-misconfig [--all|<url>] [--no-tls] [--target name]
agent: misconfiguration
subagent: true
---

# /vh-misconfig

Review configuration without over-reporting.

1. `python3 scripts/vh scope show` — stop if unauthorized.
2. Run `python3 scripts/vh misconfig --all` (or `--url <url>`). Add `--no-tls` for a
   fast first pass.
3. For each candidate:
   - Headers: informational unless chained to a concrete exploit.
   - CORS: confirm Origin reflection + credentials, then check whether the endpoint
     returns sensitive/authenticated data. Only then raise severity.
   - Cookies: flag Secure/HttpOnly/SameSite and tie impact to the cookie's role.
   - TLS: expired cert, deprecated protocol, weak cipher.
   - Disclosure: versions, stack traces, debug endpoints, directory listing,
     `.git`/`.env`/source maps, Actuator, metrics.
4. Do not download source maps/config/backups; note existence only.
5. Ingest real candidates; keep hardening-only observations informational.
6. Hand candidates to `/vh-review`.

Target: `$ARGUMENTS`
