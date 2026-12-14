"""Tool registry and dependency checker tests."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.tools_registry import (  # noqa: E402
    TOOLS,
    available,
    check_installed,
    command_for,
    get,
    installed,
    missing,
)


class RegistryTests(unittest.TestCase):
    def test_registry_is_non_empty(self):
        self.assertGreater(len(TOOLS), 10)

    def test_unique_names(self):
        names = [t.name for t in TOOLS]
        self.assertEqual(len(names), len(set(names)))

    def test_get_known_and_unknown(self):
        self.assertIsNotNone(get("subfinder"))
        self.assertIsNone(get("definitely-not-a-tool"))


class CommandTemplateTests(unittest.TestCase):
    def test_command_substitution(self):
        self.assertEqual(command_for("subfinder", target="example.com"), ["subfinder", "-d", "example.com", "-silent"])

    def test_unknown_command_empty(self):
        self.assertEqual(command_for("nope", target="x"), [])


class InstallCheckTests(unittest.TestCase):
    def test_check_installed_shape(self):
        report = check_installed()
        self.assertEqual(report["total"], len(TOOLS))
        self.assertEqual(report["installed"] + report["missing"], len(TOOLS))
        self.assertIn("by_category", report)

    def test_python_is_installed(self):
        self.assertTrue(installed("python3"))

    def test_available_and_missing_are_lists(self):
        self.assertIsInstance(available(), list)
        self.assertIsInstance(missing(), list)


if __name__ == "__main__":
    unittest.main()
