---
description: Safe GET/HEAD content and directory discovery with filtering and rate limits. Usage: /vh-dirs --url <base-url> [--wordlist path] [--ext .php] [--target name]
agent: dir_finder
subagent: true
---

# /vh-dirs

Discover reachable paths without downloading sensitive content.

1. `python3 scripts/vh scope check <base-url>` — stop if denied.
2. Run the curated list:
   `python3 scripts/vh dirs --url <base-url> --wordlist wordlists/directories.txt`
   Add `--ext` only when the technology suggests it.
3. Review `results/<target>/endpoints/dirs-<host>.json`.
4. For interesting hits, confirm only status, content type, length, and auth
   requirement. Never download archives, databases, `.env`, keys or backups; the
   engine uses `HEAD` for those on purpose.
5. Record sensitive exposures as candidates and hand them to `/vh-review`.
6. Summarize hits and which ones need review.

Arguments: `$ARGUMENTS`
