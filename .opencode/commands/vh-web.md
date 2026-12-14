---
description: Hypothesis-driven web testing (IDOR, XSS, access control, CSRF, SSRF, redirects, logic). Usage: /vh-web <url-or-feature> [--target name]
agent: web_hunter
subagent: true
---

# /vh-web

Test a specific web feature with a falsifiable hypothesis.

1. `python3 scripts/vh scope show` — stop if unauthorized. Confirm the program
   permits the test class.
2. State the hypothesis (e.g. "order export checks authentication but not ownership").
3. Identify the trust boundary and the minimal safe request pair to test it. Use the
   provided test accounts only.
4. Send requests with `python3 scripts/vh http ...` (scope-guarded, rate-limited).
   State-changing methods require explicit, non-destructive justification.
5. Capture request/response evidence with secrets redacted.
6. Write a finding JSON per `docs/findings-schema.md` and ingest:
   `python3 scripts/vh ingest finding.json`.
7. Do not report suspicious behavior alone. If the hypothesis is disproved, document
   the negative result.
8. Hand candidates to `/vh-review`.

Target: `$ARGUMENTS`
