# Test Coverage Analysis

## Totals (verified this assessment)

- **Python: 147 tests** (`python3 -m unittest discover -s tests`), all pass.
- **TypeScript: 22 tests** (`node:test` via `tsx`), all pass.

## Per-module coverage (Python)

| Module | Test file | What is asserted |
|---|---|---|
| `scope.py` | `test_scope.py` | exact/wildcard/CIDR/IP/IPv6/ipv4-mapped/private/port/exclusion/fail-closed |
| `http_client.py` | `test_http_client.py` | redirect escape, state-changing gate, proxy bypass, out-of-scope-before-network |
| `guard.py` | `test_guard.py` | DNS rebinding (loopback/RFC1918/ipv4-mapped), DNS failure, literal-IP, known-local, guarded TLS |
| `storage.py` | `test_storage.py` | atomic write, concurrent no-loss, evidence manifest, snapshot |
| `policy.py` | `test_policy.py` | classification, silence→unknown, contradiction, ambiguity, source/confidence |
| `strategy.py` | `test_strategy.py` | eligibility gating, approval flag, metadata, prioritization, graph round-trip |
| `validation.py` | `test_validation.py` | all 6 decisions, scope/eligibility, false-positive, duplicate, ARTEX round-trip |
| `report.py` | `test_report.py` | sections, redaction, confirmed-only, observed/potential, policy refs, no-auto-submit |
| `artex.py` | `test_artex.py` | facts/assets/findings/goals/retests tool layer |
| `validate.py` | (none dedicated) | 7-question gate not directly unit-tested (superseded by `validation.py`) |
| `recon/dirfinder/fingerprint/api/graphql/misconfig` | (none dedicated) | **no unit tests** — only exercised indirectly/manually |

## TypeScript coverage

`web/tests/engine.test.ts` — argv allow-list, agent runner (tool scoping, disallowed tools), redaction, frontmatter, engine abort. `integrations.test.ts`, `utils.test.ts`.

## Coverage gaps (honest)

1. **No dedicated tests for the deterministic detectors** (`misconfig`, `api`, `graphql`, `fingerprint`, `dirfinder`, `recon`). These are the *actual* vulnerability detectors, yet they are untested.
2. **No end-to-end test** (program → strategy → guarded probe → finding → validate → report).
3. **No real-local-target automated test** (the Juice Shop results were manual, not automated).
4. **No benchmark / precision-recall / false-positive / scope-violation measurement.**
5. **No CI** to run the suite automatically.
6. **No LLM-agent behavioral test** (does a headless agent actually call the right tools and respect policy?).
7. **No prompt-injection test.**
8. `validate.py` (7-question) is untested and duplicated by `validation.py`.

## What the tests actually prove vs. not

- **Proven:** scope/egress/guard correctness, storage atomicity/transactions, policy extraction, strategy/validation/report deterministic logic, agent tool-scoping args.
- **Not proven:** LLM-agent end-to-end behavior, detection efficacy against real/fixture targets, policy enforcement at execution (it is not enforced), external-tool guarding (it is not guarded).

> Per the task's strict rule: a passing test proves only what its assertions assert. No test asserts that a prohibited vulnerability class is *blocked* at execution, because the code does not do that.
