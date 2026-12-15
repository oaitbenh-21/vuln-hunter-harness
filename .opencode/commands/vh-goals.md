---
description: ARTEX goal decomposer. Registers explicit operation constraints and final verifiable goals in the graph. Usage: /vh-goals <engagement goal or description>
agent: goals
subagent: true
---

# /vh-goals

1. `python3 scripts/vh scope show --program <program>` — stop if unauthorized.
2. Extract only explicitly written constraints and register them with
   `artex_set_constraints` (concrete targets, no deictic wording; default `deny`).
3. Decompose the engagement into final verifiable goals (not recon or attack
   steps) and submit one `artex_set_goals` call.
4. Report the registered goal/constraint ids or why none were registered.

Input: `$ARGUMENTS`
