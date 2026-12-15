"""Passive-first reconnaissance and HTTP service discovery."""

from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

from .config import Workspace
from .fingerprint import fingerprint, merge_fingerprints
from .http_client import HttpClient
from .models import Asset
from .storage import Store
from .tools_registry import (
    PASSIVE_SUBDOMAIN_TOOLS,
    command_for,
    get as get_tool,
    installed as tool_installed,
)
from .utils import ensure_dir, read_text, uniq, url_host, write_text


def available_providers(requested: Iterable[str] | None = None) -> list[str]:
    requested = list(requested or PASSIVE_SUBDOMAIN_TOOLS)
    return [p for p in requested if tool_installed(p)]


def enumerate_subdomains(domain: str, providers: Iterable[str] | None = None, timeout: int = 180) -> list[str]:
    results: list[str] = []
    found_tools: list[str] = []
    for provider in providers or PASSIVE_SUBDOMAIN_TOOLS:
        cmd = command_for(provider, target=domain)
        if not cmd or not get_tool(provider):
            continue
        found_tools.append(provider)
        argv = cmd
        try:
            proc = subprocess.run(
                argv, capture_output=True, text=True, timeout=timeout, check=False
            )
            for line in (proc.stdout or "").splitlines():
                host = line.strip().lower()
                if host and "." in host and not host.startswith(("http://", "https://")):
                    results.append(host)
        except (subprocess.TimeoutExpired, OSError):
            continue
    results = uniq(results)
    return sorted(results)


def dns_resolve(hosts: Iterable[str]) -> dict[str, list[str]]:
    import socket

    out: dict[str, list[str]] = {}
    for host in hosts:
        try:
            infos = socket.getaddrinfo(host, None)
            out[host] = sorted({i[4][0] for i in infos})
        except socket.gaierror:
            out[host] = []
    return out


def probe_http(hosts: Iterable[str], client: HttpClient, max_workers: int = 4) -> list[Asset]:
    assets: list[Asset] = []

    def candidates_for(host: str) -> list[str]:
        # A host may arrive scheme-less (`localhost:3001`) or as a full URL
        # (`http://localhost:3001/`). Never prepend a scheme to an existing URL.
        if "://" in host:
            return [host if host.endswith("/") else host + "/"]
        return [f"{scheme}://{host}/" for scheme in ("https", "http")]

    def probe(host: str) -> Asset | None:
        for url in candidates_for(host):
            decision = client.scope.check(url)
            if not decision.allowed:
                continue
            resp = client.probe(url)
            if resp.status == 0 and not resp.blocked:
                continue
            fp = fingerprint(resp) if resp.status and not resp.blocked else {}
            return Asset(
                host=urlparse(url).netloc.lower() or host,
                url=url,
                status=resp.status,
                title=fp.get("title", ""),
                server=fp.get("server", ""),
                tech=fp.get("tech", []),
                headers={k: v for k, v in resp.headers.items()},
                source="http-probe",
                in_scope=True,
            )
        return None

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = {pool.submit(probe, h): h for h in uniq(hosts)}
        for fut in as_completed(futures):
            try:
                asset = fut.result()
            except Exception:  # noqa: BLE001
                asset = None
            if asset is not None:
                assets.append(asset)
    return sorted(assets, key=lambda a: a.url)


def run(
    ws: Workspace,
    store: Store,
    client: HttpClient,
    *,
    domains: list[str],
    hosts: list[str] | None = None,
    active: bool = False,
    providers: list[str] | None = None,
    probe: bool = True,
    max_workers: int = 4,
) -> dict[str, Any]:
    ensure_dir(ws.recon_dir)
    hosts = list(hosts or [])
    for d in domains:
        hosts.append(d)
    if active:
        for d in domains:
            hosts.extend(enumerate_subdomains(d, providers))
    hosts = [h.strip().lower() for h in uniq(hosts) if h.strip()]

    in_scope_hosts: list[str] = []
    skipped: list[dict[str, str]] = []
    for h in hosts:
        decision = client.scope.check(h if "://" in h else f"https://{h}/")
        if decision.allowed:
            in_scope_hosts.append(h)
        else:
            skipped.append({"host": h, "reason": decision.reason})

    write_text(ws.recon_dir / "subdomains.txt", "\n".join(sorted(set(in_scope_hosts))) + "\n")
    dns = dns_resolve([h for h in in_scope_hosts if "://" not in h]) if in_scope_hosts else {}
    store.write_json("reconnaissance/dns.json", dns)

    assets: list[Asset] = []
    if probe and in_scope_hosts:
        assets = probe_http(in_scope_hosts, client, max_workers=max_workers)
        store.upsert_assets(assets)

    summary = {
        "domains": domains,
        "candidate_hosts": len(hosts),
        "in_scope_hosts": len(in_scope_hosts),
        "live_assets": len(assets),
        "skipped": skipped,
        "providers_available": available_providers(providers),
        "active": active,
        "hosts": in_scope_hosts,
        "assets": [a.to_dict() for a in assets],
    }
    store.write_json("reconnaissance/recon.json", summary)
    store.mark_module("recon", "done", live_assets=len(assets), in_scope_hosts=len(in_scope_hosts))
    return summary


def load_hosts_from_file(path: str | Path) -> list[str]:
    return [
        line.strip()
        for line in read_text(path).splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def host_key(asset: Asset) -> str:
    return asset.host or url_host(asset.url)
