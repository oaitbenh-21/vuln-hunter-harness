# VulnHunter Harness — Assessment

**Date:** 2026-12-14 · **Repo:** `vuln-hunter-harness` (2 commits) · **Method:** full code read of
the Python engine + web panel, agent-spec audit, live CLI smoke tests, scope-engine bypass
probes, a loopback-only functional test, and the test suites. **Zero packets were sent to any
real target** during this assessment (scope checks are local parsing; the one POST probe was
blocked before any network call).

---

## 1. Verdict

**Conditional pass for supervised, operator-driven use. Not safe to leave running unattended
against a live program.**

The deterministic core — scope guard, guarded HTTP client, validation gate — is genuinely
well-built and is the strongest part of the system. The problems are at the seams around it:
secrets committed to git, the LLM agents (which have unrestricted shell access) bypassing the
guard by prompt only, three separate paths that let a finding become `validated`/reported
without the 7-question gate, and program limits (rpm, required headers, concurrency) that are
parsed and displayed but never enforced.

### Scorecard

| Dimension | Score | One-line basis |
|---|---|---|
| Scope safety (engine) | 8/10 | Exclusion-wins, fail-closed, redirect re-check all verified |
| Scope safety (system-wide) | 4/10 | DNS rebinding, port-blindness, agent `bash: true` defeat it |
| Engine functionality | 7/10 | Recon/dirs/misconfig/graphql/api all real, none stubbed |
| Validation integrity | 5/10 | Gate solid in CLI; bypassable via web PATCH, ingest, report |
| Web control panel security | 7/10 | execFile allow-list, scrypt sessions, CSRF — good; see §4 |
| Testing | 6/10 | 67 Python tests pass; web TS tests unrun; engine modules untested |
| Docs & maintainability | 7/10 | Clear contracts; several factual drifts (§6) |
| Readiness for AS Watson as configured | 3/10 | Required headers/accounts not wired; never actually run |
| **Overall** | **6/10** | Strong kernel, leaky perimeter |

---

## 2. What this system is

```
agents/*.md (9 canonical specs) ──make sync──▶ .opencode/agents/ (generated, in sync ✓)
        │  planner delegates to recon / dir_finder / web_hunter / api_hunter /
        │  graphql_hunter / misconfiguration / code_review / reports
        ▼
scripts/vh  (Python stdlib-only CLI, 17 subcommands, ~4,750 LOC in 19 modules)
  scope.py        authorization guard          http_client.py  guarded transport
  recon.py        passive enum + HTTP probe    dirfinder.py    content discovery
  fingerprint.py  tech detection               misconfig.py    headers/CORS/cookies/TLS
  graphql.py      bounded introspection        api.py          OpenAPI review
  validate.py     7-question gate              report.py       Markdown reports
  tools_registry.py  21 declared external tools  storage.py    JSON file store
        ▼
results/<target>/{reconnaissance,endpoints,vulnerabilities,evidence,reports} + logs/audit-*.jsonl
        ▲
web/  Next.js 16 control panel (26 API routes) — spawns `vh` via execFile allow-list only
```

Data model (`models.py`): `Asset`, `Evidence`, `Finding` (deterministic `vh-<hash>` id from
title+asset+category), `PlanTask`, plus a hand-rolled CVSS 3.1 scorer (`cvss.py`) whose
known-vector test passes. Finding lifecycle
`candidate → needs_review → validated → reported`, with `code_review` the only legitimate
promoter — **on paper**. See finding H-2 for where the code disagrees.

---

## 3. What is genuinely good (verified, not just claimed)

| Area | Evidence |
|---|---|
| Scope engine | `scope.py:179` `check()`: exclusion always wins (even unauthorized), unauthorized blocks everything, `*.example.com` matches subdomains **not** apex, bare domain matches subdomains, suffix-confusion blocked (`watsons.com.hk.evil.com` ✗), case/trailing-dot normalized, HTML comments stripped so doc examples aren't scope, CIDR/IP/`=`-exact/URL patterns supported, private/loopback blocked unless explicitly listed. 21 dedicated unit tests, all passing. |
| Bypass probes I ran | `www.watsons.com.hk@evil.com` → blocked (host=`evil.com`); `evil.com@www.watsons.com.hk` → allowed correctly; `*.watsons.com.hk` literal, punycode lookalikes, `[::1]`, `localhost`, `169.254.169.254`, `127.0.0.1` → all blocked. No string-level bypass found. |
| HTTP client | Scope re-checked on **every redirect hop** (`http_client.py:174`), loop + max-redirect handling, state-changing methods blocked by default and audit-logged (`:149`), per-origin rate limiting, 2 MiB body cap, TLS verification on by default, `Retry-After`-aware backoff. Loopback test: in-scope GET 200 ✓, blocked POST ✓, out-of-scope IP blocked ✓. |
| Validation gate | `validate.py` 7-question gate fails closed in the CLI path (unauthorized scope → `rejected`), misconfig/TLS findings classified `informational`, confidence clamped by decision. Tests cover promotion + rejection paths. |
| Discovery modules | Dirfinder uses HEAD for sensitive extensions (doesn't download `.env`/keys), soft-404 baseline sampling, per-URL scope check. GraphQL introspection is a single bounded query capped at 400 types. API review is read-only spec analysis. Misconfig CORS/cookie/TLS checks are real probes, not header-presence guesses. |
| Tool registry | Single source of truth (`tools_registry.py:50`): 21 tools with command templates, risk classes (passive/active/intrusive), timeouts. `vh tools` honestly reports 6/21 installed locally. Agents are told not to invent flags. |
| Web panel execution | `web/lib/engine/exec.ts`: `execFile` (no shell), typed argv allow-list, `safeSlug`/`safeDomain`/URL validation, sanitized env, 180 s timeout. Browser can never pass a raw command. |
| Web auth | scrypt password hashing, HMAC-signed `HttpOnly` + `SameSite=Strict` sessions (8 h), double-submit CSRF on mutations, same-origin check, login rate limit. **All 26 API routes call `requireSession`/`requireMutation`/`readSession` — verified route by route.** Middleware excludes `/api` (`middleware.ts:23`) but every route defends itself. |
| Agent contracts | `docs/agent-contract.md` + 9 specs are consistent, specific, and hard to misread: authorization first, guarded engine only, candidates never self-validate, evidence-not-memory. `sync_agents.py --check` passes. |
| Hygiene | Stdlib-only engine (runs anywhere), `.gitignore` covers results/data/logs/secrets, `py_compile` clean, secrets scan over tracked engine/web code found no other hardcoded credentials. |

---

## 4. Findings

### 🔴 Critical

**C-1. Live secrets committed to git.**
- `claude.sh` (tracked since the first commit, mode `775`) contains a plaintext API auth token
  for an external provider. It is **not** in `.gitignore`. → Rotate/revoke that token now;
  remove the file from history (`git filter-repo`), not just HEAD.
- `config/web-auth.json` (tracked, mode `664`) contains the web panel's scrypt password
  hash/salt **and the raw session secret** — anyone with repo access can forge admin sessions
  offline. It *is* listed in `.gitignore`, but already-tracked files ignore the ignore rule.
  → Rotate (delete + re-setup), `git rm --cached`, purge history, enforce `0600` (the code
  requests `0o600` on creation; something relaxed it to `664`).
- `data/web/activity.jsonl` and `data/web/assessments.json` (operator activity + a real
  `as-watson-deep-assessment` record) are also tracked. → Untrack + gitignore `data/web/*`
  except `.gitkeep`, decide if history purge is warranted.

### 🟠 High

**H-1. The safety boundary stops at the engine — the agents walk around it.**
All 9 agent specs grant `bash: true` (e.g. `agents/planner.md` frontmatter), most also
`webfetch`/`websearch`. Nothing technical prevents an LLM agent from running
`curl https://out-of-scope-host` or exfiltrating evidence; "use only `vh`" is a prompt
instruction. The README/AGENTS claim of a *deterministic* boundary is true only for traffic
the engine itself originates. Fix: deny-by-default agent permissions (allow-list `bash` to
`python3 scripts/vh …` patterns) or a sandbox/proxy egress filter; state the residual risk
honestly in `AGENTS.md`.

**H-2. Three paths bypass the 7-question gate (violates the core lifecycle invariant).**
1. **Web PATCH**: `findingPatchSchema` (`web/lib/schemas/index.ts:45`) accepts
   `status: "validated"` and `updateFinding()` (`web/lib/engine/findings.ts`) writes it
   directly — no gate run, no evidence check. The "only `code_review` promotes" rule is
   unenforceable from the panel.
2. **Python report**: `report.py:run()` filters only by severity threshold — it happily
   reports `candidate`/`needs_review` findings. (The web layer even has an unused
   `reportableFindings()` helper filtering `status === "validated"`; the engine doesn't use
   equivalent logic, and `reports/generate` shells out to the engine.)
3. **Ingest**: `cli.py:505` scope-checks only `candidate|validated|needs_review`; a finding
   ingested with status `rejected`/`informational`/`duplicate`/arbitrary string skips the
   scope check entirely — and a hunter can ingest directly as `validated` (checked for scope,
   but never gated).
Also: `validate.gate(finding, scope=None)` defaults Q1 (in-scope/authorized) to **pass**
(`validate.py:40-45`) — verified: a fabricated IDOR "validates" with no scope supplied. The
CLI always passes a scope, so this is a latent library footgun, but it means the gate's
fail-closed claim depends on every caller remembering.

**H-3. Scope is hostname-string only — DNS rebinding and port-blindness.**
`Scope.check()` never resolves DNS. An in-scope hostname that resolves (or rebinds) to
`127.0.0.1`/`169.254.169.254`/internal IPs passes, and `http_client.py:250` then connects to
whatever the resolver returns. Ports are ignored entirely: `:22`, `:6379`, `:8443` on an
in-scope host all check as allowed (verified). `misconfig.check_tls_config()` opens a raw
socket to `host:443`. Fix: resolve + validate IPs at connect time (pin resolved IP, re-check
private/CIDR), and enforce scheme/port rules from the program.

**H-4. Declared limits are decorative.**
`max_requests_per_minute`, `scope.concurrency`, and `global_concurrency` are parsed from
scope/config and displayed by `vh scope show`, but the only enforcement is the per-origin
`rps` interval in `rate_limit.py` (whole file: 36 lines). Recon/dirs use their own thread
pools (`max_workers=4`, `concurrency=3` from config) ignoring the program's `concurrency: 2`.
Worse, `--rps` **raises** the limit with no ceiling (`cli.py:62`) and `--insecure` disables
TLS verification globally (`http_client.py:79` `CERT_NONE`) — an operator (or prompt-injected
agent) can exceed program terms silently. Fix: token bucket for rpm, global concurrency cap,
hard ceiling = program limit, audit-log override use.

**H-5. GraphQL module unconditionally bypasses the state-changing block.**
`graphql.py:49` passes `allow_state_changing=True` for every GraphQL POST regardless of
`safety.allow_state_changing_methods: false`. Introspection/discovery queries are read-only
in practice, so impact is low today, but the module trains exactly the bypass pattern the
engine exists to prevent, and any future mutation probe rides it automatically.

### 🟡 Medium

**M-1. Credentials leak across redirects.** On redirect hops the client re-sends the caller's
original `headers` dict verbatim (`http_client.py:195-203`) — an `Authorization` header
follows a cross-origin redirect to any *other in-scope* host (e.g. watsons → lookatme).
Strip auth/cookie headers on origin change.

**M-2. The AS Watson engagement as configured would breach program terms.**
`programs/as-watson/program.md` requires `X-Intigriti-Username:` header and a User-Agent
containing `intigriti`; the engine sends neither (UA is fixed `VulnHunter/1.0`,
`config.py:24`), and there is no per-program header mechanism. Additionally: no
`programs/*/credentials.json` exists, so the two-identity BOLA testing `api_hunter`/
`web_hunter` are built around cannot happen — expect a pile of permanently-`needs_review`
candidates. `results/as-watson/` exists but is empty (0 assets, 0 findings): the harness has
never completed a run against its one configured program.

**M-3. Scope source-of-truth duplication + parse nonsense.** If `scope.json` exists it
*replaces* the Markdown entirely (`scope.py:78`) — AS Watson maintains 93 hosts in both
formats, guaranteed to drift. `out_of_scope.md` prose categories
(`Missing_security_headers`, `DoS_DDoS`, …) are parsed as 50 host patterns (harmless but
meaningless matches), and `forbidden_actions` always ends up empty: the `## Prohibited`
heading matches the out-of-scope keywords before the forbidden check (`scope.py:310-315`).

**M-4. Secrets land on disk unredacted; redaction is render-time only.** Python
`redact_secrets()` is applied only when *rendering reports* (`report.py:101-115`). Raw
`findings.json`, evidence files, misconfig cookie evidence (raw `Set-Cookie` stored as the
response body), and the audit log (full URL incl. query tokens, `audit.py:38`) persist
secrets at rest. `vh ingest` doesn't redact at all (`cli.py` has no redact call). Redact at
capture/write time (engine-side), especially for URLs and `Set-Cookie`.

**M-5. Non-atomic, racy storage in the engine.** Python `Store` writes via truncate-in-place
(`utils.py:53`); the lock covers only the write, not load-modify-write (`storage.py:27`),
so concurrent `vh` invocations (or engine + web panel, which *does* use tmp+rename atomic
writes) can corrupt or silently lose findings. Web↔engine both write `findings.json`.

**M-6. Broken generated commands.**
- `planner.py:97` emits `python3 scripts/vh review --all`, but the `review` subparser has no
  `--all` flag → the plan's own review command errors out (verified exit 2). `cmd_review`
  sets `args.all` internally, so bare `vh review` works; the printed command doesn't.
- Global flags must follow the subcommand (`vh scope show --target x` ✓;
  `vh --target x scope show` ✗ exit 2) — works, but matches neither README intuition nor
  common CLI expectations; `scripts/vh --help` gives no hint.

**M-7. Gate can never validate CORS.** `validate.py:52` excludes `cors` from info-only but
`cors` isn't in `BOUNDARY_CROSSING_CATEGORIES`, so Q7 always fails → real reflected-origin
CORS findings are stuck at `needs_review` forever (verified by running the gate). Decide:
either treat credentialed CORS reflection as a boundary crossing or route it to informational
with rationale.

**M-8. Recon runs passive tools on unchecked domains.** `--domain evil.com` with `--active`
enumerates any domain (results are scope-filtered afterwards, but OSINT on out-of-scope
domains happens anyway), `dns_resolve()` results are never validated against scope/private
ranges, and registry tools beyond the 3 subdomain providers (httpx, ffuf, nuclei, naabu,
katana…) are declared but **never invoked by the engine** — `vh tools` implies coverage the
code doesn't have.

### 🟢 Low / polish

- **L-1.** `vh http` exits 0 even when blocked — scripts must parse stdout to detect refusal
  (`cli.py:386-cookie`). `scope check` correctly exits 3; mirror that.
- **L-2.** Finding IDs hash only title+asset+category: re-ingesting the same title for a
  different endpoint merges evidence into one finding (`storage.py` merge logic).
- **L-3.** Fingerprint body markers substring-match (`"laravel"` anywhere ⇒ Laravel) — noisy
  tech attribution feeding planner ranking.
- **L-4.** Wordlists are tiny: `directories.txt` 104 lines, `parameters.txt` 55,
  `graphql.txt` 14, `api-paths.txt` 45, `subdomains-small.txt` 67; several category dirs are
  `.gitkeep`-only. Discovery depth is shallow vs. any real wordlist.
- **L-5.** 36 vendored `recommended-skills/` (incl. password dictionaries and exploit
  playbooks) are committed but only 2 are wired (`opencode.json` skill paths); `.claude/`
  agents are hand-maintained thin wrappers with no sync from `agents/` — drift waiting.
  MCP servers (`opencode.json` → `"servers": {}`) are empty despite Burp/browser docs.
- **L-6.** Web niceties: `sameOrigin()` passes when `Origin` is absent (mitigated by CSRF
  token); login rate-limit key is a fixed global bucket (self-lockout DoS) and
  `clientKey()` trusts `X-Forwarded-For` blindly. Session `Secure` flag only in production.
- **L-7.** Audit log records `allowed=True` for network-error completions
  (`http_client.py:300`) — semantics muddy incident review.
- **L-8.** Docs drift: README says "16 subcommands" (it's 17) and describes `vh review`
  usage the parser rejects (see M-6).

---

## 5. Test & verification results (this assessment)

| Check | Result |
|---|---|
| `python3 -m unittest discover -s tests` | **67 tests, OK in ~1 s** (scope 21, models/CVSS 10, report 7, redact 6, validate 6, http_client 5, tools 8, rate_limit 4) |
| Scope bypass probes (string tricks, suffix, userinfo, punycode, private IPs, apex vs wildcard) | **All blocked/allowed correctly** — no bypass found |
| Unauthorized default target | All checks blocked; `vh http` blocked pre-network ✓ |
| Loopback functional test (local HTTP server, explicit IP scope) | GET 200 ✓ · POST blocked by default ✓ · POST with flag ✓ · out-of-scope blocked ✓ · audit log written ✓ |
| `make sync` check | 9 agents in sync ✓ |
| `vh tools` | 6/21 installed (python3, curl, dig, openssl, jq, nmap) |
| Web TS tests (19 tests in `web/tests/`) | **Not run** — `web/node_modules` absent; `npm test`/`typecheck`/`lint` unverified in this environment |
| Untested engine modules | `dirfinder`, `graphql`, `api`, `misconfig`, `fingerprint`, `recon`, `planner`, `cli`, `audit` have no direct tests (only indirectly via imports) |

---

## 6. Recommended remediation order

**P0 — before any live run**
1. Rotate the `claude.sh` token and the web panel password/session secret; purge both + 
   `data/web/*` from git history; gitignore properly; enforce `0600` on `web-auth.json`.
2. Close the gate bypasses: reject `validated` in web PATCH + ingest (force `candidate`),
   filter reports to `status == validated` in `report.py`, make `gate(scope=None)` fail Q1.
3. Constrain agents: permission allow-list for `bash` (`scripts/vh` only) or egress proxy;
   document residual trust in `AGENTS.md`.

**P1 — before unattended/autonomous runs**
4. Connect-time IP validation (resolve, reject private/link-local unless explicitly scoped,
   pin IP) + port allow-list per program.
5. Enforce rpm + concurrency ceilings; cap `--rps` at the program limit; audit `--insecure`.
6. Strip credentials on cross-origin redirects; redact at write time (findings, evidence,
   audit URLs, cookies); atomic writes + cross-process locking in `Store`.
7. Wire AS Watson requirements: per-program required headers/UA, test-account credentials,
   and do one supervised end-to-end dry run to populate `results/as-watson/`.

**P2 — correctness & polish**
8. Fix `vh review --all` (add flag or change planner), CORS gate classification (M-7),
   `scope.json` vs Markdown single-source (generate one from the other), forbidden-actions
   parsing, `vh http` exit codes.
9. Add tests: dirfinder/graphql/api/misconfig against loopback fixtures, ingest + web-PATCH
   gate paths, redirect header stripping, rpm enforcement. Run `npm test && npm run
   typecheck && npm run lint` in CI and publish coverage.
10. Either wire the remaining registry tools (httpx/ffuf/nuclei) into real engine commands
    or trim the registry to what's implemented; grow wordlists or document bring-your-own.

---

*Assessment generated locally. Findings C-1 (committed secrets) should be treated as
already-compromised credentials regardless of repo visibility.*
