---
description: GraphQL endpoint discovery, bounded introspection and authorization review. Usage: /vh-graphql [--all|<url>] [--endpoint url] [--target name]
agent: graphql_hunter
subagent: true
---

# /vh-graphql

Review GraphQL with bounded queries only.

1. `python3 scripts/vh scope show` — stop if unauthorized.
2. Run `python3 scripts/vh graphql --all` (or `--url <base> --endpoint <url>`).
3. Read the schema at `data/processed/graphql-schema-<host>.json`.
4. Inventory queries/mutations/subscriptions, sensitive fields, and identifier or
   tenant arguments.
5. Test authorization with the two provided identities using bounded queries only.
   No batching floods, aliasing amplification, deep recursion, or subscription
   flooding.
6. Introspection exposure alone is informational. Sensitive mutations or
   unauthorized object access are candidates.
7. Ingest candidates and hand to `/vh-review`.

Target: `$ARGUMENTS`
