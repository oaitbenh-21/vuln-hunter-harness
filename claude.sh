#!/usr/bin/env bash
# Launch Claude Code for a VulnHunter LLM agent. The LLM runtime config
# (base_url, api_key, model) is read from config/local.json (gitignored).
# Already-exported environment variables win over the config file.
set -u

ROOT="$(cd "$(dirname "$0")" && pwd)"
CFG="$ROOT/config/local.json"

read_llm() {
  python3 - "$CFG" "$1" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    node = (data or {}).get("llm") or {}
    val = node.get(sys.argv[2])
    sys.stdout.write(val if isinstance(val, str) else "")
except Exception:
    pass
PY
}

export ANTHROPIC_BASE_URL="${ANTHROPIC_BASE_URL:-$(read_llm base_url)}"
export ANTHROPIC_AUTH_TOKEN="${ANTHROPIC_AUTH_TOKEN:-$(read_llm api_key)}"
export ANTHROPIC_MODEL="${ANTHROPIC_MODEL:-$(read_llm model)}"

# Sensible defaults so a bare `./claude.sh …` still works when config is empty.
: "${ANTHROPIC_BASE_URL:=https://api.deepseek.com/anthropic}"
: "${ANTHROPIC_MODEL:=deepseek-v4-pro[1m]}"

exec claude ${ANTHROPIC_MODEL:+--model "$ANTHROPIC_MODEL"} "$@"
