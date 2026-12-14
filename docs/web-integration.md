# VulnHunter Web — backend integration

This document describes the existing VulnHunter harness interfaces and how the
Next.js control panel uses them. The Python engine + file store remain the source
of truth. The web app is a control plane, not a second implementation.

## 1. Existing backend surfaces

| Surface | Location | Read/Write | Used by web |
|---|---|---|---|
| Program definitions | `programs/<target>/{program.md,scope.md,out_of_scope.md,rules.md}` + optional `scope.json` | R/W | Programs, assessments |
| Scope parser + authorization guard | `scripts/vulnhunter/scope.py` | Read | Authoritative validation |
| Engine CLI | `scripts/vh <command>` | Execute | Assessments, agents, tools, reports |
| Assets / recon | `results/<target>/reconnaissance/` | Read | Reconnaissance, assets |
| Endpoints | `results/<target>/endpoints/` | Read | Endpoints |
| Findings | `results/<target>/vulnerabilities/findings.json` | Read/Write (status) | Findings, evidence, reports |
| Evidence files | `results/<target>/evidence/` | Read | Evidence |
| Reports | `results/<target>/reports/` | Read/Write | Reports |
| Plan / state | `results/<target>/{plan.json,plan.md,status.json,state.json}` | R/W | Assessments, dashboard |
| Audit log | `logs/audit-<target>.jsonl` | Read | Activity |
| Agent specs | `agents/*.md` (canonical) → `.opencode/agents/*.md` (native) | Read | Agents |
| Config | `config/vulnhunter.json` | Read/limited write | Settings |
| Wordlists | `wordlists/` | R/W | Wordlists |
| MCP config | `opencode.json` → `mcp.servers` | Read | Integrations |

### Engine CLI contract

The web layer only invokes this allow-list. It never accepts a raw command from the
browser:

```
scope show | scope check <url>
plan | status | task <id> <status>
recon [--domain] [--hosts-file] [--active] [--no-probe]
fingerprint --all | <url>
dirs --url <url> [--wordlist] [--ext] [--max-urls]
misconfig --all | <url> [--no-tls]
graphql --all | <url>
api --all | <url>
validate <id> | review
report --all --min-severity <sev> | report --finding <id>
findings [--severity] [--status]
ingest <file>
```

Every outbound request still passes through `ScopeGuard` inside the engine. The web
layer never performs its own HTTP requests to targets.

## 2. Missing backend capabilities and minimal extensions

The harness had no first-class "assessment" record or web auth. The web layer adds
small, isolated extensions without changing the engine:

1. `data/web/assessments.json` — assessment records (`id`, `program`, `agents`,
   `mode`, `status`, `createdAt`, `startedAt`, `finishedAt`, `runId`, `summary`).
   This is UI state that references an engine target; it is not a new engine.
2. `data/web/activity.jsonl` — append-only operator/action audit for the panel.
3. `config/web-auth.json` — hashed admin password + HMAC session secret, `0600`.
4. `data/web/uploads/` — validated wordlist uploads before being copied into
   `wordlists/`.

These are documented and git-ignored where sensitive.

## 3. Execution model

- Route handlers run server-side only. `lib/engine/exec.ts` spawns
  `python3 scripts/vh ...` with `execFile` (no shell), an argv allow-list, a timeout,
  a sanitized env, and `cwd` fixed to the project root.
- Output is captured and appended to the activity log. Exit codes and stderr are
  returned to the client.
- Active engine commands (recon/dirs/misconfig/graphql/api) require an explicit
  confirmation payload and re-run the backend scope check before spawning.
- The browser never receives engine credentials, provider keys, or MCP secrets.

## 4. Auth and authorization

- First-run setup (`/setup`) is available only while `config/web-auth.json` does not
  exist. It creates the admin password (scrypt hash) and a random HMAC secret.
- Login sets an `HttpOnly`, `Secure` (production), `SameSite=Strict` signed session
  cookie. Middleware protects all dashboard routes.
- Mutating API routes require the session and a same-origin `Origin` check plus a
  CSRF token derived from the session (double-submit header/cookie).
- Rate limiting is in-memory per instance (documented as multi-instance limitation).

## 5. Data contracts

All API responses are JSON with either `{ data }` or `{ error: { code, message } }`.
Zod schemas in `lib/schemas/` validate inputs and normalize engine output. Findings
follow the engine `Finding` shape (`scripts/vulnhunter/models.py`), including
`evidence[]`, `validation`, `cvss_vector`, `severity`, `confidence`, `status`.

## 6. Security boundaries

- No arbitrary filesystem access: every path is resolved under the project root and
  checked for traversal.
- No arbitrary URL fetching from the panel. Target URLs are only passed to the
  engine, which enforces the program scope and rate limits.
- Evidence and raw artifacts are redacted in the browser; raw access is a separate,
  authenticated, audited action.
- Wordlist uploads are size-limited text files, stored with safe names, never
  executed.
- Tool/MCP status is derived from real `PATH`/config checks; nothing is presented as
  installed without confirmation.

## 7. Frontend structure

The control panel lives under `web/`; all paths below are relative to it.

```
web/app/(auth)/login, web/app/(auth)/setup
web/app/(app)/<route>/page.tsx     # authenticated dashboard routes
web/app/api/<route>/route.ts        # typed Route Handlers
web/components/{app-shell,providers,ui}.tsx + components/charts/
web/lib/{api,engine,auth,schemas}/
web/hooks/
web/types/
```

`web/lib/engine/root.ts` resolves the repo root from its own module location (with
`VULNHUNTER_ROOT` as an override), so the panel finds `programs/`, `results/` and
`config/` regardless of the process working directory.

Routes: `/` (overview), `/dashboard` (alias), `/programs`, `/assessments`, `/recon`
(`/reconnaissance` alias), `/assets`, `/endpoints`, `/findings`, `/evidence`,
`/reports`, `/agents`, `/tools`, `/integrations`, `/wordlists`, `/activity`,
`/settings`.

Client components use TanStack Query against the typed API routes; polling
(`refetchInterval`) is the baseline sync mechanism. A server-sent `/api/events`
stream (authenticated by the session cookie) pushes assessment/activity snapshots
derived from real files and invalidates the relevant queries on change, with native
EventSource reconnection and event deduplication by fingerprint. The shell shows a
"live / synced Ns ago / offline" indicator so staleness is never disguised.
