# Scope Guardian — Security Audit

Date: 2026-12-15
Scope: the authorization boundary between VulnHunter and any target it touches.

This document records what the guardian guarantees, how enforcement is layered, the
automated adversarial coverage, and the remaining limitations. It is a statement of
the current implementation, not an aspiration.

---

## 1. Architecture

```
Agent (LLM, headless claude.sh)
   │  cannot touch scope/policy/engine (tool-scoped Write/Edit → results/ only)
   ▼
Engine command (vh http|recon|dirs|misconfig|graphql|api|…)
   │  every network byte flows through one transport
   ▼
HttpClient.request()
   ├─ 1. ScopeGuard.check(url)        — authorization (authorized + in/out scope + private)
   ├─ 2. state-changing method gate    — POST/PUT/PATCH/DELETE require --allow-state-changing
   ├─ 3. egress guard (_egress_guard)  — early DNS/private-IP rejection
   └─ 4. guarded connection            — resolve ONCE, validate, dial the pinned IP (no re-resolve)
```

The authorization engine (`scope.py`, `guard.py`, `http_client.py`) is **independent of
the LLM**: it is Python code the agent cannot modify, and it runs on every request
whether or not the agent cooperates.

---

## 2. Security guarantees

| # | Guarantee | Mechanism | Enforced by |
|---|---|---|---|
| 1 | Never execute without authorization | `Scope.check` returns deny unless `authorized: true` | `scope.py` |
| 2 | Exclusions win over inclusions | out-of-scope checked first | `scope.py::check` |
| 3 | Deny unknown/ambiguous targets | not-included → deny; private-host-not-scoped → deny | `scope.py::check` |
| 4 | Exact / wildcard / CIDR / IP / URL / path matching | `_pattern_matches` | `scope.py` |
| 5 | Scheme restriction (http/https only) | `assertHttpUrl` (web) + URL parsing (engine) | `exec.ts`, `scope.py` |
| 6 | Port restriction | URL patterns + bare `host:port` patterns | `scope.py` |
| 7 | HTTP method restriction | safe vs state-changing gate | `http_client.py` |
| 8 | IPv4 + IPv6 + IPv4-mapped IPv6 + unspecified | `is_private_host` | `utils.py` |
| 9 | Private/loopback/link-local/reserved/multicast protection | `is_private_host` | `scope.py`, `guard.py` |
| 10 | Redirect validation (every hop) | per-hop `scope.check` in the redirect loop | `http_client.py` |
| 11 | DNS resolution validation | `resolve_and_validate` | `guard.py` |
| 12 | **DNS rebinding / TOCTOU protection** | resolve once → validate → **pin** the connection to the validated IP | `guard.py` |
| 13 | Proxy bypass prevention | `ProxyHandler({})` | `guard.py` |
| 14 | Third-party / excluded assets | out-of-scope + not-included deny | `scope.py` |
| 15 | Agent cannot modify scope/policy/engine | `--allowedTools` scopes Write/Edit to `results/**`; `--disallowedTools` denies scripts/programs/config/agents | `agent-runner.ts` |

---

## 3. Layered defense

The same property is enforced redundantly at multiple layers so a single bug does not
open the boundary:

1. **Pattern scope check** (`Scope.check`) — authorization by name/pattern.
2. **IP-level egress guard** (`_egress_guard` + `resolve_and_validate`) — authorization by
   resolved address; blocks private/reserved addresses regardless of the name.
3. **Connection pinning** — the resolved+validated IP is the only address ever dialled,
   eliminating the time-of-check/time-of-use window between validation and connect.

---

## 4. Adversarial test coverage

All tests use mocked DNS/HTTP servers — no real third-party infrastructure is contacted.

- Out-of-scope domains, wildcard matching, suffix confusion, CIDR/IP — `test_scope.py`
- IPv6 loopback/private/link-local/ipv4-mapped, unspecified/multicast — `test_scope.py`
- Private IP access; explicit-scope loopback allowance — `test_scope.py`, `test_guard.py`
- Redirect escapes (in-scope redirect followed, out-of-scope redirect blocked) — `test_http_client.py`
- DNS rebinding (hostname → private/RFC1918/ipv4-mapped blocked) — `test_guard.py`
- DNS failure, literal-IP passthrough, known-local allowance — `test_guard.py`
- Proxy bypass (`getproxies` never read) — `test_http_client.py`
- Port restriction (`host:port` + URL pattern) — `test_scope.py`
- State-changing method gate — `test_http_client.py`
- Concurrent assessments / lost-update — `test_storage.py`
- Agent permission scoping (engine immutable to agents) — `web/tests/engine.test.ts`
- Sensitive-data redaction — `tests/test_redact.py`, `web/tests/engine.test.ts`

Current totals: **125 Python tests + 22 TypeScript tests**, all green.

---

## 5. Remaining limitations (documented, not hidden)

1. **External recon binaries are outside the guarded transport.** `subfinder`,
   `assetfinder`, `amass`, `httpx`, `nuclei`, `bbot` (registered in `tools_registry.py`)
   are separate processes that make their own DNS/network calls. The Python engine's
   HTTP probing is guarded, but these external tools are not piped through
   `guard.py`. They are passive-first and operator-launched, but this is a real gap for
   a strict "every network byte guarded" claim.
2. **`recon.dns_resolve` resolves hostnames directly** via `socket.getaddrinfo` (no HTTP
   request to the target, but a DNS query). It is enumeration of in-scope names, not
   guarded per-resolver.
3. **Method restriction is a global safety gate, not per-program.** There is no
   `allowed_methods` field in the program scope; the gate is "GET/HEAD/OPTIONS safe,
   everything else requires `--allow-state-changing`".
4. **Path restriction is prefix/glob matching**, not per-parameter or regex. A path
   `example.com/api/*` matches by `fnmatch` prefix only.
5. **Single-address pinning.** A hostname with multiple A records is pinned to the first
   validated address; the guard does not round-robin or fall back to alternates (it
   fails closed on the first).
6. **No egress firewall at the OS/container level.** Enforcement is in-process (Python).
   A process-level or network-namespace egress proxy (as `../ARTEX/egress` provides)
   would be a stronger, independent second boundary and remains future work.

---

## 6. Conclusion

The Scope Guardian is fail-closed and independent of the LLM: an agent cannot authorize
its own requests, cannot disable enforcement, cannot rewrite scope/policy, and cannot
reach a private/reserved address via DNS rebinding because the connection is pinned to
a validated IP. The known gaps are the **external recon binaries** and the **absence of
an OS-level egress firewall** — both are documented and are the recommended next
hardening steps.
