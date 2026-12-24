"""TASK-127: the release workflow runs only on a pushed tag and handles the Hugging Face token safely (adr-036)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
TEXT = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
FLOW = yaml.safe_load(TEXT)
STEPS = FLOW["jobs"]["publish"]["steps"]


def trigger():
    return FLOW.get("on", FLOW.get(True))  # YAML 1.1 reads the key `on` as True


def index(fragment):
    return next(i for i, step in enumerate(STEPS) if fragment in step.get("run", ""))


def test_the_trigger_is_a_tag_push_only():
    assert trigger() == {"push": {"tags": ["v*"]}}


def test_contents_write_is_the_only_permission():
    assert FLOW["permissions"] == {"contents": "write"}
    assert "permissions" not in FLOW["jobs"]["publish"]


def test_the_token_is_only_a_secret_in_an_env_mapping():
    # every mention is the pair `HF_TOKEN: ${{ secrets.HF_TOKEN }}` (two words each)
    assert TEXT.count("HF_TOKEN") == 2 * TEXT.count("HF_TOKEN: ${{ secrets.HF_TOKEN }}")
    for step in STEPS:
        if "HF_TOKEN" in step.get("env", {}):
            assert step["env"]["HF_TOKEN"] == "${{ secrets.HF_TOKEN }}"
        assert "HF_TOKEN" not in step.get("run", "")
        assert "HF_TOKEN" not in step.get("with", {}).__str__()


def test_no_step_prints_the_environment():
    for step in STEPS:
        run = step.get("run", "")
        assert not re.search(r"\becho\b|\bprintenv\b|set\s+-\w*x|(^|[;&|]\s*)env\b", run)


def test_no_other_workflow_mentions_the_token():
    for path in WORKFLOWS.glob("*.yml"):
        if path.name != "release.yml":
            assert "HF_TOKEN" not in path.read_text(encoding="utf-8"), path.name


def test_the_install_never_pulls_the_retrieval_group():
    run = STEPS[index("uv sync")]["run"]
    assert "--locked" in run and "--group publish" in run and "retrieval" not in run
    assert "retrieval" not in TEXT.replace("bible_ontology.publish", "").lower().replace("staged/", "")


def test_the_order_is_dry_run_shacl_promote_attach():
    dry = index("bible_ontology.publish")
    assert "--promote" not in STEPS[dry]["run"] and "--download" in STEPS[dry]["run"]
    shacl = index("validate_ttl --graph")
    promote = next(i for i, s in enumerate(STEPS) if "--promote" in s.get("run", ""))
    attach = index("gh release upload")
    assert dry < shacl < promote < attach
    assert "HF_TOKEN" not in STEPS[shacl].get("env", {})
    assert "HF_TOKEN" not in STEPS[attach].get("env", {})


def test_the_filled_manifest_is_attached_with_the_builtin_token():
    step = STEPS[index("gh release upload")]
    assert step["env"] == {"GH_TOKEN": "${{ secrets.GITHUB_TOKEN }}"}


def test_the_job_has_a_timeout_and_the_attached_file_is_the_one_promote_writes():
    assert FLOW["jobs"]["publish"]["timeout-minutes"] <= 360
    out = re.search(r'--out "([^"]+)"', STEPS[index("--promote")]["run"]).group(1)
    assert out in STEPS[index("gh release upload")]["run"]


def test_every_action_is_pinned_by_a_full_sha():
    uses = [step["uses"] for step in STEPS if "uses" in step]
    assert uses
    for value in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", value), value
