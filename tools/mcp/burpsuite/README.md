# Burp Suite MCP integration

VulnHunter integrates with Burp Suite through the **official PortSwigger MCP
server** — a local MCP server that drives a running Burp Suite Professional
instance over its REST API. VulnHunter does not reimplement Burp; it consumes the
official server and treats it as a passthrough tool layer.

## Prerequisites

- Burp Suite Professional, running with the REST API enabled (Settings → Suite →
  REST API, bound to localhost).
- The official MCP server: https://github.com/PortSwigger/mcp-server

> The exact package name and launch command can change upstream. Confirm the
> current invocation against the repository above before wiring it in; do not
> trust a copied command line.

## Configuration

Add a `burpsuite` entry to `mcp.servers` in `opencode.json` (this is what the
control panel's Integrations page reads):

```json
{
  "mcp": {
    "servers": {
      "burpsuite": {
        "enabled": true,
        "type": "local",
        "command": ["npx", "-y", "@portswigger/mcp-server"]
      }
    }
  }
}
```

Verify the `command` array against the official README. Any tool the server then
exposes becomes available to the agent runtime; VulnHunter does not invent tool
names or endpoints.

## Capabilities (as provided by the official server)

- Inspect HTTP request/response pairs captured in Burp's proxy history.
- Execute controlled requests through Burp when the operator permits it.
- Collect evidence from Burp's existing traffic.

## Safety

- Burp's own scope and project settings remain authoritative; VulnHunter's scope
  engine still gates every engine-initiated request.
- Respect the program's rate limits and rules; Burp does not relax them.
- All evidence captured through Burp is redacted before it is stored or reported.
- Actions are logged to `logs/audit-<target>.jsonl`.
