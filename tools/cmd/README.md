# Command-line tools

This directory is the documentation home for the external command-line tools the
engine can drive. The single source of truth for what a tool can do, how it is
invoked, and its risk class is the registry in `scripts/vulnhunter/tools_registry.py`.

Run:

```bash
python3 scripts/vh tools          # install state of every registered tool
python3 scripts/vh tools ffuf     # one tool's full spec
```

Agents must not invent shell commands or flags. If a capability is needed, add it
to the registry first, then reference it. See `docs/tooling.md` for install notes
and the risk-class definitions.
