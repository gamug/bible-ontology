"""TASK-092: the CI workflow runs the gates in the order fixed by config.yaml (FR-015, adr-027)."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class WorkflowOrderTest(unittest.TestCase):
    def test_the_shacl_step_sits_between_pytest_and_gitleaks(self):
        flow = yaml.safe_load((ROOT / ".github/workflows/validators.yml").read_text(encoding="utf-8"))
        steps = flow["jobs"]["test"]["steps"]
        names = [step.get("name", "") for step in steps]
        order = [
            next(i for i, name in enumerate(names) if name.startswith(prefix))
            for prefix in ("ruff check", "ruff format", "pytest", "SHACL validation", "gitleaks")
        ]
        self.assertEqual(order, sorted(order))

    def test_the_step_runs_the_command_with_the_pull_request_base(self):
        text = (ROOT / ".github/workflows/validators.yml").read_text(encoding="utf-8")
        self.assertRegex(text, re.compile(r"bible_ontology\.validate_ttl\s+--base .*github\.base_ref", re.DOTALL))


if __name__ == "__main__":
    unittest.main()
