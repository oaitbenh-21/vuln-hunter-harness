---
description: ARTEX worker. Completes one intent via the guarded engine and writes only new facts/assets/findings to the graph. Usage: /vh-worker <intent>
agent: worker
subagent: true
---

# /vh-worker

1. `python3 scripts/vh artex task_brief --program <program>` — confirm authorization
   and constraints.
2. Execute the single assigned intent only, using the guarded engine (`vh_http`,
   `python3 scripts/vh ...`); never raw curl.
3. Write back the delta: `artex_insert_assets`, `artex_record_fact` (with
   `intent_id`, confidence, source, outcome), `artex_report_finding` only with
   reproducible evidence and measured impact.
4. Record `artex_record_coverage` with a `discovery_artifact` before declaring a
   route space exhausted.
5. Stop and return one sentence on what was done and written.

Intent: `$ARGUMENTS`
