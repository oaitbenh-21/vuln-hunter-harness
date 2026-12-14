---
description: OpenAPI/Swagger discovery plus BOLA/BFLA, auth, mass-assignment and exposure review. Usage: /vh-api [--all|<url>] [--target name]
agent: api_hunter
subagent: true
---

# /vh-api

Review REST/HTTP APIs methodically.

1. `python3 scripts/vh scope show` — stop if unauthorized.
2. Run `python3 scripts/vh api --all` (or `--url <base>`).
3. Read the spec at `data/processed/openapi-<host>.json` and the analysis in
   `results/<target>/endpoints/openapi.json`.
4. Map the auth model and rank: object ids (BOLA), admin/tenant operations (BFLA),
   privileged write fields (mass assignment), export/download, auth/token/password
   reset/invitations.
5. Test only with provided identities, using `python3 scripts/vh http ...`. Prove
   unauthorized access with a paired request (own object vs. other identity's object).
6. Never dump collections; one record plus a count is the maximum.
7. Ingest candidates with `python3 scripts/vh ingest` and hand to `/vh-review`.

Target: `$ARGUMENTS`
