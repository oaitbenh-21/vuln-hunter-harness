---
description: Independent finding validator. Challenges a candidate against scope, policy and captured evidence and records one decision. Usage: /vh-validator <finding-id | --all>
agent: validator
subagent: true
---

# /vh-validator

Independently review candidates; never discover, re-test or fabricate.

1. `python3 scripts/vh scope show --program <program>` — stop if unauthorized.
2. Enumerate candidates with `artex_list_findings` (or review one finding id).
3. For each finding, read `artex_get_finding_validation_context` (scope,
   eligibility, duplicates, prior decisions) and the original evidence files under
   `results/<target>/evidence/<finding-id>/`.
4. Run the mechanical gate: `python3 scripts/vh validate <id>` (or `--all`).
5. Reason independently through scope, eligibility, evidence, benign explanation,
   expected-vs-actual, impact, reproducibility, false positive and duplicate.
6. Record exactly one decision with `artex_record_validation` (decision, reasoning,
   evidence_refs, checks). Decisions are final for `out_of_scope` / `ineligible`.

Finding: `$ARGUMENTS`
