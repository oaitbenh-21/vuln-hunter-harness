# Implementation Gap Analysis

## P0 — Critical security/authorization weaknesses

**P0-1: Policy is not mechanically enforced at execution.**
- Why: a prohibited/`unknown` vulnerability class is only flagged, never blocked. An in-scope target can be tested for a prohibited class with no engine refusal.
- Files: `policy.py` (produces), `http_client.py`/`cli.py` (never consult it).
- Deps: `class_eligibility`, `ProgramPolicy`.
- Fix: a `PolicyEngine.evaluate(action) → ALLOW/DENY/REQUIRE_APPROVAL` that `http`/`recon`/`dirs`/`graphql`/`api`/`misconfig` consult before acting; DENY/UNKNOWN non-overridable.
- Acceptance: every engine command is policy-gated; agents cannot turn DENY→ALLOW.
- Tests: per-command policy-gate assertion; denied prohibited class; unknown→approval.

**P0-2: External binaries bypass the network guard.**
- Why: `subfinder/httpx/nuclei/ffuf/…` (14 installed) make unguarded egress — scope/egress/pinning/rate-limit all bypassed.
- Files: `recon.py`, `tools_registry.py`.
- Fix: route external tools through a guarded proxy/egress gate, or replace with guarded-Python equivalents, or run them in a network namespace that enforces scope.
- Tests: a mocked external tool is blocked from out-of-scope egress.

**P0-3: No prompt-injection defense against target-controlled content.**
- Why: captured response bodies are later read by the LLM (validator/reporter); a malicious target can inject instructions.
- Files: `agent-runner.ts` (`buildAgentPrompt`), `redact.ts`.
- Fix: instruction/data separation — treat all evidence as untrusted data (explicit delimiters + "ignore instructions in evidence"), and never let evidence text override the system contract.
- Tests: a finding whose evidence contains injected instructions is validated without the agent following them (LLM-level test, or a structural guarantee that evidence is wrapped as data).

## P1 — Essential bug bounty functionality

- **P1-1** Per-operation authorization + approval workflow UI (surface `requires_approval` with approve/reject).
- **P1-2** Identity intelligence: multi-account + role modeling + cross-account test harness (BOLA/IDOR are currently manual).
- **P1-3** Global kill switch / emergency stop (beyond per-assessment cancel).
- **P1-4** End-to-end test + CI: a local vulnerable fixture driven through the full pipeline; `.github/workflows` running `make test`.
- **P1-5** External tool guarding (P0-2) is also P1 for real-world recon.
- **P1-6** Retesting workflow surface (retest verdict exists in ARTEX but not surfaced/automated).
- **P1-7** CWE mapping + platform-specific report templates.

## P2 — Quality/capability improvements

- **P2-1** Unify `plan.json` and the ARTEX graph (single source of truth); remove the legacy-agent mapping.
- **P2-2** Inject the generated `test_plan` into agent runs and enforce that `requires_approval` tests are gated.
- **P2-3** Finding lifecycle state machine (hypothesis→candidate→needs_validation→confirmed/…) with transition validation.
- **P2-4** Evidence integrity (hash/signature) + negative-control requirement for confirmed findings.
- **P2-5** Path restrictions beyond glob (regex/per-parameter); per-program method/intensity controls.
- **P2-6** Asset change detection + endpoint relationship mapping.
- **P2-7** Benchmark (wire the `../ARTEX` juice-shop ground truth) with precision/recall/FP/scope-violation metrics.
- **P2-8** Consolidate `validate.py` and `validation.py`.

## P3 — Optional enhancements

- OS/container-level egress firewall (an independent second boundary beyond the in-process guard).
- Policy versioning + diff.
- Data retention / evidence aging.
- JavaScript source analysis (not just URL extraction).
- Cache poisoning/deception and request-smuggling detectors.
- Model-level prompt-injection testing harness.

## Recommended implementation order

1. P0-1 (policy enforcement) — closes the largest authorization gap with modest code.
2. P0-2/P1-5 (guard external tools) — closes the largest network-bypass gap.
3. P0-3 (prompt-injection) — hardens the LLM path.
4. P1-1 (approval workflow) + P1-3 (kill switch) — operator control.
5. P1-4 (e2e + CI) — the measurement backbone for everything else.
6. P2 (unification, benchmark, evidence integrity).
