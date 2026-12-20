"""VulnHunter command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .audit import AuditLog
from .config import Workspace, load_config
from .http_client import Response, client_from_config
from .models import Asset, Finding
from .artex import ArtexGraph
from .planner import build_plan, render_plan, render_status, set_status, status_report
from .policy import analyze_program, compliance_report, write_policy
from .strategy import generate_strategy, render_strategy, write_test_plan
from .report import render_finding, render_index, run as report_run, run_json
from .scope import Scope, ScopeViolation
from .storage import Store
from .utils import PROJECT_ROOT, ensure_dir, url_host, write_text


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def resolve_program_dir(root: Path, target: str, program: str | None) -> Path:
    if program:
        p = Path(program)
        if not p.is_absolute():
            p = root / "programs" / program
        if not p.exists():
            # allow explicit relative path
            alt = root / program
            if alt.exists():
                return alt
        return p
    return root / "programs" / target


def make_workspace(args: argparse.Namespace) -> Workspace:
    root = Path(args.root).resolve() if getattr(args, "root", None) else PROJECT_ROOT
    cfg = load_config(args.config, root)
    program_arg = getattr(args, "program", None)
    program_slug = Path(program_arg).name if program_arg else None
    target = args.target or program_slug or cfg["engine"]["target"]
    if args.programs_dir:
        cfg["engine"]["programs_dir"] = args.programs_dir
    if args.results_dir:
        cfg["engine"]["results_dir"] = args.results_dir
    ws = Workspace(root=root, config=cfg, target=target).ensure()
    return ws


def load_scope(ws: Workspace, args: argparse.Namespace) -> Scope:
    program_dir = resolve_program_dir(ws.root, ws.target, getattr(args, "program", None))
    return Scope.from_directory(program_dir)


def make_client(ws: Workspace, scope: Scope, args: argparse.Namespace | None = None):
    cfg = ws.config
    if args is not None:
        if getattr(args, "rps", None):
            scope.rps = float(args.rps)
        if getattr(args, "insecure", False):
            cfg["http"]["verify_tls"] = False
        if getattr(args, "profile", None):
            cfg["safety"]["execution_profile"] = args.profile
    audit = AuditLog(ws.audit_path())
    loader = None
    try:
        program_dir = resolve_program_dir(ws.root, ws.target, getattr(args, "program", None))
        if (program_dir / "scope.md").exists() or (program_dir / "scope.json").exists():
            loader = lambda: Scope.from_directory(program_dir)  # noqa: E731
    except Exception:  # noqa: BLE001 - explicit scope below still applies
        loader = None
    return client_from_config(scope, audit, cfg, scope_loader=loader)


def emit(args: argparse.Namespace, data: Any, human: str) -> None:
    if getattr(args, "json", False):
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(human)


def live_assets(store: Store) -> list[Asset]:
    return [a for a in store.load_assets() if a.url and (a.status == 0 or a.status < 500)]


def scope_domains(scope: Scope) -> list[str]:
    domains: list[str] = []
    for p in scope.in_scope:
        if p.startswith(("http://", "https://")) or "/" in p:
            continue
        host = p.lstrip("*.").strip()
        if "." in host:
            domains.append(host)
    return sorted(set(domains))


def parse_headers(values: Sequence[str] | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    for raw in values or []:
        if ":" not in raw:
            continue
        k, v = raw.split(":", 1)
        headers[k.strip()] = v.strip()
    return headers


# ---------------------------------------------------------------------------
# command handlers
# ---------------------------------------------------------------------------


def cmd_scope(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    if args.scope_action == "check":
        decision = scope.check(args.target_url)
        emit(args, decision.to_dict(), _scope_check_text(args.target_url, decision))
        return 0 if decision.allowed else 3
    data = scope.to_dict()
    human = "\n".join(
        [
            f"Program: {scope.program or '-'} ({scope.platform or 'unknown platform'})",
            f"Authorized: {scope.authorized}",
            f"Authorization ref: {scope.authorization_reference or '-'}",
            f"Rate limit: {scope.rps} rps / {scope.max_requests_per_minute} rpm, concurrency {scope.concurrency}, max run requests {scope.max_requests_per_run or 'default'}",
            f"Execution profile: {scope.execution_profile or 'active_safe (default)'}",
            f"Local lab: {scope.local_lab}",
            f"In scope ({len(scope.in_scope)}): " + (", ".join(scope.in_scope) or "-"),
            f"Out of scope ({len(scope.out_of_scope)}): " + (", ".join(scope.out_of_scope) or "-"),
            f"Forbidden actions ({len(scope.forbidden_actions)}): " + (", ".join(scope.forbidden_actions) or "-"),
            f"Source files: {', '.join(scope.source_files) or '-'}",
        ]
    )
    emit(args, data, human)
    return 0


def _scope_check_text(target: str, decision) -> str:
    verdict = "ALLOWED" if decision.allowed else "BLOCKED"
    return f"{verdict} {target} — {decision.reason}" + (f" (matched: {decision.matched_pattern})" if decision.matched_pattern else "")


def cmd_plan(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    tasks = build_plan(ws, store, scope)
    render = render_plan(tasks)
    write_text(ws.results_dir / "plan.md", render)
    emit(args, [t.to_dict() for t in tasks], render)
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    store = Store(ws)
    task = set_status(store, args.task_id, args.status, args.notes or "")
    emit(args, task.to_dict(), f"{task.id}: {task.status} — {task.description}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    status = status_report(ws, store, scope)
    render = render_status(status)
    write_text(ws.results_dir / "status.md", render)
    emit(args, status, render)
    return 0


def cmd_policy(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    program_dir = resolve_program_dir(ws.root, ws.target, getattr(args, "program", None))
    policy = analyze_program(program_dir)
    out = ws.root / "results" / program_dir.name / "program-policy.json"
    write_policy(policy, out)
    report = compliance_report(policy)
    if args.policy_action == "report":
        emit(args, policy.to_dict(), report)
        return 0
    emit(args, policy.to_dict(), f"Wrote {out}\n\n{report}")
    return 0 if policy.ready else 1


def cmd_strategy(args: argparse.Namespace) -> int:
    if getattr(args, "program", None) and not getattr(args, "target", None):
        args.target = Path(args.program).name  # results land under the program slug
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    program_dir = resolve_program_dir(ws.root, ws.target, getattr(args, "program", None))
    policy = analyze_program(program_dir)
    tests = generate_strategy(policy, scope, store.load_assets(), store.load_findings())
    write_test_plan(ArtexGraph(ws), tests)
    write_text(ws.results_dir / "strategy.json", json.dumps([t.to_dict() for t in tests], indent=2, ensure_ascii=False))
    render = render_strategy(tests)
    write_text(ws.results_dir / "strategy.md", render)
    emit(args, [t.to_dict() for t in tests], render)
    return 0 if tests else 1


def cmd_recon(args: argparse.Namespace) -> int:
    from .recon import load_hosts_from_file, run as recon_run

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    client = make_client(ws, scope, args)
    domains = list(args.domain or []) or scope_domains(scope)
    hosts = list(args.hosts or [])
    if args.hosts_file:
        hosts.extend(load_hosts_from_file(args.hosts_file))
    if not domains and not hosts:
        raise SystemExit("No domains or hosts. Pass --domain, --hosts, or define domains in the program scope.")
    summary = recon_run(
        ws,
        store,
        client,
        domains=domains,
        hosts=hosts,
        active=args.active,
        providers=args.providers,
        probe=not args.no_probe,
        max_workers=args.workers,
    )
    human = (
        f"Recon complete: {summary['in_scope_hosts']} in-scope hosts, {summary['live_assets']} live assets, "
        f"{len(summary['skipped'])} skipped (out of scope). Results: {ws.recon_dir}/"
    )
    emit(args, summary, human)
    return 0


def cmd_fingerprint(args: argparse.Namespace) -> int:
    from .fingerprint import fingerprint, merge_fingerprints, tech_summary

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    client = make_client(ws, scope, args)
    if args.all:
        targets = [a.url for a in live_assets(store)]
        if not targets:
            raise SystemExit("No assets recorded. Run `vh recon` first or pass a URL.")
    else:
        if not args.url:
            raise SystemExit("Provide a URL or --all.")
        targets = [args.url]

    results: list[dict[str, Any]] = []
    updated: list[Asset] = []
    for url in targets:
        resp = client.get(url)
        if resp.blocked:
            results.append({"url": url, "error": resp.error})
            continue
        fp = fingerprint(resp)
        results.append(fp)
        updated.append(
            Asset(
                host=url_host(url),
                url=url,
                status=resp.status,
                title=fp.get("title", ""),
                server=fp.get("server", ""),
                tech=fp.get("tech", []),
                headers={k: v for k, v in resp.headers.items()},
                source="fingerprint",
            )
        )
    if updated:
        store.upsert_assets(updated)
    payload = {"fingerprints": results, "tech_summary": tech_summary(results)}
    store.write_json("reconnaissance/fingerprints.json", payload)
    write_text(ws.data_dir / f"fingerprints/{ws.target}-fingerprints.json", json.dumps(payload, indent=2))
    human = "Fingerprints:\n" + "\n".join(
        f"- {r.get('url')}: {r.get('status')} {', '.join(r.get('tech', []))}" for r in results
    )
    emit(args, payload, human)
    return 0


def cmd_dirs(args: argparse.Namespace) -> int:
    from .dirfinder import run as dir_run

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    client = make_client(ws, scope, args)
    if not args.url:
        raise SystemExit("Pass --url <base-url>.")
    wordlist = args.wordlist or ws.config["dirfinder"]["wordlist"]
    wordlist_path = Path(wordlist)
    if not wordlist_path.is_absolute():
        wordlist_path = ws.root / wordlist_path
    if not wordlist_path.exists():
        raise SystemExit(f"Wordlist not found: {wordlist_path}")
    extensions = args.ext or ws.config["dirfinder"]["extensions"]
    payload = dir_run(
        ws,
        store,
        client,
        base_url=args.url,
        wordlist_path=str(wordlist_path),
        extensions=extensions,
        concurrency=args.concurrency or ws.config["dirfinder"]["concurrency"],
        max_urls=args.max_urls or ws.config["dirfinder"]["max_urls"],
        match_regex=args.match or "",
        exclude_regex=args.exclude or "",
    )
    human = (
        f"Content discovery on {payload['base_url']}: tested {payload['tested']}, "
        f"{len(payload['hits'])} hits, {len(payload['interesting'])} interesting."
    )
    for hit in payload["interesting"]:
        human += f"\n- [{hit['status']}] {hit['url']} — {hit['interesting']}"
    emit(args, payload, human)
    return 0


def cmd_misconfig(args: argparse.Namespace) -> int:
    from .misconfig import analyze

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    client = make_client(ws, scope, args)
    if args.all:
        targets = [a.url for a in live_assets(store) if a.url.startswith("http")]
        if not targets:
            raise SystemExit("No assets recorded. Run `vh recon` first or pass a URL.")
    else:
        if not args.url:
            raise SystemExit("Provide a URL or --all.")
        targets = [args.url]

    all_findings: list[Finding] = []
    for url in targets:
        found = analyze(url, client, check_tls=not args.no_tls)
        all_findings.extend(found)
    if all_findings:
        store.add_findings(all_findings)
    store.mark_module("misconfig", "done", targets=len(targets), findings=len(all_findings))
    payload = {"targets": targets, "findings": [f.to_dict() for f in all_findings]}
    human = f"Misconfiguration review: {len(targets)} target(s), {len(all_findings)} observation(s)."
    for f in sorted(all_findings, key=lambda x: x.sort_key())[:20]:
        human += f"\n- [{f.severity}] {f.title} — {f.endpoint}"
    emit(args, payload, human)
    return 0


def cmd_graphql(args: argparse.Namespace) -> int:
    from .graphql import analyze_and_store

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    client = make_client(ws, scope, args)
    if args.all:
        targets = [a.url for a in live_assets(store)]
        if not targets:
            raise SystemExit("No assets recorded. Run `vh recon` first or pass a URL.")
    else:
        if not args.url:
            raise SystemExit("Provide a URL or --all.")
        targets = [args.url]

    results = []
    for base in targets:
        results.append(
            analyze_and_store(
                ws,
                store,
                client,
                base_url=base,
                endpoint=args.endpoint or "",
                candidates=ws.config["graphql"]["endpoints"],
            )
        )
    found = [r for r in results if r.get("endpoint")]
    payload = {"results": results}
    if len(results) == 1:
        payload = results[0]
    human = (
        f"GraphQL review: {len(found)} endpoint(s) found of {len(results)} target(s)."
        + "".join(
            f"\n- {r.get('endpoint')} introspection={r.get('introspection_enabled')}" for r in found
        )
    )
    emit(args, payload, human)
    return 0


def cmd_api(args: argparse.Namespace) -> int:
    from .api import run as api_run

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    client = make_client(ws, scope, args)
    if args.all:
        targets = [a.url for a in live_assets(store)]
        if not targets:
            raise SystemExit("No assets recorded. Run `vh recon` first or pass a URL.")
    else:
        if not args.url:
            raise SystemExit("Provide a URL or --all.")
        targets = [args.url]

    results = []
    for base in targets:
        results.append(api_run(ws, store, client, base_url=base, spec_paths=args.spec_paths))
    found = [r for r in results if r.get("found")]
    payload = {"results": results} if len(results) != 1 else results[0]
    human = f"API review: {len(found)} specification(s) found of {len(results)} target(s)."
    for r in found:
        human += f"\n- {r.get('spec_url')} ({len(r.get('operations', []))} operations)"
    emit(args, payload, human)
    return 0


def cmd_http(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    client = make_client(ws, scope, args)
    headers = parse_headers(args.header)
    body = args.data.encode("utf-8") if args.data else None
    resp: Response = client.request(
        args.method,
        args.url,
        headers=headers,
        body=body,
        allow_state_changing=args.allow_state_changing,
    )
    data = {
        "url": resp.url,
        "status": resp.status,
        "reason": resp.reason,
        "blocked": resp.blocked,
        "error": resp.error,
        "headers": resp.headers,
        "body": resp.excerpt(3000),
    }
    human_lines = [
        f"{args.method.upper()} {resp.url}",
        f"Status: {resp.status} {resp.reason}" + (f" (BLOCKED: {resp.error})" if resp.blocked else ""),
        "",
        "\n".join(f"{k}: {v}" for k, v in resp.raw_headers),
        "",
        resp.excerpt(2000),
    ]
    emit(args, data, "\n".join(human_lines))
    return 0


def cmd_findings(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    findings = store.load_findings()
    if args.severity:
        from .cvss import severity_rank

        findings = [f for f in findings if severity_rank(f.severity) >= severity_rank(args.severity)]
    if args.status:
        findings = [f for f in findings if f.status == args.status]
    if args.finding_id:
        f = store.get_finding(args.finding_id)
        if not f:
            raise SystemExit(f"Finding not found: {args.finding_id}")
        emit(args, f.to_dict(), render_finding(f, program=scope.program, platform=scope.platform))
        return 0
    findings = sorted(findings, key=lambda f: f.sort_key())
    human = f"{len(findings)} finding(s)."
    for f in findings:
        human += f"\n- [{f.severity}] {f.id} {f.title} ({f.status}, {f.confidence:.0%}) — {f.endpoint}"
    emit(args, [f.to_dict() for f in findings], human)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    from .artex import ArtexTools
    from .policy import analyze_program
    from .validation import validate_finding

    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    program_dir = resolve_program_dir(ws.root, ws.target, getattr(args, "program", None))
    policy = analyze_program(program_dir)
    findings = store.load_findings()
    if args.all:
        targets = findings
    elif args.finding_id:
        f = store.get_finding(args.finding_id)
        if not f:
            raise SystemExit(f"Finding not found: {args.finding_id}")
        targets = [f]
    else:
        raise SystemExit("Pass a finding id or --all.")

    tools = ArtexTools(ws, scope, store=store, agent="validator")
    decisions: dict[str, int] = {}
    results = []
    for f in targets:
        decision = validate_finding(f, scope, policy, findings, agent="validator", ws=ws)
        tools.call(
            "record_validation",
            {
                "finding_id": f.id,
                "decision": decision.decision,
                "reasoning": decision.reasoning,
                "evidence_refs": decision.evidence_refs,
                "checks": [c.to_dict() for c in decision.checks],
            },
        )
        decisions[decision.decision] = decisions.get(decision.decision, 0) + 1
        results.append({"id": f.id, "title": f.title, "decision": decision.decision, "confidence": decision.confidence})

    payload = {"results": results, "decisions": decisions}
    human = f"Validated {len(results)} finding(s): {decisions}"
    emit(args, payload, human)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    # alias of validate --all
    args.all = True
    args.finding_id = None
    return cmd_validate(args)


def cmd_ingest(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    raw = args.file
    if raw == "-":
        payload = sys.stdin.read()
    else:
        payload = Path(raw).read_text(encoding="utf-8")
    data = json.loads(payload)
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise SystemExit("Ingest input must be a finding object or a list of findings.")
    findings: list[Finding] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        item.setdefault("agent", args.agent or "worker")
        if not item.get("asset") and item.get("endpoint"):
            item["asset"] = url_host(item["endpoint"])
        f = Finding.from_dict(item)
        # Ingest is a discovery input: never trust a caller-supplied validated /
        # rejected / duplicate status or validation record.
        if f.status in ("validated", "rejected", "duplicate"):
            f.status = "candidate"
        f.validation = {}
        f.validation_history = []
        if f.status in ("candidate", "needs_review", "informational"):
            decision = scope.check(f.endpoint or f.asset)
            if not decision.allowed:
                print(f"[skip] {f.title}: {decision.reason}", file=sys.stderr)
                continue
        findings.append(f)
    if findings:
        store.add_findings(findings)
    emit(
        args,
        {"ingested": len(findings), "ids": [f.id for f in findings]},
        f"Ingested {len(findings)} finding(s): " + ", ".join(f.id for f in findings),
    )
    return 0


def cmd_artex(args: argparse.Namespace) -> int:
    from .artex import ArtexToolError, call_tool, render_human

    if getattr(args, "program", None) and not getattr(args, "target", None):
        args.target = Path(args.program).name
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    if args.input:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    else:
        raw = args.args or "{}"
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON arguments for artex: {exc}") from exc
    if not isinstance(payload, dict):
        raise SystemExit("ARTEX tool arguments must be a JSON object.")
    try:
        result = call_tool(
            args.tool,
            payload,
            ws=ws,
            scope=scope,
            store=store,
            agent=getattr(args, "agent", None) or "worker",
        )
    except ArtexToolError as exc:
        emit(args, {"ok": False, "error": str(exc)}, f"[artex] error: {exc}")
        return 1
    emit(args, result, render_human(args.tool, result))
    return 0


def cmd_tools(args: argparse.Namespace) -> int:
    from .tools_registry import TOOLS, check_installed

    if args.tool:
        for tool in TOOLS:
            if tool.name == args.tool:
                emit(args, tool.to_dict(), _render_tool(tool))
                return 0
        raise SystemExit(f"Unknown tool: {args.tool}")
    report = check_installed()
    if getattr(args, "json", False):
        emit(args, report, "")
        return 0
    lines = [
        f"VulnHunter tool registry — {report['installed']}/{report['total']} installed",
        "",
    ]
    for tool in TOOLS:
        mark = "ok" if tool.to_dict()["installed"] else "missing"
        lines.append(f"[{mark:<7}] {tool.name:<12} ({tool.category}) {tool.risk}")
    lines += [
        "",
        "Missing: " + (", ".join(report["absent"]) or "-"),
    ]
    print("\n".join(lines))
    return 0


def _render_tool(tool) -> str:
    d = tool.to_dict()
    return "\n".join(
        [
            f"{d['name']} ({d['category']}) — {d['risk']}",
            f"Purpose: {d['purpose']}",
            f"Install: {d['install']}",
            f"Command: {' '.join(d['command'])}",
            f"Input: {d['input']}",
            f"Output: {d['output']}",
            f"Timeout: {d['timeout']}s | Concurrency: {d['concurrency']} | Rate: {d['rate_limit']}",
            f"Scope: {d['scope']} | Risk: {d['risk']} | Installed: {d['installed']}",
            f"Error handling: {d['error_handling']}",
            f"Logging: {d['logging']}",
        ]
    )


def cmd_report(args: argparse.Namespace) -> int:
    ws = make_workspace(args)
    scope = load_scope(ws, args)
    store = Store(ws)
    if args.json:
        print(run_json(store, args.finding or ""))
        return 0
    program_dir = resolve_program_dir(ws.root, ws.target, getattr(args, "program", None))
    policy = analyze_program(program_dir)
    policy_refs = [f"{r.source}: {r.text}" for r in policy.rules if r.category in ("scope", "eligible_vulnerabilities", "exclusions", "rate_limits")]
    result = report_run(
        ws,
        store,
        finding_id=args.finding or "",
        min_severity=args.min_severity,
        program=scope.program,
        platform=scope.platform,
        policy_refs=policy_refs,
    )
    human = f"Wrote {result['count']} report(s) to {ws.reports_dir}/ (skipped {result.get('skipped_unconfirmed', 0)} unconfirmed)"
    emit(args, result, human)
    return 0


# ---------------------------------------------------------------------------
# argument parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--target", help="Target name (defaults to config 'target')")
    common.add_argument("--program", help="Program directory name under programs/, or a path")
    common.add_argument("--config", help="Path to a config JSON file")
    common.add_argument("--root", help="Project root (defaults to repository root)")
    common.add_argument("--programs-dir", help="Override programs directory")
    common.add_argument("--results-dir", help="Override results directory")
    common.add_argument("--rps", type=float, help="Override requests per second")
    common.add_argument(
        "--profile",
        choices=["passive", "active_safe", "controlled_proof"],
        help="Execution profile (passive/active_safe allow safe methods only; controlled_proof allows explicitly approved state changes)",
    )
    common.add_argument("--insecure", action="store_true", help="Disable TLS verification (risky)")
    common.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    common.add_argument("-v", "--verbose", action="store_true")

    p = argparse.ArgumentParser(prog="vh", description="VulnHunter — authorized bug bounty harness")
    p.add_argument("--version", action="version", version=f"VulnHunter {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("scope", parents=[common], help="Show or check the program scope")
    sp.add_argument("scope_action", choices=["show", "check"])
    sp.add_argument("target_url", nargs="?", default="")
    sp.set_defaults(func=cmd_scope)

    sp = sub.add_parser("plan", parents=[common], help="Build/refresh the assessment plan")
    sp.set_defaults(func=cmd_plan)

    sp = sub.add_parser("task", parents=[common], help="Update a plan task status")
    sp.add_argument("task_id")
    sp.add_argument("status", choices=["pending", "in_progress", "done", "skipped", "blocked"])
    sp.add_argument("--notes", default="")
    sp.set_defaults(func=cmd_task)

    sp = sub.add_parser("status", parents=[common], help="Show progress summary")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("policy", parents=[common], help="Analyze program rules into a structured program-policy.json")
    sp.add_argument("policy_action", choices=["analyze", "report"], default="analyze")
    sp.set_defaults(func=cmd_policy)

    sp = sub.add_parser("strategy", parents=[common], help="Generate a prioritized, hypothesis-driven testing plan")
    sp.add_argument("strategy_action", choices=["generate"], default="generate")
    sp.set_defaults(func=cmd_strategy)

    sp = sub.add_parser("recon", parents=[common], help="Passive-first recon and HTTP probing")
    sp.add_argument("--domain", action="append", help="Root domain to enumerate (repeatable)")
    sp.add_argument("--hosts", action="append", help="Explicit host to include (repeatable)")
    sp.add_argument("--hosts-file", help="File with one host per line")
    sp.add_argument("--active", action="store_true", help="Run passive subdomain tools (still non-intrusive)")
    sp.add_argument("--providers", nargs="*", help="Passive providers: subfinder assetfinder amass")
    sp.add_argument("--no-probe", action="store_true", help="Skip HTTP probing")
    sp.add_argument("--workers", type=int, default=4)
    sp.set_defaults(func=cmd_recon)

    sp = sub.add_parser("fingerprint", parents=[common], help="Fingerprint one URL or all assets")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("url", nargs="?", default="")
    sp.set_defaults(func=cmd_fingerprint)

    sp = sub.add_parser("dirs", parents=[common], help="Safe content/directory discovery")
    sp.add_argument("--url", required=True)
    sp.add_argument("--wordlist")
    sp.add_argument("--ext", action="append", help="Extension to append (repeatable), e.g. --ext .php")
    sp.add_argument("--concurrency", type=int)
    sp.add_argument("--max-urls", type=int)
    sp.add_argument("--match", help="Only keep responses matching this regex")
    sp.add_argument("--exclude", help="Drop responses matching this regex")
    sp.set_defaults(func=cmd_dirs)

    sp = sub.add_parser("misconfig", parents=[common], help="Header/CORS/cookie/TLS review")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--no-tls", action="store_true")
    sp.add_argument("url", nargs="?", default="")
    sp.set_defaults(func=cmd_misconfig)

    sp = sub.add_parser("graphql", parents=[common], help="GraphQL discovery and introspection review")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--endpoint", help="Explicit GraphQL endpoint")
    sp.add_argument("url", nargs="?", default="")
    sp.set_defaults(func=cmd_graphql)

    sp = sub.add_parser("api", parents=[common], help="OpenAPI/Swagger discovery and review")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--spec-paths", nargs="*", help="Candidate specification paths")
    sp.add_argument("url", nargs="?", default="")
    sp.set_defaults(func=cmd_api)

    sp = sub.add_parser("http", parents=[common], help="Send one scope-guarded HTTP request")
    sp.add_argument("method")
    sp.add_argument("url")
    sp.add_argument("-H", "--header", action="append", help="Header 'Name: value' (repeatable)")
    sp.add_argument("--data", help="Request body (state-changing methods require --allow-state-changing)")
    sp.add_argument("--allow-state-changing", action="store_true")
    sp.set_defaults(func=cmd_http)

    sp = sub.add_parser("findings", parents=[common], help="List or show findings")
    sp.add_argument("finding_id", nargs="?", default="")
    sp.add_argument("--severity")
    sp.add_argument("--status")
    sp.set_defaults(func=cmd_findings)

    sp = sub.add_parser("ingest", parents=[common], help="Ingest finding JSON produced during manual testing")
    sp.add_argument("file", help="Path to a JSON finding (or list), or '-' for stdin")
    sp.add_argument("--agent", help="Agent name to attribute the finding to")
    sp.set_defaults(func=cmd_ingest)

    sp = sub.add_parser("validate", parents=[common], help="Run the independent validation gate on findings")
    sp.add_argument("finding_id", nargs="?", default="")
    sp.add_argument("--all", action="store_true")
    sp.set_defaults(func=cmd_validate)

    sp = sub.add_parser("review", parents=[common], help="Validate every finding (code review pass)")
    sp.set_defaults(func=cmd_review)

    sp = sub.add_parser("report", parents=[common], help="Generate markdown reports")
    sp.add_argument("--finding", help="Finding id")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--min-severity", default="informational")
    sp.set_defaults(func=cmd_report)

    sp = sub.add_parser(
        "artex",
        parents=[common],
        help="ARTEX-compatible graph tools (facts, assets, findings, goals, intents)",
    )
    sp.add_argument("tool", nargs="?", default="list_tools", help="ARTEX tool name (default: list_tools)")
    sp.add_argument("--args", default="{}", help="Tool arguments as a JSON object")
    sp.add_argument("--input", help="Path to a JSON file with tool arguments, or '-' for stdin")
    sp.add_argument("--agent", default="worker", help="Origin agent name recorded on writes")
    sp.set_defaults(func=cmd_artex)

    sp = sub.add_parser("tools", parents=[common], help="List the tool registry and install state")
    sp.add_argument("tool", nargs="?", default="", help="Show one tool's full spec")
    sp.set_defaults(func=cmd_tools)

    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ScopeViolation as exc:
        print(f"[scope] {exc}", file=sys.stderr)
        return 3
    except FileNotFoundError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\n[interrupted]", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
