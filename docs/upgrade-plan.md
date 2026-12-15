# VulnHunter → Program-Aware Harness: Audit & Implementation Plan

Status: **AUDIT COMPLETE — PLAN PROPOSED (no rewrite started)**
Date: 2026-12-15

This document maps the current repository against the upgrade specification,
identifies reusable components, and lays out a phased plan. It is the pre-work
for the upgrade; nothing here is implemented yet.

---

## 1. Audit summary

### 1.1 What already exists and is reused as-is

| Capability | Location | Reuse decision |
|---|---|---|
| Scope parsing (authorized flag, in/out scope, rules, rate limits) | `scripts/vulnhunter/scope.py` | **Extend**, not replace |
| Scope matching (exact, wildcard, CIDR, IP, URL, path) | `scope.py::_pattern_matches` | Keep |
| Private/loopback protection (IPv4+IPv6, ipv4-mapped) | `utils.py::is_private_host` | Keep |
| Redirect-per-hop scope validation | `http_client.py::request` | Keep |
| DNS-rebinding egress guard | `http_client.py::_egress_guard` | Keep |
| Proxy bypass prevention | `http_client.py::_build_opener` | Keep |
| State-changing method gate (`--allow-state-changing`) | `http_client.py` | Keep |
| Rate limiter, retries, audit log | `rate_limit.py`, `audit.py` | Keep |
| ARTEX graph (goals/intents/facts/assets/findings/constraints/…) | `artex.py` | **Extend** with policy/eligibility |
| Evidence + findings store (atomic/transactional) | `storage.py`, `models.py` | Extend finding states |
| Independent validation (7-question gate) | `validate.py` | Keep |
| Agents + skills | `agents/`, `.claude/agents/`, `.claude/skills/` | Keep, re-wire to policy engine |
| Web control plane + dashboard | `web/` | Extend (compliance view) |
| Engine immutability to agents | `agent-runner.ts` | Keep |
| Transactional/atomic storage + canonical snapshot | `storage.py` | Keep (foundation for policy audit trail) |

### 1.2 What the spec requires that is missing

| Spec section | Current state | Gap |
|---|---|---|
| **1. Program Intelligence** | `Scope` extracts program/platform/authorized/in/out/rules/rate only | No eligible/ineligible vuln classes, required headers, auth/account requirements, disclosure, safe-harbor, third-party, reporting, special instructions. No per-rule source/confidence/category/needs-confirmation. No conflict resolution. |
| **2. Scope Enforcement** | Boolean `Scope.check` (exclude→authorized→include→private) | No scheme/port/path/method restrictions, no policy decisions, no "deny if ambiguous/unavailable". |
| **3. Policy Engine** | None (only `authorized` + in/out scope + `forbidden_actions` list) | No ALLOW/DENY/REQUIRE_APPROVAL/UNKNOWN decision type, no decision record, no "agent cannot override DENY/UNKNOWN". |
| **4. Eligibility Matrix** | `vulnclass` exists as a free string on goals/findings | No program-derived per-class eligibility, prerequisites, allowed/prohibited methods, evidence bar, intensity. |
| **5. Prohibited Rules** | `forbidden_actions` free-text list | No default-deny list (DoS/destructive/mass/persistence/…), no request budget, no emergency stop/kill switch. |
| **6. Target Context** | `recon.py`/`fingerprint.py`/`api.py` collect assets | No per-asset scope status/discovery source/confidence/eligibility; no "don't auto-test new third-party hosts" gate. |
| **7. Agent workflow** | Free-form headless `claude --agent` | Workflow (Intelligence→Scope→Policy→Recon→…→Validation→Report) not enforced as a pipeline; no policy gate before execution. |
| **8. Evidence/Findings** | `Finding` has most fields + `redact_secrets` | Missing: applicable-program-rules, expected/actual behavior, and `hypothesis`/`confirmed`/`out_of_scope` states. |
| **9. Dashboard** | Overview/assessments/agents/findings/programs | No Program Compliance view (allowed/prohibited categories, unknown policies, pending approvals, rate/budget, decisions, blocked requests, emergency stop). |
| **10. Tests** | Strong scope/http/storage coverage (103 Python + 22 TS) | Missing: conflicting rules, unknown policies, approval races, agent-permission violations, eligibility-matrix decisions, redirect/DNS method/path edge cases. |

### 1.3 Key architectural decision

The existing `Scope` dataclass is the seed of the **Program model**, and
`Scope.check` + `HttpClient` are the seed of the **policy/authorization engine**.
The plan **layers** the new capabilities on top of these rather than replacing
them:

- Extend `Scope` → a full `Program` model (intelligence + eligibility + rules).
- Add a `PolicyEngine` that wraps `Scope` + `Program` + global safety defaults and
  returns `ALLOW / DENY / REQUIRE_APPROVAL / UNKNOWN` decisions with a full audit
  record.
- Keep `Scope.check` and the `HttpClient` guard as the **hard, un-overridable
  enforcement**; the `PolicyEngine` is the decision layer agents consult *before*
  they even attempt an action.

---

## 2. Phased implementation plan

Each phase ends with tests + a short architecture note. Phases 1–3 are the
foundation and are the highest value; later phases build on them.

### Phase 1 — Program Intelligence & policy schema
- Introduce `ProgramRule` (category, source, exact_text, confidence,
  needs_confirmation) and a `Program` model that **extends** `Scope` with:
  eligible/ineligible vuln classes, required headers, auth/account requirements,
  disclosure, safe-harbor, third-party restrictions, reporting, special instructions.
- Extend `scope.py::Scope.from_directory` / `from_json` to parse the new fields from
  `program.md` / `scope.md` / `rules.md` / `challenges.md` (and accept manual text/URL).
- Default: **missing → not permitted** (confidence=low, needs_confirmation=True).
- Conflict resolution: most-restrictive-wins until operator resolves.
- Tests: parsing fixtures for each field; missing-info defaults; conflict resolution.

### Phase 2 — Centralized policy engine
- New `policy.py`: `Decision = ALLOW|DENY|REQUIRE_APPROVAL|UNKNOWN` with
  `{target, action, rule, decision, reason, timestamp, agent}`.
- `PolicyEngine.evaluate(action) -> Decision`, composed of: authorization gate,
  scope, exclusions, forbidden-actions, eligibility matrix, safety defaults, rate
  budget. **Agents can only read decisions; DENY/UNKNOWN are final and non-overridable.**
- Audit every decision to a JSONL `decisions.jsonl`.
- Tests: each decision path, deny-over-inclusion, unknown-on-missing, agent cannot
  override.

### Phase 3 — Strengthen scope enforcement
- Add scheme/port/path/method restrictions to `Scope` matching (extend
  `_pattern_matches` + `Scope.check`).
- Confirm redirect/DNS/IPv4/IPv6/proxy behavior already in `http_client.py`; add the
  missing method + path + scheme cases.
- Deny when scope is absent/ambiguous.
- Tests: method/path/scheme/port restrictions; deny-ambiguous; existing redirect/DNS
  cases stay green.

### Phase 4 — Integrate policy decisions into every engine command
- Add a single entry point (`policy.check(action)`) that `http`, `recon`, `dirs`,
  `graphql`, `api`, `misconfig`, `fingerprint`, `validate`, `report` all call before
  touching the network or state.
- Wire the policy engine into `HttpClient` so **every** request is decision-gated.
- Tests: one test per command asserting the policy gate is consulted.

### Phase 5 — Update agents & skills
- Rewrite the agent contracts to the mandated workflow; agents call
  `vh policy evaluate <action>` before acting and never bypass it.
- Add/keep the "agents cannot modify scope/authorization/policy code" guarantee
  (already enforced via tool scoping).
- Tests: agent-permission violation (attempted scope/policy edit is denied).

### Phase 6 — Operator approval & dashboard
- Add a Program Compliance dashboard view: active program, scope status, allowed /
  prohibited / unknown categories, pending approvals, request rate/budget, recent
  decisions, blocked requests, findings, emergency stop.
- `REQUIRE_APPROVAL` decisions surface as reviewable items with approve/reject.
- Emergency stop = global kill switch (extends the existing per-assessment cancel).
- Tests: approval race, emergency stop cancels running work.

### Phase 7 — Evidence validation & reporting
- Extend `Finding` states to `hypothesis/candidate/needs_validation/confirmed/
  rejected/duplicate/out_of_scope`; add `applicable_rules`, `expected_behavior`,
  `actual_behavior`; keep redaction; keep independent validation.
- Never auto-confirm on LLM belief — confirmed requires reproducible evidence +
  independent validation.
- Tests: state transitions; out-of-scope classification; redaction.

### Phase 8 — Adversarial testing & regression benchmark
- Build the mock-DNS/mock-HTTP adversarial test harness (no real targets).
- Port the ARTEX `scripts/benchmark` juice-shop ground truth as a regression gate.
- Tests: every case in spec §10 (out-of-scope, suffix confusion, redirect escape,
  DNS rebinding, IPv4/IPv6, private IP, proxy bypass, method/path restrictions,
  rate limiting, missing authorization, conflicting rules, unknown policies,
  approval races, concurrent assessments, agent permission violations, redaction).

---

## 3. Acceptance-criteria mapping

| # | Acceptance criterion | Will be satisfied by |
|---|---|---|
| 1 | Never execute without centralized authorization | Phase 4 (every command decision-gated) |
| 2 | Respect the program's actual rules | Phases 1–2 |
| 3 | Deny unknown/ambiguous | Phases 1–3 |
| 4 | Exclusions over inclusions | already in `Scope.check`; kept |
| 5 | Validate redirect + DNS | already in `http_client`; extended in Phase 3 |
| 6 | Program-specific rate limits | existing `RateLimiter`; wired to budget in Phase 2 |
| 7 | Distinguish prohibited/allowed/approval-required | Phase 2 decision type |
| 8 | Agents cannot modify security policy | already (tool scoping); hardened in Phase 5 |
| 9 | Complete audit trail | Phase 2 `decisions.jsonl` + existing activity/audit |
| 10 | Reproducible, evidence-backed findings | Phase 7 |

---

## 4. Suggested order of work (highest leverage first)

1. **Phase 2 (policy engine)** — it is the crux; everything else gates through it.
2. **Phase 1 (program intelligence)** — the data the policy engine needs.
3. **Phase 3 (scope strengthening)** — close enforcement gaps.
4. **Phase 4 (integrate everywhere)** — make it unavoidable.
5. Phases 5–8 in order.

*Recommended first concrete deliverable: a `policy.py` with `Decision` +
`PolicyEngine.evaluate()` backed by the existing `Scope`, returning ALLOW/DENY/
REQUIRE_APPROVAL/UNKNOWN with an audit record, plus tests — because it defines the
contract every later phase depends on.*
