# Wordlists

Small, curated starter lists used by `vh dirs`, GraphQL/API discovery and
hypothesis generation. They are intentionally non-destructive: `dir_finder` only
issues `GET`/`HEAD` and uses `HEAD` for sensitive file extensions so it never
downloads secrets.

## Categories

| Directory | Purpose |
|---|---|
| `directories/` | Content/directory discovery paths. The active default is the flat `directories.txt` (referenced by `config/vulnhunter.json` → `dirfinder.wordlist`). |
| `files/` | Interesting file names (backups, configs, source maps). |
| `subdomains/` | Subdomain guesses for passive/active enumeration. |
| `api/` | Common API documentation and endpoint paths. |
| `parameters/` | Parameter name guesses for hypothesis generation. |
| `graphql/` | GraphQL operation names and introspection probes. |
| `technologies/` | Technology/fingerprint markers. |
| `custom/` | Your own lists, never committed to shared repos. |

The flat `directories.txt`, `parameters.txt` and `graphql.txt` files are the
small, committed default lists the engine and control panel load directly. The
category directories hold curated supplements and room for larger community lists
without bloating the defaults.

## Sources and licenses

All bundled lists are hand-written examples, so they carry no upstream license.
When you add community lists, record their origin and license here:

- SecLists — MIT — https://github.com/danielmiessler/SecLists
- assetnote wordlists — https://wordlists.assetnote.io/
- OneListForAll — MIT — https://github.com/six2dez/OneListForAll

## Rules

- Never commit unnecessarily large lists (keep them under a few thousand lines
  or reference them externally).
- Never point the harness at a list designed for destructive fuzzing or
  injection payloads; this engine performs discovery, not exploitation.
- Add larger lists locally or pass `--wordlist /path/to/list` directly.
- `custom/` is git-ignored-friendly: use it for program-specific names.
