"""Sync contract: every spec in agents/ must be usable by BOTH runtimes.

OpenCode reads .opencode/agents/, Claude Code reads .claude/agents/. The
generator must emit a file for every canonical spec in both trees, keep the
OpenCode frontmatter verbatim, and render Claude tools in Claude's shape
(no OpenCode-native artex_*/vh_* tools).
"""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sync_agents", ROOT / "scripts" / "sync_agents.py")
sync_agents = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(sync_agents)


class SyncAgentsTests(unittest.TestCase):
    def setUp(self):
        self.sources = sorted((ROOT / "agents").glob("*.md"))
        self.assertTrue(self.sources, "canonical agents/ specs missing")

    def test_every_spec_renders_for_both_runtimes(self):
        for src in self.sources:
            with self.subTest(agent=src.stem):
                opencode, name = sync_agents.render_opencode(src)
                claude, claude_name = sync_agents.render_claude(src)
                self.assertEqual(name, src.stem)
                self.assertEqual(claude_name, src.stem)
                self.assertIn(f"name: {src.stem}", opencode)
                self.assertIn(f"name: {src.stem}", claude)
                self.assertIn("mode:", opencode)  # OpenCode frontmatter verbatim
                self.assertIn("tools:", claude)
                # Claude wrappers must not claim OpenCode-native tools.
                claude_fm = claude.split("---", 2)[1]
                self.assertNotIn("artex_", claude_fm)
                self.assertNotIn("vh_", claude_fm)

    def test_generated_trees_match_canonical_specs(self):
        for src in self.sources:
            with self.subTest(agent=src.stem):
                opencode_path = ROOT / ".opencode" / "agents" / src.name
                claude_path = ROOT / ".claude" / "agents" / src.name
                self.assertTrue(opencode_path.exists(), f"missing {opencode_path} (run make sync)")
                self.assertTrue(claude_path.exists(), f"missing {claude_path} (run make sync)")
                self.assertEqual(opencode_path.read_text(encoding="utf-8"), sync_agents.render_opencode(src)[0])
                self.assertEqual(claude_path.read_text(encoding="utf-8"), sync_agents.render_claude(src)[0])

    def test_no_orphan_generated_agents(self):
        canonical = {src.name for src in self.sources}
        for tree in (ROOT / ".opencode" / "agents", ROOT / ".claude" / "agents"):
            generated = {p.name for p in tree.glob("*.md")}
            self.assertEqual(generated, canonical, f"{tree} must mirror agents/ exactly")

    def test_agent_tool_references_resolve(self):
        """Every artex_*/vh_* tool an agent enables must exist as a native tool."""
        native = {p.stem for p in (ROOT / ".opencode" / "tool").glob("*.ts")}
        core = {
            "read", "glob", "grep", "write", "edit", "bash", "todowrite",
            "task", "question", "webfetch", "websearch",
        }
        for src in self.sources:
            with self.subTest(agent=src.stem):
                data, _fm, _body, tools = sync_agents.parse_frontmatter(
                    src.read_text(encoding="utf-8")
                )
                enabled = [name for name, on in tools.items() if on.lower() == "true"]
                unresolved = [name for name in enabled if name not in native and name not in core]
                self.assertEqual(
                    unresolved, [],
                    f"{src.stem} enables tools with no native implementation: {unresolved}",
                )


if __name__ == "__main__":
    unittest.main()
