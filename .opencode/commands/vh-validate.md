---
description: Run the 7-question gate on one finding or all findings. Usage: /vh-validate <finding-id>|--all [--target name]
agent: code_review
---

# /vh-validate

Apply the deterministic validation gate.

1. `python3 scripts/vh scope show` — confirm authorization.
2. Run `python3 scripts/vh validate <finding-id>` or
   `python3 scripts/vh validate --all`.
3. Report the decision (`validated`, `needs_review`, `informational`, `rejected`),
   the failed questions, and the confidence.
4. For `needs_review`, state the single missing artifact that would change the result.
5. For `rejected`, state the disqualifying reason clearly.

Target: `$ARGUMENTS`
