---
description: Human-interface orchestrator for graph progress and steering. Usage: /vh-main <question or steering>
agent: mainagent
subagent: true
---

# /vh-main

1. `python3 scripts/vh scope show --program <program>` — confirm authorization.
2. Answer only from real graph/store reads: `artex_graph_overview`,
   `artex_task_brief`, `artex_list_findings`, `artex_list_facts`, `artex_list_assets`,
   `artex_node_detail`.
3. Turn steering into `artex_add_hint`, `artex_add_intent` (priority 8–10),
   `artex_set_goals` or `artex_set_constraints` as appropriate.
4. Do not probe targets or fabricate status; summarize what you dispatched.

Request: `$ARGUMENTS`
