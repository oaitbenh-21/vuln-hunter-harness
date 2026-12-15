# VulnHunter harness assessment

**Date:** 2026-12-15 (updated after the program-intelligence, strategy, validation, report and scope-guardian work)
**Method:** code review + live run against a local OWASP Juice Shop (`localhost:8081`, authorized)
**Scope:** architecture, security boundaries, correctness, capability, test coverage.

---

## 1. Executive summary

VulnHunter is a scope-aware, policy-driven bug bounty research harness with a clean
separation of concerns: a dependency-free Python engine (`scripts/vh`) as the guarded
execution layer, and a Next.js control plane (`web/`) as the operator interface.

Its core safety property — **every network byte flows through a fail-closed
authorization boundary that the LLM cannot override** — is implemented correctly and
enforced mechanically. Since the last assessment the harness gained the full
program-aware pipeline: **program rules → policy → strategy → guarded execution →
independent validation → report generation**, plus a DNS-pinning scope guardian.

Overall grade: **production-quality guard, maturing orchestration.** The safety boundary
is the strongest part; the remaining risks are integration edges (external recon
binaries, no OS-level egress firewall) rather than guard logic.

---

## 2. Architecture

```
agents/                9 ARTEX specialists (now incl. validator)
.claude/agents/        thin wrappers delegating to agents/
.claude/skills/        14 operator skills
scripts/vulnhunter/    27 stdlib-only modules (engine + vh CLI)
web/                   Next.js control plane
programs/<target>/     scope.md/.json, program.md, rules.md, challenges.md
results/<target>/      recon/endpoints/findings/evidence/reports + artex/graph.json
wordlists/             discovery lists + payloads/
tests/                 147 Python unittest tests
web/tests/             22 node:test tests
```

Engine command surface (21 commands): `scope plan task status policy strategy recon
fingerprint dirs misconfig graphql api validate review report ingest http artex
findings tools`.

---

## 3. Security boundaries — assessed

### 3.1 Authorization guard (`scope.py`)
`Scope.check` refuses every request unless `authorized: true`, the host matches an
in-scope pattern, and it is not excluded. **Exclusions win over inclusions**, private/
loopback/RFC1918/link-local/reserved/multicast/unspecified addresses are denied unless
explicitly scoped, and IPv4/IPv6/IPv4-mapped forms are all handled. Port restrictions
(`host:port` and URL patterns) are enforced. **Strong.**

### 3.2 Network guard (`guard.py` + `http_client.py`) — the "make it impossible to bypass" layer
- **DNS pinning (TOCTOU fix):** a hostname is resolved **once**, every resolved address
  is validated, and the connection is dialled to the validated IP directly — so a DNS
  rebind after validation cannot redirect the connection.
- **Redirect validation:** every redirect hop is re-checked against scope + egress.
- **Proxy bypass prevention:** `ProxyHandler({})` — system `HTTP(S)_PROXY` is never used.
- **State-changing method gate:** POST/PUT/PATCH/DELETE require `--allow-state-changing`.
- **Every network-capable tool uses this transport:** `misconfig.check_tls_config` was
  migrated off a raw `socket.create_connection` onto `guarded_open_connection`.
- **Fail-closed:** unparseable hosts, DNS failure, private resolution, unknown/ambiguous
  targets all deny.

### 3.3 Engine immutability to agents (`agent-runner.ts`)
Agents run headless with `Write/Edit` scoped to `results/**` and an explicit
`--disallowedTools` denying `scripts/**`, `programs/**`, `config/**`, `web/**`,
`agents/**`, `.claude/**`, `claude.sh`. An agent cannot rewrite the guard, the scope, or
its own contract. **Strong.**

### 3.4 Program policy & eligibility (`policy.py`)
`ProgramPolicy` + `class_eligibility` extract scope, eligible/prohibited vulnerability
classes, rate limits, headers, auth, third-party, automation, data-handling, safe-harbor
and reporting from the program docs. **Silence is never permission** (→ `unknown` →
requires approval); contradictions are flagged. **Good.**

---

## 4. Component assessment

| Component | Verdict | Notes |
|---|---|---|
| Python engine + guard | Strong | Fail-closed, DNS-pinning, proxy-proof, all tools share the transport. |
| Program Rules Analyzer | Good | `policy.py` — 11 categories, source/confidence per rule, conflict detection. |
| Strategy Generator | Good | `strategy.py` — 18 hypothesis-driven classes, eligibility-gated, prioritized. |
| Independent Validation | Good | `validation.py` — 10-step checklist → 6 decisions, reasoning + evidence refs in ARTEX. |
| Report Generator | Good | `report.py` — confirmed-only, observed-vs-potential impact, sanitized, never auto-submits. |
| ARTEX graph | Good | Goals/intents/facts/findings/validations/test_plan; transactional mutations. |
| Web control plane | Good | ~30 routes, typed engine commands, session auth, strategy/validation surfaced. |
| Agents | Good | 9 specialists; detailed contracts; adversarial + evidence bars. |
| Storage | Good | Atomic writes, serialized transactions, canonical snapshot, append-only evidence. |

---

## 5. End-to-end pipeline

```
program docs → policy.py (ProgramPolicy + eligibility)
            → strategy.py (prioritized, hypothesis-driven test plan → ARTEX test_plan)
            → guarded execution (guard.py + http_client.py, scope-checked every byte)
            → candidate findings (worker/pentest → artex report_finding)
            → independent validation (validator agent + validation.py → 6 decisions → ARTEX validations)
            → report generation (report.py, confirmed-only, sanitized, files for operator review)
```

The discovery→validation→report chain is now wired and tested end-to-end. Reports are
files only; **nothing is ever submitted automatically.**

---

## 6. Correctness & robustness

Defects found and fixed across the session, all with regression tests:

1. **Lost-update race** in the assessments store (cancel dropping other assessments) —
   fixed with serialized transactions; the same pattern is now applied to all JSON stores.
2. **Plan-progress disconnect** — `overview` now reconciles running assessments into progress.
3. **Legacy agent-name mismatch** — `plan.json` names mapped onto ARTEX agents.
4. **Manual-mode approval race** — gate registered before the status flip.
5. **IPv4-mapped IPv6 / unspecified bypass** — `is_private_host` fixed.
6. **Proxy env bypass** — `ProxyHandler({})`.
7. **Raw-socket TLS bypass** in `misconfig` — routed through the guarded transport.
8. **TOCTOU DNS-rebinding window** — closed by connection pinning.
9. **Category-name mismatch** (kebab vs human-readable) in eligibility — normalized.

Remaining concurrency concern: the serialization/atomicity is applied to `Store` and
`ArtexGraph`; the web-layer assessments store was serialized separately. A single shared
transaction primitive across both layers would be cleaner but the current per-store
locking is correct.

---

## 7. Capability assessment (measured, Juice Shop)

Non-destructively confirmed against a local authorized Juice Shop:

- SQL injection — auth bypass, boolean, error-based, UNION schema exfil (read-only) ✅
- IDOR — customer reads admin basket ✅
- XXE — benign `/etc/hostname` file read ✅
- JWT — `alg:none` signature bypass ✅
- Sensitive files under `/ftp`, admin API info disclosure ✅
- Broken access control — `/api/Users` leaks full user list to `customer` ✅
- SSRF — endpoint accepts URL, no observable server-side fetch (likely mitigated/browser-side) ⚠️
- Full RS256 JWT forgery — moot (alg:none already bypasses) ⚠️

The harness reliably finds and proves ★2–★6 classes through the guarded engine.

---

## 8. Test coverage

- **Python: 147 tests** — scope, http/guard (redirect/DNS/IPv6/proxy/port), rate limit,
  redaction, storage (atomic/transactional), policy, strategy, validation, report, ARTEX.
- **TypeScript: 22 tests** — engine argv allow-list, agent runner (incl. tool scoping),
  redaction, frontmatter, integrations, utils.
- **Adversarial coverage** — mocked DNS/HTTP only (no real third-party infra): DNS
  rebinding, IPv4/IPv6/ipv4-mapped, private IP, proxy bypass, redirect escape, method/
  path/port restrictions, conflicting rules, missing rules, approval gating, concurrent
  assessments, agent permission scoping, sensitive-data redaction.

Gaps: no end-to-end test that drives a real target through the *entire* pipeline, and no
benchmark gate wired into CI.

---

## 9. Strengths

1. Correct, conservative, fail-closed authorization boundary, enforced mechanically and
   independently of the LLM.
2. DNS-pinned, proxy-proof, redirect-validated transport shared by every tool.
3. Agents cannot modify scope/policy/engine.
4. Full program-aware pipeline (policy → strategy → validation → report).
5. Deterministic, dependency-free engine with a real, growing test suite.
6. Proven capability on a real target.

---

## 10. Weaknesses / limitations

1. **External recon binaries** (`subfinder`, `assetfinder`, `amass`, `httpx`, `nuclei`,
   `bbot`) are separate processes and are **not** piped through `guard.py`.
2. **No OS/container-level egress firewall** — enforcement is in-process; an egress proxy
   (as `../ARTEX/egress` provides) would be a stronger, independent second boundary.
3. **Method restriction is global** (safe vs state-changing), not per-program.
4. **Path restriction is glob/prefix**, not regex or per-parameter.
5. **Single-address pinning** — the first validated IP is dialled; no round-robin.
6. **Strategy/validation are deterministic heuristics** — the LLM agents add judgment, but
   the engine's step is keyword/pattern based (documented, not hidden).
7. **No benchmark/CI gate** — the ARTEX juice-shop ground truth is not wired into `make test`.

---

## 11. Prioritized recommendations

1. **Route external recon binaries through the guard (or an egress proxy).** Closes the
   largest remaining bypass surface.
2. **Add an OS/network-level egress firewall** as an independent second boundary.
3. **Wire the ARTEX benchmark into CI** so "N/8 ground-truth findings" becomes a
   repeatable regression signal.
4. **Unify `plan.json` and the ARTEX graph** into one source of truth (the mapping in
   `agents.ts` is a stopgap).
5. **Add an end-to-end pipeline test** (program → strategy → guarded probe → validate →
   report) against a local fixture.
6. **Per-program method/path/intensity controls** in the policy schema.

---

## 12. Bottom line

VulnHunter's security boundary is the hard part and it gets that right — fail-closed,
LLM-independent, DNS-pinned, and now backed by a full program-aware pipeline from rules
to a reviewed, never-auto-submitted report. The remaining risk is concentrated at the
integration edges (external binaries and the absence of an OS-level egress firewall), not
in the core guard logic, and those are concrete, bounded next steps.
