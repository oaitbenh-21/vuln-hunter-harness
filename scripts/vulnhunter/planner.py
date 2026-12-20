"""Assessment planning, delegation hints and progress tracking."""

from __future__ import annotations

from typing import Any

from .config import Workspace
from .models import Asset, PlanTask
from .scope import Scope
from .storage import Store
from .utils import stable_id, utc_now


AGENT_FOR_MODULE = {
    "scope": "planner",
    "policy": "planner",
    "strategy": "planner",
    "recon": "worker",
    "surface": "worker",
    "dirs": "worker",
    "misconfig": "worker",
    "api": "worker",
    "graphql": "worker",
    "web": "pentest",
    "review": "validator",
    "report": "reporter",
}


def _task(phase: str, module: str, description: str, priority: int, command: str, target: str = "") -> PlanTask:
    return PlanTask(
        id=stable_id(phase, module, target, length=10),
        phase=phase,
        module=module,
        agent=AGENT_FOR_MODULE.get(module, "planner"),
        description=description,
        priority=priority,
        command=command,
        target=target,
    )


def _pattern_base_url(pattern: str) -> str:
    """Return a concrete, scope-checkable base URL for a scope entry, or ''."""
    p = (pattern or "").strip()
    if not p or "*" in p or p.startswith("="):
        return ""
    if p.startswith(("http://", "https://")):
        return p if p.endswith("/") else p + "/"
    if "/" in p or ":" in p:
        return ""
    return f"https://{p}/"


def build_plan(ws: Workspace, store: Store, scope: Scope) -> list[PlanTask]:
    assets: list[Asset] = store.load_assets()
    live_hosts = [a for a in assets if a.status and a.status < 500]
    tech: set[str] = set()
    for a in assets:
        tech.update(a.tech)
    urls = [a.url for a in live_hosts] or [u for u in (_pattern_base_url(p) for p in scope.in_scope) if u]
    primary = sorted(urls)[0] if urls else ""

    tasks: list[PlanTask] = [
        _task("0-scope", "scope", "Confirm authorization, scope, rate limits and written rules in programs/<target>/.", 1,
              "python3 scripts/vh scope show"),
        _task("0-policy", "policy", "Analyze program rules into policy (eligible/prohibited classes, approvals, required headers).", 1,
              "python3 scripts/vh policy analyze"),
    ]
    if not assets:
        tasks.append(
            _task("1-recon", "recon", "Enumerate passive subdomains and probe live HTTP services.", 1,
                  "python3 scripts/vh recon --active", primary)
        )
    else:
        tasks.append(
            _task("1-recon", "recon", "Refresh passive recon and live-host inventory.", 2,
                  "python3 scripts/vh recon", primary)
        )

    tasks.append(
        _task("2-surface", "surface", "Fingerprint live assets and rank the attack surface (API, GraphQL, auth, uploads).", 2,
              "python3 scripts/vh fingerprint --all", primary)
    )
    tasks.append(
        _task("2-strategy", "strategy", "Generate prioritized hypothesis-driven tests; review approval-gated classes with the operator.", 2,
              "python3 scripts/vh strategy generate", primary)
    )

    has_graphql = any("graphql" in u.lower() for u in urls) or any("GraphQL" in t or "GraphiQL" in t for t in tech)
    has_api = any(("api" in u.lower()) for u in urls) or any("Swagger" in t for t in tech)
    if has_graphql:
        tasks.append(
            _task("5-graphql", "graphql", "Bounded introspection and authorization review of GraphQL endpoints.", 2,
                  "python3 scripts/vh graphql --all", primary)
        )
    if has_api:
        tasks.append(
            _task("5-api", "api", "Fetch OpenAPI/Swagger and review auth, BOLA and mass-assignment surfaces.", 3,
                  "python3 scripts/vh api --all", primary)
        )

    tasks.append(
        _task("6-web", "web", "Execute approved hypotheses from results/<target>/strategy.json via the guarded engine; record candidates in the graph.", 2,
              "python3 scripts/vh artex task_brief", primary)
    )
    tasks.append(
        _task("7-review", "review", "Independently validate every candidate finding with the validation gate.", 1,
              "python3 scripts/vh validate --all")
    )
    tasks.append(
        _task("8-report", "report", "Write submission-ready reports for validated findings.", 2,
              "python3 scripts/vh report --all --min-severity low")
    )
    tasks.append(
        _task("3-hardening", "misconfig", "Check security headers, CORS, cookies and TLS on live HTTPS assets.", 4,
              "python3 scripts/vh misconfig --all", primary)
    )

    for a in live_hosts[:10]:
        tasks.append(
            _task("4-content", "dirs", f"Content discovery on {a.url} with rate limits and filtering.", 4,
                  f"python3 scripts/vh dirs --url {a.url}", a.url)
        )

    # preserve existing statuses by id
    existing = {t.id: t for t in store.load_plan()}
    for t in tasks:
        old = existing.get(t.id)
        if old:
            t.status = old.status
            t.notes = old.notes
            t.updated_at = old.updated_at

    tasks.sort(key=lambda t: (t.priority, t.phase))
    store.save_plan(tasks)
    store.mark_module("planner", "done", tasks=len(tasks))
    return tasks


def set_status(store: Store, task_id: str, status: str, notes: str = "") -> PlanTask:
    if status not in {"pending", "in_progress", "done", "skipped", "blocked"}:
        raise SystemExit(f"Invalid status: {status}")
    tasks = store.load_plan()
    matches = [t for t in tasks if t.id == task_id or t.id.startswith(task_id)]
    if len(matches) != 1:
        raise SystemExit(f"Task id not found or ambiguous: {task_id}")
    task = matches[0]
    task.status = status
    if notes:
        task.notes = notes
    task.updated_at = utc_now()
    store.save_plan(tasks)
    return task


def render_plan(tasks: list[PlanTask]) -> str:
    lines = ["# Assessment Plan", "", "| Priority | Phase | Agent | Status | Task | Command |", "|---|---|---|---|---|---|"]
    for t in tasks:
        lines.append(f"| {t.priority} | {t.phase} | `{t.agent}` | {t.status} | {t.description} | `{t.command}` |")
    lines.append("")
    return "\n".join(lines)


def status_report(ws: Workspace, store: Store, scope: Scope) -> dict[str, Any]:
    snap = store.snapshot()
    return {
        "target": ws.target,
        "program": scope.program,
        "authorized": scope.authorized,
        "in_scope": scope.in_scope,
        "out_of_scope": scope.out_of_scope,
        "assets": snap["assets"],
        "live_assets": snap["live_assets"],
        "tasks": snap["tasks"],
        "tasks_by_status": snap["tasks_by_status"],
        "findings": snap["findings"],
        "findings_by_severity": snap["findings_by_severity"],
        "next_task": snap["next_task"],
    }


def _format_counts(counts: dict[str, int]) -> str:
    if not counts:
        return "none"
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))


def render_status(status: dict[str, Any]) -> str:
    lines = [
        f"# VulnHunter Status — {status['target']}",
        "",
        f"- Program: {status['program'] or '-'}",
        f"- Authorized: **{status['authorized']}**",
        f"- In scope: {', '.join(status['in_scope']) or '-'}",
        f"- Out of scope: {', '.join(status['out_of_scope']) or '-'}",
        f"- Assets: {status['assets']} ({status['live_assets']} live)",
        f"- Findings: {status['findings']} ({_format_counts(status['findings_by_severity'])})",
        f"- Tasks: {status['tasks']} ({_format_counts(status['tasks_by_status'])})",
    ]
    nxt = status.get("next_task")
    if nxt:
        lines += ["", f"**Next:** [{nxt['status']}] {nxt['description']}", f"`{nxt['command']}`"]
    lines.append("")
    return "\n".join(lines)
