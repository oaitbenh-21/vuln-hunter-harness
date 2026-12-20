# Agent Contract

Every specialist agent in VulnHunter follows the same contract. This document is
what the planner relies on when it delegates work, and what `validator` (formerly
`code_review`) relies on when it validates results. An agent that cannot meet this
contract should report "no finding" rather than produce an unverifiable claim.

## Non-negotiable

1. **Authorization first.** Confirm `authorized: true` and written permission.
   If absent, stop and say so; never bypass the scope engine.
2. **In scope only.** Every host, URL, method, and action must pass `vh scope check`.
3. **Guarded execution.** Only the engine (`scripts/vh http|recon|dirs|misconfig|graphql|api`)
   performs outbound requests. No raw `curl` against a target.
4. **No fabrication.** Never invent a reproduction step, HTTP response, screenshot,
   or impact. If you did not observe it, you did not observe it.
5. **Rate limits and forbidden actions** from `rules.md` are hard constraints.
6. **Policy default-deny.** Run `vh policy analyze`. Prohibited classes are never
   tested; classes marked `requires_approval` are not run until the operator
   explicitly approves them. Silence is never permission.
7. **Candidates only.** Discovery agents record `candidate` findings only; only
   `validator` promotes a finding to `validated`.
8. **Redact.** Strip secrets, cookies, tokens, and personal data before anything
   reaches disk, a report, or a log.
9. **Profile-gated execution.** `passive`/`active_safe` allow `GET`, `HEAD`,
   `OPTIONS`; `controlled_proof` additionally permits `POST`, `PUT`, `PATCH`,
   `DELETE` only with explicit per-request `allow_state_changing=True`. Every
   authorization/scope denial returns a stable `reason_code` and fails closed.
10. **Immutable evidence.** Prefer the managed `EvidenceService`; evidence blobs and
   records are content-addressed, read-only, ownership-checked and verified before
   validation or reporting. Never claim an integrity-verified capture that was altered.

## Delegation contract (planner → specialist)

A delegated task must state:

- Program name and target label.
- Exact in-scope URL(s) and permitted methods.
- The hypothesis, expressed as a testable question.
- Constraints: rate limits, required headers, available test accounts, forbidden
  actions, and policy approval state for the class under test.
- Required output: a finding (JSON, per `docs/findings-schema.md`) with evidence,
  measured impact, proof basis, confidence and reproduction steps — or an explicit
  "no finding" note with what was tried.

## Output contract (specialist → planner)

- Write artifacts under `results/<target>/`.
- Update plan state with `vh task <id> <status>`.
- Findings are `candidate` status only. Do not mark `validated`.
- A "suspicious response" is an observation, not a finding. Include it as a note,
  not a confirmed vulnerability.

## Review contract (validator)

`validator` (legacy name `code_review`) is the only agent that may promote a
finding. It:

1. Runs `vh validate` (the deterministic independent validation gate: scope,
   eligibility/approval, immutable evidence integrity, expected vs actual, impact,
   `measured_impact`, reproducibility, duplicate root cause/endpoint/parameter,
   proof basis) and reasons through the remaining adversarial checks itself.
2. Re-reads captured evidence under `results/<target>/evidence/<finding-id>/` —
   never re-tests the target.
3. Considers alternative explanations and false positives, and checks duplicates
   by root cause + endpoint + parameter.
4. Records one decision: `confirmed`, `needs_more_evidence`, `false_positive`,
   `duplicate`, `out_of_scope`, or `ineligible` (mapped to finding status:
   `validated`, `needs_review`, `rejected`, `duplicate`, `rejected`, `rejected`).
5. Never promotes a finding without reproducible `executed-live`/`executed-lab`
   evidence and concrete observed impact; `static-analysis-unexecuted` is never
   `confirmed`. The gate fails closed when scope, policy, evidence service or
   integrity checks are unavailable, and `out_of_scope`/`ineligible` are final.
6. Only `validator` may record the transition through ARTEX; the engine recomputes
   the canonical decision and rejects caller-forged results.

## Report contract (reports)

Reports are generated **only from validated findings** whose canonical validation
decision is confirmed and whose managed evidence still verifies. Tampered/invalid
evidence is skipped and reported as an integrity failure. Every report includes:
title, severity (with rationale and CVSS when supportable), affected asset,
endpoint, category, summary, preconditions, technical explanation, reproduction
steps, evidence, observed impact vs. potential impact, measured impact with
denominator, proof basis, counterevidence, remediation, references, and
confidence. See `docs/findings-schema.md` for the machine format.

## Stop conditions

Stop and escalate immediately if: an out-of-scope request is attempted, the
program is not authorized, a destructive action is requested, or no in-scope
high-value surface remains.
