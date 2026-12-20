"""Planner tests: current agent names, valid engine commands, policy/strategy tasks."""

from __future__ import annotations

import argparse
import pathlib
import shlex
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.cli import build_parser  # noqa: E402
from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.models import Asset  # noqa: E402
from vulnhunter.planner import AGENT_FOR_MODULE, build_plan  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT_NAMES = {p.stem for p in (ROOT / "agents").glob("*.md")}


def make_env():
    tmp = tempfile.mkdtemp()
    ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
    return ws, Store(ws)


def make_scope():
    return Scope(authorized=True, in_scope=["example.com"], out_of_scope=[])


def vh_subcommands() -> set[str]:
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return set(sub.choices)


class PlannerContractTests(unittest.TestCase):
    def test_agent_for_module_uses_canonical_agents(self):
        for module, agent in AGENT_FOR_MODULE.items():
            with self.subTest(module=module):
                self.assertIn(agent, AGENT_NAMES)

    def test_build_plan_uses_valid_vh_commands(self):
        ws, store = make_env()
        tasks = build_plan(ws, store, make_scope())
        self.assertTrue(tasks)
        valid = vh_subcommands()
        for task in tasks:
            with self.subTest(task=task.id):
                argv = shlex.split(task.command)
                self.assertEqual(argv[:2], ["python3", "scripts/vh"])
                self.assertIn(argv[2], valid, f"unknown vh subcommand in: {task.command}")
                self.assertNotIn("web", argv[2:], "there is no `vh web` subcommand")
                self.assertIn(task.agent, AGENT_NAMES)
        modules = {t.module for t in tasks}
        self.assertIn("scope", modules)
        self.assertIn("policy", modules)
        self.assertIn("strategy", modules)
        self.assertIn("review", modules)
        self.assertIn("report", modules)

    def test_policy_and_strategy_tasks_are_present(self):
        ws, store = make_env()
        cmds = [t.command for t in build_plan(ws, store, make_scope())]
        self.assertTrue(any("vh policy analyze" in c for c in cmds))
        self.assertTrue(any("vh strategy generate" in c for c in cmds))

    def test_graphql_and_api_tasks_detected_from_assets(self):
        ws, store = make_env()
        store.save_assets([
            Asset(
                host="api.example.com",
                url="https://api.example.com/graphql",
                status=200,
                tech=["GraphQL", "Swagger"],
            )
        ])
        tasks = build_plan(ws, store, make_scope())
        modules = {t.module for t in tasks}
        self.assertIn("graphql", modules)
        self.assertIn("api", modules)
        self.assertIn("dirs", modules)
        self.assertIn("misconfig", modules)

    def test_empty_assets_triggers_active_recon(self):
        ws, store = make_env()
        cmds = [t.command for t in build_plan(ws, store, make_scope())]
        self.assertTrue(any("vh recon --active" in c for c in cmds))


if __name__ == "__main__":
    unittest.main()
