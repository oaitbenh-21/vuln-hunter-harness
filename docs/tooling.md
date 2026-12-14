# External Tool Registry

The engine is standard-library-only and runs on a fresh machine. Optional external
binaries are detected at runtime and used only when present. The registry is
declared in `scripts/vulnhunter/tools_registry.py`; run `python3 scripts/vh tools`
to see which tools are installed and `python3 scripts/vh tools <name>` for one
tool's full spec (purpose, install, command, input/output, timeout, concurrency,
rate limit, scope, and risk classification).

## Installation

None of these are required. Install only what your authorized engagement needs.

| Tool | Category | Install |
|---|---|---|
| subfinder | recon | `go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest` |
| assetfinder | recon | `go install github.com/tomnomnom/assetfinder@latest` |
| amass | recon | https://github.com/owasp-amass/amass/releases |
| dnsx | recon | `go install github.com/projectdiscovery/dnsx/cmd/dnsx@latest` |
| httpx | recon | `go install github.com/projectdiscovery/httpx/cmd/httpx@latest` |
| naabu | recon | `go install github.com/projectdiscovery/naabu/v2/cmd/naabu@latest` |
| katana | crawl | `go install github.com/projectdiscovery/katana/cmd/katana@latest` |
| waybackurls | crawl | `go install github.com/tomnomnom/waybackurls@latest` |
| gau | crawl | `go install github.com/lc/gau/v2/cmd/gau@latest` |
| ffuf | fuzz | `go install github.com/ffuf/ffuf/v2@latest` |
| feroxbuster | fuzz | `cargo install feroxbuster` |
| nuclei | scan | `go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest` |
| whatweb | fingerprint | `gem install whatweb` (or system package) |
| wafw00f | fingerprint | `pip install wafw00f` (or system package) |
| testssl.sh | tls | `git clone https://github.com/drwetter/testssl.sh.git` |
| nmap | scan | system package (`apt install nmap`) |
| curl / dig / openssl / jq | utility | system package |

## Risk classes

- **passive** — no contact with the target (public data sources, local DNS).
- **active** — sends requests to the target; requires in-scope + authorized.
- **intrusive** — active and potentially state-changing or resource-heavy; treat
  with extra care and only when the program explicitly permits it.

The planner selects tools by expected value, never "everything at once", and never
runs two tools that perform identical work (e.g. `ffuf` and `feroxbuster`).

## Wordlists

Curated lists live under `wordlists/`. See `wordlists/README.md` for categories,
sources, and licenses. Do not commit large third-party lists; pass them by path.
