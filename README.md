# VulnHunter

An autonomous bug bounty engineering harness: a coordinated multi-agent system for
planning authorized security assessments, performing controlled reconnaissance,
discovering web and API attack surfaces, validating findings, and producing
submission-ready reports.

VulnHunter is **scope-aware by construction**. Every outbound request passes through
a deterministic scope guard that refuses to contact a target unless the program is
explicitly authorized and the host is in scope. It produces local plans, findings,
evidence and reports — it never submits or files anything externally.

> **Use only against systems you are authorized to test.** The engine blocks
> active testing until `authorized: true` is set in `programs/<target>/scope.md`
> and you can point to written permission.

## Components

- **Agents** — nine specialist specs in `agents/` (planner, goals, worker, pentest,
  mainagent, auto, validator, reporter, retester), surfaced as native OpenCode
  agents in `.opencode/agents/` (generated) and Claude Code agents in
  `.claude/agents/`.
- **Engine** — a dependency-free Python CLI at `python3 scripts/vh` (20 subcommands)
  that enforces scope, rate limits, retries, audit logging and structured storage.
- **Control panel** — a Next.js dashboard in `web/` (`cd web && npm run dev`) for
  scope, assets, endpoints, findings, evidence, reports and configuration.
  Designed with Hallmark.
- **Tool registry** — `scripts/vulnhunter/tools_registry.py` declares every external
  tool with its invocation contract and risk class; `vh tools` reports install state.
- **MCP layers** — Burp Suite and browser automation integrations in `tools/mcp/`.

## Quickstart

```bash
# 1. See what's installed (external tools are optional)
make tools

# 2. Read the program scope (safe, read-only)
python3 scripts/vh scope show

# 3. Only after you have written authorization, edit programs/<target>/scope.md
#    and set authorized: true.

# 4. Build the plan, run passive recon, review status
python3 scripts/vh plan
python3 scripts/vh recon --active --domain example.com
python3 scripts/vh status

# 5. Validate findings and generate reports
python3 scripts/vh validate --all
python3 scripts/vh report --all
```

## Engine commands

| Command | Purpose |
|---|---|
| `vh scope show` / `vh scope check <url>` | Read or test the program scope. |
| `vh plan` | Build/refresh the assessment plan. |
| `vh task <id> <status>` | Update a plan task (pending/in_progress/done/skipped/blocked). |
| `vh status` | Progress summary. |
| `vh policy` | Analyze program rules into a structured policy. |
| `vh strategy` | Generate a prioritized, hypothesis-driven testing plan. |
| `vh recon [--active] [--domain d]` | Passive-first subdomain/DNS/HTTP discovery. |
| `vh fingerprint [--all \| url]` | Technology fingerprinting. |
| `vh dirs --url <u> [--wordlist w]` | Safe content discovery. |
| `vh misconfig [--all \| url]` | Headers/CORS/cookies/TLS review. |
| `vh graphql [--all \| url]` | GraphQL discovery and introspection review. |
| `vh api [--all \| url]` | OpenAPI/Swagger discovery and review. |
| `vh http <method> <url>` | One scope-guarded request. |
| `vh findings [id]` | List or show findings. |
| `vh ingest <file.json>` | Ingest findings from manual testing. |
| `vh validate [--all \| id]` | Run the 7-question gate. |
| `vh review` | Validate every finding (independent-review pass). |
| `vh report [--all \| --finding id]` | Generate Markdown reports. |
| `vh artex <tool>` | ARTEX graph tools (facts, assets, findings, goals, intents). |
| `vh tools [name]` | Tool registry and install state. |

Every command accepts `--target`, `--program`, `--config`, `--root`, and `--json`
for machine-readable output.

## Configuration

- `config/vulnhunter.json` — engine defaults (paths, HTTP, safety, dir-finder, API,
  GraphQL). Merged over built-in defaults.
- `programs/<target>/scope.md`, `out_of_scope.md`, `program.md`, `rules.md` — the
  per-program source of truth.
- `.env.example` — control-panel environment (admin password, root, session TTL).
  No credentials are ever hardcoded.

## Testing

```bash
make test          # Python unittest + TypeScript node:test (in web/)
make test-python   # python3 -m unittest discover -s tests -t .
make test-ts       # cd web && npm test
make typecheck     # cd web && npm run typecheck
make lint          # cd web && npm run lint
```

The test suite covers the scope engine (exact/subdomain/wildcard/CIDR/exclusion/
authorization), rate limiting, secret redaction, the validation gate, report
generation, the tool registry, and the HTTP client's redirect-escape and
state-changing safety guards (against a local loopback server, never a public site).

## Directory layout

See `AGENTS.md` for the full map. Highlights: `agents/` (canonical specs),
`.opencode/` (native agents/commands), `scripts/vulnhunter/` (engine), `lib/` +
`app/` (control panel), `programs/`, `results/`, `wordlists/`, `tools/`, `tests/`,
`docs/`.

## Agent sync

The canonical agent specs live in `agents/`. After editing one, regenerate the
native OpenCode agents:

```bash
make sync
```

## Disclaimer

VulnHunter is a research and authorized-assessment tool. It performs discovery and
validation, not exploitation. You are responsible for operating it only within the
scope and rules of programs that have explicitly authorized you.
