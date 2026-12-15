---
description: Write a detailed Markdown report for one validated finding only. Usage: /vh-reporter <finding-id>
agent: reporter
subagent: true
---

# /vh-reporter

1. Read the finding with `vh_findings <id>` and confirm its status is `validated`
   (or explicitly approved by the human for a documented exception).
2. Gather full evidence and ARTEX node detail; check `artex_list_findings` for
   duplicates.
3. Write the report to `results/<target>/reports/<finding-id>.md` using the
   Overview / Impact / Measured impact / Affected scope / Reproduction steps /
   Evidence / PoC / Root cause analysis / Remediation structure.
4. Redact secrets and PII; never fabricate requests, responses or impact. Reply
   with the path and one-sentence summary.

Finding: `$ARGUMENTS`
