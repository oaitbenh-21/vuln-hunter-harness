# VulnHunter — development and operations tasks.

SHELL := /bin/bash
PYTHON ?= python3

.PHONY: help install sync sync-check test test-python test-ts typecheck lint build engine tools clean

help: ## List available targets
	@echo "VulnHunter targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Install optional dependencies (engine is stdlib-only; these are convenience)
	$(PYTHON) -m pip install -r requirements.txt || true

sync: ## Regenerate OpenCode + Claude agents from agents/
	$(PYTHON) scripts/sync_agents.py

sync-check: ## Fail if .opencode/agents/ or .claude/agents/ is stale
	$(PYTHON) scripts/sync_agents.py --check

test: test-python test-ts ## Run the full test suite

test-python: ## Run the Python (stdlib unittest) suite
	PYTHONPATH=scripts $(PYTHON) -m unittest discover -s tests -t .

test-ts: ## Run the TypeScript (node:test) suite (in web/)
	cd web && npm test

typecheck: ## Type-check the control panel
	cd web && npm run typecheck

lint: ## Lint the control panel
	cd web && npm run lint

build: ## Build the Next.js control panel
	cd web && npm run build

engine: ## Show the engine command help
	$(PYTHON) scripts/vh --help

tools: ## Report the tool registry install state
	$(PYTHON) scripts/vh tools

clean: ## Remove Python bytecode and caches
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	find . -name '*.pyc' -delete
	rm -rf .pytest_cache .mypy_cache .ruff_cache
