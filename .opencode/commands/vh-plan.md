---
description: Build or refresh the prioritized assessment plan for a target. Usage: /vh-plan [--target name]
agent: planner
---

# /vh-plan

Build the assessment plan from the program definition and discovered assets.

1. Load scope with `python3 scripts/vh scope show`. Stop if unauthorized.
2. Read `programs/<target>/program.md` and `rules.md`, and the current
   `results/<target>/status.json` / `plan.json` if present.
3. Run `python3 scripts/vh plan`.
4. Review `results/<target>/plan.md`. Re-rank by expected value:
   authenticated API/GraphQL and object-authorization first, then auth flows, file
   upload, business logic, content discovery. Deprioritize hardening-only checks.
5. Present the next 3 tasks with their exact commands and which agent to delegate to.
6. Track work with `python3 scripts/vh task <id> <status>`.

Arguments: `$ARGUMENTS`
