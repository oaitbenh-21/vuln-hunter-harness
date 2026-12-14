"""Centralized tool registry and dependency checker.

Agents must not invent shell commands or tool flags on their own. Every external
tool the engine can invoke is declared here once, with its invocation contract,
rate/scope classification, and risk level. ``check_installed()`` reports which
declared tools are present on ``PATH`` so the planner can route work around
missing dependencies instead of failing at run time.
"""

from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass, field
from typing import Any


# Risk classes:
#   passive       — no contact with the target (public data sources, local DNS).
#   active        — sends requests to the target; requires in-scope + authorized.
#   intrusive     — active and possibly state-changing or resource-heavy; extra care.
RISK_PASSIVE = "passive"
RISK_ACTIVE = "active"
RISK_INTRUSIVE = "intrusive"


@dataclass(frozen=True)
class Tool:
    name: str
    category: str
    purpose: str
    install: str
    command: list[str]  # argv template; "{target}" and "{wordlist}" are substituted
    input: str  # human-readable input contract
    output: str  # human-readable output contract
    timeout: int  # seconds
    concurrency: int  # max parallel invocations
    rate_limit: str  # e.g. "5 req/s" or "n/a (local)"
    error_handling: str
    logging: str
    scope: str  # passive | in-scope-active | etc.
    risk: str  # RISK_* above

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["installed"] = shutil.which(self.command[0]) is not None
        return d


# The canonical registry. Do not add a tool by name anywhere else.
TOOLS: list[Tool] = [
    # -- runtimes / utilities -------------------------------------------------
    Tool(
        name="python3", category="runtime", purpose="Runs the VulnHunter engine itself.",
        install="System package (Python >= 3.10).", command=["python3"],
        input="Python source.", output="n/a", timeout=60, concurrency=1,
        rate_limit="n/a (local)", error_handling="Non-zero exit and stderr captured.",
        logging="Audit log records the engine command line.", scope="n/a", risk=RISK_PASSIVE,
    ),
    Tool(
        name="curl", category="http", purpose="Manual one-off HTTP verification and TLS inspection.",
        install="System package (curl).", command=["curl"],
        input="URL / flags.", output="Raw HTTP response on stdout.", timeout=30, concurrency=1,
        rate_limit="operator-controlled", error_handling="Non-zero exit code mapped to failure.",
        logging="Only manual invocations are logged.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="dig", category="dns", purpose="DNS enumeration and resolution checks.",
        install="System package (bind9-dnsutils / bind-utils).", command=["dig"],
        input="Name / query flags.", output="DNS answer text.", timeout=15, concurrency=4,
        rate_limit="n/a (local resolver)", error_handling="NXDOMAIN / timeout handled.",
        logging="Local; not logged per query.", scope="passive", risk=RISK_PASSIVE,
    ),
    Tool(
        name="openssl", category="tls", purpose="TLS certificate and handshake inspection.",
        install="System package (openssl).", command=["openssl"],
        input="s_client / x509 flags.", output="TLS transcript / certificate text.", timeout=20, concurrency=2,
        rate_limit="n/a (single handshake)", error_handling="Handshake failures captured.",
        logging="Recorded for each in-scope host.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="jq", category="utility", purpose="JSON shaping for shell recipes and evidence.",
        install="System package (jq).", command=["jq"],
        input="JSON on stdin + filter.", output="Filtered JSON.", timeout=10, concurrency=1,
        rate_limit="n/a (local)", error_handling="Parse errors surface on stderr.",
        logging="n/a", scope="n/a", risk=RISK_PASSIVE,
    ),

    # -- passive reconnaissance ---------------------------------------------
    Tool(
        name="subfinder", category="recon", purpose="Passive subdomain enumeration from public sources.",
        install="go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest",
        command=["subfinder", "-d", "{target}", "-silent"],
        input="Domain name.", output="One subdomain per line.", timeout=180, concurrency=1,
        rate_limit="external provider limits", error_handling="Provider errors are skipped; partial output kept.",
        logging="Engine records the domain and provider.", scope="passive", risk=RISK_PASSIVE,
    ),
    Tool(
        name="assetfinder", category="recon", purpose="Passive subdomain and asset discovery.",
        install="go install github.com/tomnomnom/assetfinder@latest",
        command=["assetfinder", "--subs-only", "{target}"],
        input="Domain name.", output="One subdomain per line.", timeout=180, concurrency=1,
        rate_limit="external provider limits", error_handling="Non-zero exit yields empty result.",
        logging="Engine records the domain and provider.", scope="passive", risk=RISK_PASSIVE,
    ),
    Tool(
        name="amass", category="recon", purpose="Attack-surface mapping and passive enumeration.",
        install="https://github.com/owasp-amass/amass/releases",
        command=["amass", "enum", "-passive", "-d", "{target}", "-silent"],
        input="Domain name.", output="One hostname per line.", timeout=300, concurrency=1,
        rate_limit="external provider limits", error_handling="Provider errors are skipped.",
        logging="Engine records the domain and provider.", scope="passive", risk=RISK_PASSIVE,
    ),
    Tool(
        name="dnsx", category="recon", purpose="Fast DNS resolution, wildcard detection and validation.",
        install="go install github.com/projectdiscovery/dnsx/cmd/dnsx@latest",
        command=["dnsx", "-silent"],
        input="Hosts on stdin.", output="Resolved hosts per line.", timeout=120, concurrency=4,
        rate_limit="resolver-dependent", error_handling="NXDOMAIN filtered out.",
        logging="Engine records host counts.", scope="passive", risk=RISK_PASSIVE,
    ),
    Tool(
        name="waybackurls", category="crawl", purpose="Historical URL discovery from the Wayback Machine.",
        install="go install github.com/tomnomnom/waybackurls@latest",
        command=["waybackurls", "{target}"],
        input="Domain name.", output="One URL per line.", timeout=180, concurrency=1,
        rate_limit="external provider limits", error_handling="Empty output on failure.",
        logging="Engine records the domain.", scope="passive", risk=RISK_PASSIVE,
    ),
    Tool(
        name="gau", category="crawl", purpose="URL discovery from multiple public archives.",
        install="go install github.com/lc/gau/v2/cmd/gau@latest",
        command=["gau", "{target}"],
        input="Domain name.", output="One URL per line.", timeout=180, concurrency=1,
        rate_limit="external provider limits", error_handling="Empty output on failure.",
        logging="Engine records the domain.", scope="passive", risk=RISK_PASSIVE,
    ),

    # -- active service discovery -------------------------------------------
    Tool(
        name="httpx", category="recon", purpose="HTTP probing, technology fingerprinting and header capture.",
        install="go install github.com/projectdiscovery/httpx/cmd/httpx@latest",
        command=["httpx", "-silent", "-status-code", "-title", "-tech-detect", "-l", "{wordlist}"],
        input="Host/URL list file.", output="Probed URLs with status/title/tech.", timeout=120, concurrency=4,
        rate_limit="respect program rps", error_handling="Per-host timeouts tolerated.",
        logging="Engine records probed hosts.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="naabu", category="recon", purpose="Fast port scanning (authorized in-scope hosts only).",
        install="go install github.com/projectdiscovery/naabu/v2/cmd/naabu@latest",
        command=["naabu", "-host", "{target}", "-silent"],
        input="Host / CIDR.", output="Open ports per line.", timeout=180, concurrency=2,
        rate_limit="respect program rps (throttled)", error_handling="Host down yields empty output.",
        logging="Engine records scanned hosts.", scope="in-scope-active", risk=RISK_INTRUSIVE,
    ),
    Tool(
        name="katana", category="crawl", purpose="Crawler for endpoint and URL discovery.",
        install="go install github.com/projectdiscovery/katana/cmd/katana@latest",
        command=["katana", "-u", "{target}", "-silent"],
        input="Seed URL(s).", output="Discovered URLs per line.", timeout=180, concurrency=1,
        rate_limit="respect program rps", error_handling="Crawl errors tolerated.",
        logging="Engine records seed URLs.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="nmap", category="scan", purpose="Service and version detection (authorized in-scope only).",
        install="System package (nmap).", command=["nmap"],
        input="Host / flags.", output="XML / text report.", timeout=300, concurrency=1,
        rate_limit="respect program rps", error_handling="Partial results on host timeout.",
        logging="Engine records scanned hosts.", scope="in-scope-active", risk=RISK_INTRUSIVE,
    ),

    # -- content discovery ---------------------------------------------------
    Tool(
        name="ffuf", category="fuzz", purpose="Content, parameter and virtual-host fuzzing.",
        install="go install github.com/ffuf/ffuf/v2@latest",
        command=["ffuf", "-u", "{target}", "-w", "{wordlist}"],
        input="Target URL template + wordlist.", output="Matches with status/size.", timeout=300, concurrency=4,
        rate_limit="respect program rps (throttled)", error_handling="Connection errors counted, not fatal.",
        logging="Engine records target + wordlist.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="feroxbuster", category="fuzz", purpose="Recursive forced browsing / content discovery.",
        install="cargo install feroxbuster",
        command=["feroxbuster", "-u", "{target}", "-w", "{wordlist}"],
        input="Target URL + wordlist.", output="Discovered paths with status.", timeout=600, concurrency=4,
        rate_limit="respect program rps (throttled)", error_handling="Recoverable request failures.",
        logging="Engine records target + wordlist.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),

    # -- web analysis --------------------------------------------------------
    Tool(
        name="nuclei", category="scan", purpose="Template-driven vulnerability and misconfig detection.",
        install="go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest",
        command=["nuclei", "-u", "{target}", "-silent"],
        input="Target URL(s).", output="Matched templates as JSONL.", timeout=300, concurrency=3,
        rate_limit="respect program rps", error_handling="Per-template failures isolated.",
        logging="Engine records targets and template counts.", scope="in-scope-active", risk=RISK_INTRUSIVE,
    ),
    Tool(
        name="whatweb", category="fingerprint", purpose="Web technology identification.",
        install="gem install whatweb  (or system package)",
        command=["whatweb", "{target}"],
        input="Target URL.", output="Technology report.", timeout=60, concurrency=2,
        rate_limit="respect program rps", error_handling="Single-request; failure reported.",
        logging="Engine records target.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="wafw00f", category="fingerprint", purpose="Web application firewall detection.",
        install="pip install wafw00f  (or system package)",
        command=["wafw00f", "{target}"],
        input="Target URL.", output="WAF identification text.", timeout=60, concurrency=1,
        rate_limit="respect program rps", error_handling="Detection failure reported, not fatal.",
        logging="Engine records target.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
    Tool(
        name="testssl.sh", category="tls", purpose="TLS configuration and cipher audit.",
        install="git clone https://github.com/drwetter/testssl.sh.git",
        command=["testssl.sh", "{target}"],
        input="Host / URL.", output="TLS findings text.", timeout=300, concurrency=1,
        rate_limit="n/a (single connection set)", error_handling="Per-check failures recorded.",
        logging="Engine records target.", scope="in-scope-active", risk=RISK_ACTIVE,
    ),
]

_TOOLS_BY_NAME = {t.name: t for t in TOOLS}

# Providers wired into the recon module. Order = preference.
PASSIVE_SUBDOMAIN_TOOLS = ("subfinder", "assetfinder", "amass")


def get(name: str) -> Tool | None:
    return _TOOLS_BY_NAME.get(name)


def command_for(name: str, *, target: str = "", wordlist: str = "") -> list[str]:
    tool = _TOOLS_BY_NAME.get(name)
    if not tool:
        return []
    return [part.format(target=target, wordlist=wordlist) for part in tool.command]


def installed(name: str) -> bool:
    tool = _TOOLS_BY_NAME.get(name)
    return bool(tool and shutil.which(tool.command[0]))


def available(names: list[str] | tuple[str, ...] | None = None) -> list[str]:
    names = list(names or _TOOLS_BY_NAME.keys())
    return [n for n in names if installed(n)]


def missing(names: list[str] | tuple[str, ...] | None = None) -> list[str]:
    names = list(names or _TOOLS_BY_NAME.keys())
    return [n for n in names if not installed(n)]


def check_installed() -> dict[str, Any]:
    """Report the install state of every declared tool, grouped by category."""
    present = available()
    absent = missing()
    by_category: dict[str, list[dict[str, Any]]] = {}
    for tool in TOOLS:
        by_category.setdefault(tool.category, []).append(tool.to_dict())
    return {
        "total": len(TOOLS),
        "installed": len(present),
        "missing": len(absent),
        "present": sorted(present),
        "absent": sorted(absent),
        "by_category": {k: v for k, v in sorted(by_category.items())},
    }
