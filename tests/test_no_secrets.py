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
KEY_LINE = re.compile(r"^\s*(?:export\s+)?(HF_TOKEN|LLM_API_KEY)[ \t]*[:=][ \t]*(.*)$", re.MULTILINE)


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check)


def tracked() -> list[str]:
    return [line for line in git("ls-files").stdout.splitlines() if line]


def read_text(name: str) -> str | None:
    try:
        return (ROOT / name).read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def has_token_shape(text: str) -> bool:
    return bool(HF_SHAPE.search(text) or SK_SHAPE.search(text))


LITERAL_HF_TOKEN = re.compile(r"HF_TOKEN\s*[:=]\s*(?!\s*\$\{\{\s*secrets\.HF_TOKEN\s*\}\})\S")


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


def placeholder_problems(text: str) -> list[str]:
    """Names in .env.example text whose value is not a placeholder, plus a note if a name is missing."""
    values = {name: value.strip().strip("\"'") for name, value in KEY_LINE.findall(text)}
    problems = [] if set(values) == {"HF_TOKEN", "LLM_API_KEY"} else ["names"]
    for name, value in values.items():
        placeholder = value == "" or any(word in value.lower() for word in ("your", "placeholder", "<"))
        if not placeholder or has_token_shape(value):
            problems.append(name)
    return problems


def token_offenders(root: Path, names: list[str]) -> list[str]:
    """Files among names (relative to root) that are UTF-8 text with a token shape."""
    offenders = []
    for name in names:
        try:
            text = (root / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if has_token_shape(text):
            offenders.append(name)
    return offenders


def test_env_example_has_only_placeholders():
    assert ".env.example" in tracked()
    text = read_text(".env.example")
    assert text is not None
    assert placeholder_problems(text) == [], "`.env.example` must name HF_TOKEN and LLM_API_KEY with placeholders only"


def test_no_tracked_file_holds_a_token():
    offenders = token_offenders(ROOT, tracked())
    assert not offenders, f"token-shaped text in: {', '.join(offenders)}"


def test_gitleaks_is_configured():
    hooks = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "validators.yml").read_text(encoding="utf-8")
    assert re.search(r"^\s*-\s*id:\s*gitleaks\s*$", hooks, re.MULTILINE), "no gitleaks hook in pre-commit"
    assert re.search(r"^\s*uses:\s*gitleaks/gitleaks-action@", workflow, re.MULTILINE), "no gitleaks step in CI"


def test_workflows_never_write_a_literal_hf_token():
    offenders = [
        path.name
        for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
        if LITERAL_HF_TOKEN.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"literal HF_TOKEN value in: {', '.join(offenders)}"


def test_readme_has_a_secrets_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"^## Secrets\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, "README.md has no section '## Secrets'"
    body = match.group(1)
    for word in ("HF_TOKEN", "LLM_API_KEY", ".env.example", ".env"):
        assert word in body, f"README Secrets section does not mention {word}"


FAKE_HF = "hf" + "_" + "a" * 30
FAKE_SK = "sk" + "-" + "b" * 20


@pytest.mark.parametrize("text", [FAKE_HF, f"x {FAKE_SK} y"])
def test_detector_flags_token_shapes(text):
    assert has_token_shape(text)


@pytest.mark.parametrize("text", ["hf_short", "sk-short", "your-key-here", ""])
def test_detector_ignores_short_and_placeholder_text(text):
    assert not has_token_shape(text)


@pytest.mark.parametrize("text", ["HF_TOKEN: abc", f"HF_TOKEN={FAKE_HF}", "HF_TOKEN: ${{ secrets.OTHER }}"])
def test_workflow_check_flags_a_literal_value(text):
    assert LITERAL_HF_TOKEN.search(text)


@pytest.mark.parametrize("text", ["HF_TOKEN: ${{ secrets.HF_TOKEN }}", "HF_TOKEN: ${{secrets.HF_TOKEN}}"])
def test_workflow_check_allows_reading_the_secret(text):
    assert not LITERAL_HF_TOKEN.search(text)


def test_placeholder_rule_accepts_placeholders_and_rejects_values():
    ok = "HF_TOKEN=\nLLM_API_KEY=your-key-here\n"
    assert placeholder_problems(ok) == []
    assert placeholder_problems("HF_TOKEN=abc123\nLLM_API_KEY=\n") == ["HF_TOKEN"]
    assert placeholder_problems(f"HF_TOKEN={FAKE_HF}\nLLM_API_KEY=\n") == ["HF_TOKEN"]
    assert placeholder_problems("HF_TOKEN=\n") == ["names"]


def test_scan_finds_a_planted_token_and_skips_binary_files(tmp_path):
    (tmp_path / "clean.txt").write_text("nothing here", encoding="utf-8")
    (tmp_path / "bad.txt").write_text(f"key {FAKE_HF}", encoding="utf-8")
    (tmp_path / "blob.bin").write_bytes(b"\xff\xfe" + FAKE_HF.encode())
    names = ["clean.txt", "bad.txt", "blob.bin", "missing.txt"]
    assert token_offenders(tmp_path, names) == ["bad.txt"]
