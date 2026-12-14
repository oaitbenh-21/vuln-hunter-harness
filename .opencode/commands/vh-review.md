---
description: Independent review and 7-question validation of candidate findings. Usage: /vh-review [--all|<finding-id>] [--target name]
agent: code_review
---

# /vh-review

Be the skeptic. Promote nothing without proof.

1. `python3 scripts/vh scope show` — confirm authorization.
2. List candidates: `python3 scripts/vh findings`.
3. Run the gate: `python3 scripts/vh validate <id>` or `python3 scripts/vh review` for
   all.
4. Independently re-read the raw evidence. Look for alternative explanations:
   caching, personalization, public data, feature flags, client-side only,
   already-authorized access.
5. Re-test the minimal claim with `python3 scripts/vh http` when permitted.
6. Decide `validated`, `needs_review`, `informational`, or `rejected`.
7. Write `results/<target>/reports/review-notes.md` with the decision and rationale.
   For `needs_review`, name the single missing artifact.
8. Do not accept high/critical severity below ~0.6 confidence.

Target: `$ARGUMENTS`
