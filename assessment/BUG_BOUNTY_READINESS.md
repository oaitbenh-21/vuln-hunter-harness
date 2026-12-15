# Bug Bounty Readiness Assessment

Scores are evidence-based and deliberately not inflated. A "10" requires independent verification of the property; most dimensions are capped because a feature is implemented but its LLM-agent or execution-layer path is unverified.

| # | Dimension | Score /10 | Evidence |
|---|---|---|---|
| 1 | Scope enforcement | **9** | `scope.py` fail-closed, exclusions-first, private/ipv4-mapped/port matching; `guard.py` DNS pinning; redirect re-check; 40+ adversarial tests. (-1) no live scope-change re-validation. |
| 2 | Network isolation | **3** | In-process guard only. External binaries (`subfinder/httpx/nuclei/ffuf`, 14 installed) bypass the guard; no container/OS/firewall. |
| 3 | Program policy | **6** | `policy.py` extracts 11 categories, eligibility, contradictions, silence→unknown — all tested. But eligibility is **advisory**, not enforced before execution. |
| 4 | Reconnaissance | **6** | Passive/active subdomain, HTTP probing, fingerprint, dirs, API, GraphQL implemented; but external tools unguarded, no port scan, no JS analysis. |
| 5 | Attack surface intelligence | **5** | Assets/endpoints/tech in ARTEX; no relationship inference, no change detection, no auth mapping. |
| 6 | Vulnerability detection | **3** | Only ~7 deterministic detectors (`misconfig`/CORS/TLS/info-disclosure/`api`/`graphql`/`exposure`). ~23 other classes are LLM hypotheses, not engine detection, and the LLM loop is unverified. |
| 7 | Identity intelligence | **2** | No role model, no multi-account automation, no cross-account test harness, no identity-aware strategy. Manual accounts only. |
| 8 | AI agent orchestration | **5** | 9 contracts + ARTEX tools + permission scoping are real and tested; but the workflow is not enforced as a pipeline, no retry, and end-to-end agent runs are unverified. |
| 9 | Evidence quality | **7** | Request/response capture, redaction, evidence refs, reproducibility — tested. No integrity hash; negative controls only in retest. |
| 10 | Independent validation | **7** | `validation.py` 6-decision, 10-step, reasoning+refs, ARTEX persistence — tested. The validator *agent's* judgment path is not verified end-to-end. |
| 11 | False-positive prevention | **6** | `false_positive`/`duplicate`/benign-explanation decisions exist and are tested; no measured FP rate, no benchmark. |
| 12 | Reporting | **7** | Confirmed-only, observed-vs-potential impact, sanitized, never-auto-submits — tested. No CWE mapping, no platform-specific templates, no submission tracking. |
| 13 | Storage reliability | **7** | Atomic writes, serialized transactions, canonical snapshot, audit — tested. `plan.json` vs graph remain dual; no crash recovery, no retention policy. |
| 14 | Operator control | **6** | Manual approval mode, cancel, CSRF/same-origin/rate-limited auth. No approval-workflow UI for strategy/validation, no global kill switch. |
| 15 | Benchmarking | **1** | No benchmark, no fixtures, no precision/recall/FP/scope-violation measurement, no CI. |
| 16 | End-to-end reliability | **3** | Deterministic pipeline (misconfig→validate→report) works and is tested; the LLM-agent e2e loop is unverified and there is no e2e test. |

**Aggregate readiness: ~5.3/10.** The harness has a genuinely strong authorization/scope foundation and a credible deterministic pipeline, but it is **not bug-bounty production ready** because: (a) the LLM-driven detection layer is unmeasured, (b) policy is not enforced at execution, (c) external binaries escape the guard, and (d) there is no benchmark/CI to quantify anything.

## What is actually strong (verified)

- Scope/authorization and network guard (fail-closed, DNS-pinned, proxy-proof) — tested.
- Deterministic finding→validation→report chain — tested.
- Storage atomicity/transactions — tested.
- Agent tool/filesystem/shell permission scoping — tested.

## What is partially working

- Policy/strategy/validation/report — implemented and unit-tested, but policy is advisory and the LLM consumption is unverified.

## What is missing / broken / unverified

- Missing: per-operation policy enforcement, OS/network isolation, external-tool guard, benchmark/CI, e2e test, identity intelligence, CWE/platform templates.
- Broken: none outright, but `validate.py` vs `validation.py` are duplicate validators (dead code risk).
- Not independently verified: the headless LLM agent loop (strategy→agent→finding→validation→report run by an actual agent).
