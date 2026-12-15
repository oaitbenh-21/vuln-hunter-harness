---
description: Verify one registered finding via a minimal targeted retest and save one verdict. Usage: /vh-retest <finding-id>
agent: retester
subagent: true
---

# /vh-retest

1. Call `artex_get_finding_retest_context` for the finding id; read original
   evidence, constraints and any retest notes.
2. Confirm scope (`vh_scope show`) and perform minimal targeted verification via
   the guarded engine, recording requests, responses, time and identity.
3. Choose `reproduced` / `fixed` / `inconclusive` with an adversarial check and
   the required negative control.
4. Save once via `artex_record_finding_retest_result`; do not alter the finding
   status/report yourself.

Finding: `$ARGUMENTS`
