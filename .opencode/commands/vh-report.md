---
description: Generate submission-ready reports for validated findings only. Usage: /vh-report [--all|--finding id] [--min-severity low] [--target name]
agent: reports
---

# /vh-report

Write reports a triager can reproduce in minutes.

1. `python3 scripts/vh scope show` — confirm authorization.
2. Confirm the finding passed review:
   `python3 scripts/vh findings --status validated`.
   Do not report `candidate` or `needs_review` findings.
3. Generate: `python3 scripts/vh report --all --min-severity low`
   or `python3 scripts/vh report --finding <id>`.
4. In each file under `results/<target>/reports/`:
   - Title: `[Class] in [Component] allows [Impact]`.
   - Verify severity and CVSS against the evidence.
   - Numbered, exact reproduction steps with placeholders for secrets.
   - Evidence shows the request and the decisive response lines.
   - State preconditions, concrete impact, and specific remediation.
   - Remove all secrets, tokens, cookies and personal data.
5. Run the pre-submission checklist in the reports agent spec.
6. Return the report paths for human approval. Do not file externally.

Target: `$ARGUMENTS`
