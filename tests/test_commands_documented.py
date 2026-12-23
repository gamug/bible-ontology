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


def run_all_sources() -> list[str]:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"^.*converts the eight sources in a fixed order \((.*?)\)", text, re.MULTILINE)
    assert match, "README.md has no run_all paragraph naming the eight sources in a fixed order"
    return re.findall(r"`([^`]+)`", match.group(1))


def test_the_run_all_paragraph_names_the_order_of_run_all():
    from bible_ontology import run_all

    assert run_all_sources() == list(run_all.ORDER)


def test_the_converters_outside_run_all_are_made_from_the_answers_of_disambiguate():
    from bible_ontology import convert, run_all

    outside = sorted(set(convert.CONVERTERS) - set(run_all.ORDER))
    assert outside, "every converter is in run_all.ORDER; the README rule below would be untested"
    assert outside == ["name-match-ai", "place-match-ai"]
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    for key in outside:
        assert any(f"`{key}`" in line and "made from the answers of `disambiguate`" in line for line in lines), (
            f"README.md does not say that `{key}` is made from the answers of `disambiguate`"
        )
