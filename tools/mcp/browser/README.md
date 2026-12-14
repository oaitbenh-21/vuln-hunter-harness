# Browser automation MCP integration

VulnHunter uses browser automation for **normal application interaction**: walking
authorized routes, inspecting forms and inputs, observing HTTP interactions,
understanding authentication flows, and capturing screenshots for evidence.

## Recommended server

Use an established browser MCP server rather than scripting a browser by hand.
Two well-maintained options:

- **Playwright MCP** — https://github.com/microsoft/playwright-mcp
- **Chrome DevTools MCP** — https://github.com/ChromeDevTools/chrome-devtools-mcp

> Tool names and commands change upstream. Confirm the current launch command
> against the repository before wiring it in.

## Configuration

Add a `browser` entry to `mcp.servers` in `opencode.json`:

```json
{
  "mcp": {
    "servers": {
      "browser": {
        "enabled": true,
        "type": "local",
        "command": ["npx", "-y", "@playwright/mcp@latest"]
      }
    }
  }
}
```

## Capabilities

- Navigate authorized application pages.
- Discover application routes and client-side behavior.
- Inspect forms, inputs and rendered DOM.
- Capture screenshots as evidence artifacts.

## Safety and limits

- Only navigate in-scope, authorized targets; the scope engine gates what is opened.
- Do not attempt to bypass CAPTCHAs, MFA, or access controls. Normal interaction
  only — the same thing a legitimate user would do.
- Do not use automation for automated exploitation, mass account actions, or
  resource-exhaustion. Screenshots are evidence, not proof of exploitability.
- Redact any credentials, tokens, or personal data captured in a screenshot before
  it is stored under `results/<target>/evidence/`.
