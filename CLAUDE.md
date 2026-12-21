# CLAUDE.md

Instructions for Claude Code in this repository. They cannot override the version-controlled SDD artifacts.

Read these before planning or editing:

- `.sdd/constitution.md` (rendered from `config.yaml`; never edit it by hand, re-run `render`)
- `.sdd/SPEC.md`, then `.sdd/PLAN.md` and `.sdd/TASKS.md` for the work in flight

## What this repository is

The design of an open Bible knowledge graph: the OWL 2 ontology and SHACL shapes in Turtle, plus the Python scripts that convert pinned sources into graph content. The graph content itself is published to a Hugging Face dataset repository, not committed here. The graph contains no Bible text, only book-chapter-verse references.

## Rules that are easy to get wrong

- Never read, print, log, or commit `.env` or any secret value. `HF_TOKEN` lives only in the local `.env` and in the CI secret store. Any upload to Hugging Face needs the owner's explicit approval.
- Never commit raw third-party source files. Test fixtures are small invented data.
- Commit subjects: `type(scope): imperative summary [FR-002][WI-007][TASK-017]`. Changes go through pull requests; leave the working tree on the pushed PR branch.
- Architecture changes need an Accepted ADR in `adr.md` first. Do not write ontology Turtle or graph content until the ADRs named in the constitution's project constraints are Accepted.
- Ask the owner for any decision the documents do not state; never guess.

## Commands

All through `uv`: `uv sync --locked`, `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`.
