import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

// Integration test: exercise the real backend detection against a controlled
// temp project root, never a live target.

test("listIntegrations reports a configured MCP server from opencode.json", async () => {
  const root = mkdtempSync(path.join(tmpdir(), "vh-int-"));
  writeFileSync(
    path.join(root, "opencode.json"),
    JSON.stringify({
      mcp: { servers: { burpsuite: { enabled: true, type: "local", command: ["npx", "-y", "@portswigger/mcp-server"] } } },
    }),
  );
  process.env.VULNHUNTER_ROOT = root;

  const { listIntegrations } = await import("../lib/engine/integrations");
  const integrations = await listIntegrations();

  const burp = integrations.find((i) => i.name === "Burp Suite MCP");
  assert.ok(burp, "expected a Burp Suite MCP integration");
  assert.equal(burp.configured, true);
  assert.equal(burp.enabled, true);

  const browser = integrations.find((i) => i.name === "Browser automation MCP");
  assert.ok(browser);
  assert.equal(browser.configured, false, "browser was not configured in this fixture");
});

test("listTools always resolves the python runtime", async () => {
  const { listTools } = await import("../lib/engine/tools");
  const tools = await listTools(true);
  const python = tools.find((t) => t.name === "python3");
  assert.ok(python);
  assert.equal(python.installed, true);
});
