---
description: Operations and dispatch orchestrator. Drives goals, intents, constraints and assets without probing. Usage: /vh-auto <request>
agent: auto
subagent: true
---

# /vh-auto

1. Confirm scope with `python3 scripts/vh scope show --program <program>`; never
   work around an unauthorized program.
2. Translate the operator request into graph orchestration: `artex_set_goals`,
   `artex_add_intent`, `artex_add_hint`, `artex_set_constraints`, or asset review.
3. Never probe, curl or exploit targets yourself; report only from real tool
   results.

Request: `$ARGUMENTS`
