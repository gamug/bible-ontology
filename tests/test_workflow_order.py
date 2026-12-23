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

    def test_a_new_push_cancels_the_older_run_of_a_pull_request_only(self):
        flow = yaml.safe_load((ROOT / ".github/workflows/validators.yml").read_text(encoding="utf-8"))
        group = flow["concurrency"]
        self.assertIn("github.ref", group["group"])
        self.assertIn("pull_request", group["cancel-in-progress"])

    def test_pytest_runs_in_parallel_and_a_documents_only_change_runs_the_document_tests(self):
        flow = yaml.safe_load((ROOT / ".github/workflows/validators.yml").read_text(encoding="utf-8"))
        steps = {step.get("name", ""): step for step in flow["jobs"]["test"]["steps"]}
        full = next(step for name, step in steps.items() if name.startswith("pytest (full"))
        docs = next(step for name, step in steps.items() if name.startswith("pytest (documents"))
        self.assertIn("-n auto", full["run"])
        self.assertIn("docs_only != 'true'", full["if"])
        self.assertIn("docs_only == 'true'", docs["if"])
        for needed in (
            "test_markdown_format",
            "test_validate_config",
            "test_validate_discovery",
            "test_workflow_order",
        ):
            self.assertIn(needed, docs["run"])

    def test_the_scope_step_runs_before_pytest_with_the_pull_request_base(self):
        flow = yaml.safe_load((ROOT / ".github/workflows/validators.yml").read_text(encoding="utf-8"))
        steps = flow["jobs"]["test"]["steps"]
        names = [step.get("name", "") for step in steps]
        scope = next(i for i, name in enumerate(names) if name.startswith("Scope"))
        self.assertLess(scope, next(i for i, name in enumerate(names) if name.startswith("pytest")))
        self.assertEqual(steps[scope]["id"], "scope")
        self.assertIn("bible_ontology.ci_scope", steps[scope]["run"])
        self.assertIn("github.base_ref", steps[scope]["run"])


if __name__ == "__main__":
    unittest.main()
