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
   eligibility, evidence, expected vs actual, impact, reproducibility, duplicate,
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
   `confirmed`.

## Report contract (reports)

Reports are generated **only from validated findings**. Every report includes:
title, severity (with rationale and CVSS when supportable), affected asset,
endpoint, category, summary, preconditions, technical explanation, reproduction
steps, evidence, observed impact vs. potential impact, measured impact with
denominator, proof basis, counterevidence, remediation, references, and
confidence. See `docs/findings-schema.md` for the machine format.

## Stop conditions

Stop and escalate immediately if: an out-of-scope request is attempted, the
program is not authorized, a destructive action is requested, or no in-scope
high-value surface remains.
