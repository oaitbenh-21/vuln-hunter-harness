# Capability Inventory

Date: 2026-12-15 · Method: source inspection + `make tools` + `make test` (no source changes made)

## 1. Repository discovery

| Area | Evidence |
|---|---|
| Languages | Python 3 (stdlib-only engine), TypeScript/Next.js (web), Bash (`claude.sh`) |
| Main entry points | `scripts/vh` (engine CLI), `web/` (Next.js), `./claude.sh` (LLM agent runtime) |
| Python engine modules (27) | `scope`, `guard`, `http_client`, `policy`, `strategy`, `validation`, `report`, `artex`, `storage`, `models`, `planner`, `recon`, `dirfinder`, `fingerprint`, `graphql`, `api`, `misconfig`, `validate`, `audit`, `rate_limit`, `cvss`, `config`, `tools_registry`, `utils`, `cli`, `__main__`, `__init__` |
| CLI commands (21) | `scope plan task status policy strategy recon fingerprint dirs misconfig graphql api validate review report ingest http artex findings tools` |
| ARTEX graph keys | `goals intents facts findings hints assets hypotheses coverage credentials constraints retests test_plan validations` |
| ARTEX agents (9) | planner, goals, worker, pentest, mainagent, auto, reporter, retester, validator |
| Claude agents | `.claude/agents/*.md` (9 thin wrappers) |
| Skills (14) | `.claude/skills/*` (api-recon, api-security, codeaudit, bbot-recon, nuclei-scan, etc.) |
| Web | `web/app/**`, ~30 API routes, `web/lib/engine/*` |
| Storage | JSON files under `results/<target>/` + `web` assessments store + `config/local.json` (LLM, gitignored) |
| Program config | `programs/<target>/{scope.md,scope.json,program.md,rules.md,challenges.md,out_of_scope.md}` |
| External tools | 14/21 registered tools installed (see §B); no Dockerfile, no CI |

## 2. Feature inventory — classification legend

- **I+T** = IMPLEMENTED_AND_TESTED · **I** = IMPLEMENTED (untested/partially) · **P** = PARTIALLY · **D** = DOCUMENTED_ONLY · **N** = NOT_IMPLEMENTED · **B** = BROKEN · **NA** = NOT_APPLICABLE

### A. Scope & Authorization

| Capability | Status | Evidence |
|---|---|---|
| Exact domain matching | I+T | `scope.py::_pattern_matches` (`=`), `tests/test_scope.py` |
| Wildcard domain matching | I+T | `_pattern_matches` (`*.x`), tested |
| IP/CIDR matching | I+T | `_pattern_matches`, `tests/test_scope.py` |
| IPv4/IPv6/IPv4-mapped | I+T | `utils.is_private_host`, `tests/test_scope.py` + `test_guard.py` |
| Private/reserved IP handling | I+T | `is_private_host`, tested |
| Port restrictions | I+T | `_pattern_matches` (`host:port`, URL port), `tests/test_scope.py::PortRestriction` |
| Path restrictions | P | glob/prefix only (`_pattern_matches`), no per-parameter/regex |
| Excluded assets | I+T | out-of-scope checked first, tested |
| Redirect validation | I+T | per-hop `scope.check`, `tests/test_http_client.py` |
| DNS resolution | I+T | `guard.resolve_and_validate`, `tests/test_guard.py` |
| DNS pinning (TOCTOU) | I+T | `guard._Guarded*Connection.connect`, tested |
| DNS rebinding protection | I+T | `resolve_and_validate` blocks private resolution, tested |
| Third-party restrictions | P | out-of-scope only; no explicit "3rd-party" rule enforced at execution |
| Scope inheritance | N | no per-target inheritance model |
| Scope changes during assessments | N | scope is loaded per-command; no live re-validation of a changed scope mid-run |
| Fail-closed behavior | I+T | `scope.check` denies unauthorized/ambiguous; tested |

### B. Network Security

| Capability | Status | Evidence |
|---|---|---|
| Centralized HTTP transport | I+T | `http_client.HttpClient` + `guard.build_guarded_opener`; all engine HTTP flows through it |
| Raw socket usage | P | `misconfig.check_tls_config` now uses `guarded_open_connection`; but `recon.dns_resolve` uses raw `socket.getaddrinfo` |
| External binary network access | N (bypass) | `recon.py` subprocesses `subfinder/assetfinder/amass/httpx` etc. — **not** through the guard |
| Proxy enforcement / bypass prevention | I+T | `ProxyHandler({})`, `tests/test_http_client.py::ProxyBypassTests` |
| OS-level network restrictions | N | none |
| Container isolation | N | no Dockerfile in this repo |
| Firewall integration | N | none |
| TLS verification | I+T | `verify_tls` (default True; `--insecure` opt-out) |
| Connection pinning | I+T | `guard.py` |
| Request timeouts / redirect limits / response size | I+T | `HttpClient` (timeout/max_redirects/max_body_bytes) |
| Request budgets | P | per-origin rate limit only; no global budget |
| Rate limiting | I+T | `rate_limit.RateLimiter`, `tests/test_rate_limit.py` |
| Concurrency limits | I+T | `Scope.concurrency` |
| Emergency stop | P | per-assessment cancel; no global kill switch |
| Network audit logging | I+T | `audit.AuditLog` + `decisions.jsonl` (policy) |

### C. Program Intelligence & Policy

| Capability | Status | Evidence |
|---|---|---|
| Program rule / scope extraction | I+T | `policy.py` + `scope.py`, `tests/test_policy.py` |
| Vulnerability eligibility | I+T | `policy.class_eligibility`, `tests/test_validation.py` |
| Prohibited categories | I+T | policy parsing, tested |
| Conditional permissions | I+T | `_classify` → CONDITIONAL, tested |
| Rate limits / headers / auth / third-party / data / safe-harbor | P | extracted as categories, **not mechanically enforced at execution** |
| Testing windows | N | not modeled |
| Contradiction detection | I+T | `policy._detect_conflicts`, tested |
| Unknown-rule handling | I+T | silence → unknown → needs approval, tested |
| Human approval | P | `requires_approval` flag produced; no UI approval gate wired |
| Policy versioning | N | none |
| Per-operation authorization | N | **policy is advisory** — scope is enforced per-request, but eligibility/prohibited classes are **not** enforced before execution |

> **Key finding:** the policy (`policy.py`) is **not mechanically enforced at the execution layer**. It feeds `strategy.py` (planning) and `validation.py` (post-hoc), but `http`/`recon`/etc. do not consult eligibility before executing. Only the *scope* guard is mechanical. An agent can test a prohibited vulnerability class if the target is in scope.

### D. Reconnaissance & Attack Surface

| Capability | Status | Evidence |
|---|---|---|
| Passive subdomain discovery | I | `recon.py` (subfinder/assetfinder — external, not guarded) |
| Active recon | I | httpx (external) + `recon.probe_http` via guarded client |
| DNS enumeration | P | dnsx (external) |
| Port scanning | N | naabu/nmap missing + not implemented |
| HTTP probing | I+T | `probe_http` (guarded), tested indirectly |
| Technology fingerprinting | I+T | `fingerprint.py` |
| Directory discovery | I | `dirfinder.py` + ffuf (external) |
| JavaScript analysis | N | none (URL extraction only via waybackurls/gau/katana) |
| API endpoint discovery | I | `api.py` (OpenAPI/Swagger paths) |
| GraphQL discovery | I | `graphql.py` (introspection) |
| API schema analysis | P | `api.py` fetches spec; no deep schema/authorization analysis |
| Authentication mapping | N | none |
| Endpoint deduplication | P | `save_assets` merge; endpoints not deduped |
| Asset inventory / change detection | P/N | inventory yes; change detection no |
| Endpoint relationship mapping | P | ARTEX graph assets, no automatic relationship inference |

### E. Vulnerability Detection — critical distinction

The engine deterministically detects **7 classes** via purpose-built modules; everything else is **LLM-agent-driven testing** (hypotheses from `strategy.py` + generic `HttpClient` + wordlists), not deterministic engine logic.

Deterministic (engine): `misconfiguration` (headers/CORS/cookies/TLS) · `information-disclosure` · `cors` · `tls` · `api` (spec exposure) · `graphql` (introspection) · `exposure`.

| Class | Detection | Agent | Module | Tests |
|---|---|---|---|---|
| XSS, SQLi, NoSQLi, SSRF, XXE, SSTI, command injection, deserialization, prototype pollution, path traversal, file upload, open redirect, JWT, IDOR/BOLA, broken authz, CSRF, mass assignment, business logic, race condition, cache poisoning/deception, request smuggling, privilege escalation | **LLM-agent hypothesis only** (no engine detection) | pentest/worker | `http_client` + `wordlists/payloads/` | `test_strategy.py` (hypothesis generation) — **no detection test** |
| Security misconfiguration | I+T (deterministic) | misconfig | `misconfig.py` | `test_report.py` (redaction) — no dedicated misconfig test |
| Information disclosure | I+T | misconfig | `misconfig.py` | — |
| CORS / TLS | I+T | misconfig | `misconfig.py` | — |
| API spec exposure | I | api | `api.py` | — |
| GraphQL introspection | I | graphql | `graphql.py` | — |

**Conclusion:** do **not** credit the harness with 30 vulnerability detectors. It has ~7 deterministic detectors and an LLM-agent testing loop for the rest. The LLM loop's actual detection efficacy is **not independently verified** (no automated run against a fixture).

### F–L status summaries

- **F Identity & Authorization:** multiple accounts = P (manual via API); role modeling = P (constraints); session/token = P (skill-level); resource ownership / tenant boundaries / cross-account = N/P. No identity-aware strategy generation (N).
- **G AI/Agents:** inventory/contracts/tool+filesystem+shell permissions/model config/cancellation = I+T; shared memory (ARTEX) = I; orchestration = P (sequential assessment runs, no explicit dependency enforcement); retry = N; prompt-injection defense = N; **end-to-end agent invocation not independently verified** (see ARCHITECTURE_ASSESSMENT §trace).
- **H Evidence/Validation:** capture/redaction/references/confidence/independent-validation/duplicate/false-positive = I+T; integrity (hash) = N; positive/negative controls = P (retest only); finding lifecycle = P (statuses, no strict state machine).
- **I Reporting:** generation/confirmed-only/severity(CVSS)/reproduction/evidence/remediation/retesting = I+T; CWE mapping = N; platform templates = P (Markdown only); human approval = P (files, no workflow); submission tracking = N.
- **J Storage:** graph/JSON/atomic/concurrent/audit/cancellation = I+T; canonical source = P (snapshot exists but `plan.json` vs graph still dual); recovery/data-retention/secret-storage = N/P.
- **K UI:** dashboard/programs/scope/assessments/agents/strategy/findings/reports/activity = I; validation results = P (in `findings.validation`, no dedicated view); approval workflow = P; auth/session = I (CSRF + same-origin + rate limit).
- **L Testing/Benchmark:** unit/adversarial/mocked-network/security-regression = I+T (147 Py + 22 TS); integration = P; e2e = N; real-local-target automated = N (manual Juice Shop runs only); vuln/patched fixtures = N; Juice Shop benchmark = N (exists in `../ARTEX`, not wired); precision/recall/FP/scope-violation measurement = N; **CI = N** (no `.github/workflows`).

## 3. Dead code / placeholders / duplicates

- `http_client` `block_private_unless_scoped` parameter is dead (the branch is a no-op) — the real private-host check lives in `scope.check`/`guard`.
- `validate.py` (7-question gate) is superseded by `validation.py` (6-decision) but still imported by `cmd_review`; `validation.py` is what `cmd_validate` now uses — duplicate validation logic.
- `scope.from_directory` parses `rules.md` into `forbidden_actions`, while `policy.py` re-parses the same files — overlapping parsers.
- `strategy.py::_eligibility` duplicates `policy.class_eligibility` (normalization was fixed in the latter; the former uses a separate `_norm`).
