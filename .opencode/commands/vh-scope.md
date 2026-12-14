---
description: Show the program scope and authorization status, or check one URL with /vh-scope check <url>. Usage: /vh-scope [show|check <url>] [--target name]
agent: planner
---

# /vh-scope

Verify scope before any testing.

1. Determine the target: use `--target <name>` if provided, otherwise the default
   `target`.
2. Read `programs/<target>/scope.md`, `out_of_scope.md`, `program.md`, `rules.md`.
3. Run:
   - `python3 scripts/vh scope show` for the full scope, or
   - `python3 scripts/vh scope check <url>` for one decision.
4. If not authorized, stop. Ask the human to confirm written permission and set
   `authorized: true` in the scope file. Never bypass the gate.
5. Summarize: program, authorization reference, in-scope patterns, exclusions,
   rate limits, and forbidden actions.

Arguments: `$ARGUMENTS`
