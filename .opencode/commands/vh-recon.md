---
description: Passive-first recon and live HTTP discovery for in-scope assets. Usage: /vh-recon [--active] [--domain d] [--hosts-file f] [--target name]
agent: recon
subagent: true
---

# /vh-recon

Map the attack surface without intrusive scanning.

1. `python3 scripts/vh scope show` — stop if unauthorized.
2. Run:
   `python3 scripts/vh recon --active --domain <root-domain>`
   (or pass `--hosts` / `--hosts-file`). `--active` only runs installed passive
   providers; it is not brute force.
3. Run `python3 scripts/vh fingerprint --all` to enrich technology data.
4. Read `results/<target>/reconnaissance/` and write `summary.md` ranking:
   auth/account/billing/admin/upload/export/webhook endpoints, API and GraphQL
   hosts, staging/old hosts, exposed admin or storage.
5. Report live assets, notable tech, and the top 5 recommended targets for the
   planner. Do not contact out-of-scope hosts.

Arguments: `$ARGUMENTS`
