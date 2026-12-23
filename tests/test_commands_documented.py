"""Every command line step of the package is in the README table "Commands" and answers --help (FR-019)."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "bible_ontology"
SECRETS = ("LLM_API_KEY", "HF_TOKEN")
MAIN_BLOCK = re.compile(r"""^if __name__ == ["']__main__["']:""", re.MULTILINE)


def command_modules() -> list[str]:
    return sorted(path.stem for path in PACKAGE.glob("*.py") if MAIN_BLOCK.search(path.read_text(encoding="utf-8")))


def commands_section() -> str:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"^## Commands\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, "README.md has no section '## Commands'"
    return match.group(1)


def without_secrets(environ):
    return {key: value for key, value in environ.items() if key not in SECRETS}


def test_the_help_environment_drops_both_secrets():
    cleaned = without_secrets({"LLM_API_KEY": "x", "HF_TOKEN": "y", "PATH": "p"})
    assert cleaned == {"PATH": "p"}


def test_the_scan_finds_the_known_steps():
    assert {"convert", "run_all", "disambiguate", "validate_ttl", "manifest"} <= set(command_modules())


@pytest.mark.parametrize("module", command_modules())
def test_the_command_is_in_the_table(module):
    assert re.search(rf"`uv run python -m bible_ontology\.{module}[ `]", commands_section())


@pytest.mark.parametrize("module", command_modules())
def test_the_command_answers_help_without_doing_work(module):
    env = without_secrets(os.environ)
    result = subprocess.run(
        [sys.executable, "-m", f"bible_ontology.{module}", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower()
