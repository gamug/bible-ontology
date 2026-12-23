"""No secret is in the repository (FR-021). Git commands only; .env is never opened."""

import re
import subprocess
from pathlib import Path

import pytest

from bible_ontology import disambiguate

ROOT = Path(__file__).resolve().parents[1]
# Built from pieces so that this file does not match its own patterns.
HF_SHAPE = re.compile("hf" + "_" + "[A-Za-z0-9]{30,}")
SK_SHAPE = re.compile("sk" + "-" + "[A-Za-z0-9]{20,}")
KEY_LINE = re.compile(r"^\s*(?:export\s+)?(HF_TOKEN|LLM_API_KEY)\s*[:=]\s*(.*)$", re.MULTILINE)


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check)


def tracked() -> list[str]:
    return [line for line in git("ls-files").stdout.splitlines() if line]


def read_text(name: str) -> str | None:
    try:
        return (ROOT / name).read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def is_ignored(path: str) -> bool:
    return git("check-ignore", "-q", path, check=False).returncode == 0


@pytest.mark.parametrize("name", [".env", ".env.local", ".envrc"])
def test_env_files_are_ignored(name):
    assert is_ignored(name), f"{name} is not ignored by Git"


def test_env_is_not_tracked():
    assert ".env" not in tracked()


@pytest.mark.parametrize("folder", ["build/disambiguate/x", f"{disambiguate.CACHE.as_posix()}/x", ".cache/sources/x"])
def test_cache_folders_are_ignored(folder):
    assert is_ignored(folder), f"{folder} is not ignored by Git"


def test_env_example_has_only_placeholders():
    assert ".env.example" in tracked()
    text = read_text(".env.example")
    assert text is not None
    values = {name: value.strip().strip("\"'") for name, value in KEY_LINE.findall(text)}
    assert set(values) == {"HF_TOKEN", "LLM_API_KEY"}, ".env.example must name HF_TOKEN and LLM_API_KEY"
    for name, value in values.items():
        placeholder = value == "" or any(word in value.lower() for word in ("your", "placeholder", "<"))
        assert placeholder, f".env.example: {name} has a value that is not a placeholder"
        assert not (HF_SHAPE.search(value) or SK_SHAPE.search(value)), f".env.example: {name} looks like a real key"


def test_no_tracked_file_holds_a_token():
    offenders = []
    for name in tracked():
        text = read_text(name)
        if text is None:
            continue
        if HF_SHAPE.search(text) or SK_SHAPE.search(text):
            offenders.append(name)
    assert not offenders, f"token-shaped text in: {', '.join(offenders)}"


def test_gitleaks_is_configured():
    assert "gitleaks" in (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "gitleaks" in (ROOT / ".github" / "workflows" / "validators.yml").read_text(encoding="utf-8")


def test_workflows_never_write_a_literal_hf_token():
    literal = re.compile(r"HF_TOKEN\s*[:=]\s*(?!\s*\$\{\{\s*secrets\.HF_TOKEN\s*\}\})\S")
    offenders = [
        path.name
        for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
        if literal.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"literal HF_TOKEN value in: {', '.join(offenders)}"


def test_readme_has_a_secrets_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"^## Secrets\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, "README.md has no section '## Secrets'"
    body = match.group(1)
    for word in ("HF_TOKEN", "LLM_API_KEY", ".env.example", ".env"):
        assert word in body, f"README Secrets section does not mention {word}"
