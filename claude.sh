#!/usr/bin/env bash
export ANTHROPIC_BASE_URL="https://api.deepseek.com/anthropic"
export ANTHROPIC_AUTH_TOKEN="sk-ea1db7d2412a41c6b986d68576182aeb"
export ANTHROPIC_MODEL="deepseek-v4-pro[1m]"
exec claude --model deepseek-v4-pro[1m] "$@"
