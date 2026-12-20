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
6. **Redact.** Strip secrets, cookies, tokens, and personal data before anything
   reaches disk, a report, or a log.

## Delegation contract (planner → specialist)

A delegated task must state:

- Program name and target label.
- Exact in-scope URL(s) and permitted methods.
- The hypothesis, expressed as a testable question.
- Constraints: rate, available test accounts, forbidden actions.
- Required output: a finding (JSON, per `docs/findings-schema.md`) with evidence,
  impact, confidence and reproduction steps — or an explicit "no finding" note.

## Output contract (specialist → planner)

- Write artifacts under `results/<target>/`.
- Update plan state with `vh task <id> <status>`.
- Findings are `candidate` status only. Do not mark `validated`.
- A "suspicious response" is an observation, not a finding. Include it as a note,
  not a confirmed vulnerability.

## Review contract (validator)

`validator` (legacy name `code_review`) is the only agent that may promote a
finding. It:

1. Runs `vh validate` (the 7-question gate).
2. Checks that evidence actually supports the claim.
3. Considers alternative explanations and false positives.
4. Records one decision: `confirmed`, `needs_more_evidence`, `false_positive`,
   `duplicate`, `out_of_scope`, or `ineligible` (mapped to finding status).
5. Never promotes a finding without reproducible evidence and a concrete impact.

## Report contract (reports)

Reports are generated **only from validated findings**. Every report includes:
title, severity, affected asset, endpoint, category, summary, preconditions,
technical explanation, reproduction steps, evidence, impact, remediation,
references, and confidence. See `docs/findings-schema.md` for the machine format.

## Stop conditions

Stop and escalate immediately if: an out-of-scope request is attempted, the
program is not authorized, a destructive action is requested, or no in-scope
high-value surface remains.
