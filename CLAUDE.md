# CLAUDE.md

Instructions for Claude Code in this repository. They cannot override the version-controlled SDD artifacts.

Read these before planning or editing:

- `.sdd/constitution.md` (rendered from `config.yaml`; never edit it by hand, re-run `render`)
- `.sdd/SPEC.md`, then `.sdd/PLAN.md` and `.sdd/TASKS.md` for the work in flight

## What this repository is

The design of an open Bible knowledge graph: the OWL 2 ontology and SHACL shapes in Turtle, plus the Python scripts that convert pinned sources into graph content. The graph content itself is published to a Hugging Face dataset repository, not committed here. The graph contains no Bible text, only book-chapter-verse references.

## Rules that are easy to get wrong

- Never print, log, or commit a secret value, and never commit `.env`. `HF_TOKEN` lives only in the local `.env` and in the CI secret store. Any upload to Hugging Face needs the owner's explicit approval. The owner allowed reading `.env` on 2026-12-22 so a script can load `LLM_API_KEY` for the DeepSeek disambiguation (`adr-028`): read only the variable names or let the script load the value, and never show a value in output, a log, a cache file or a commit. Anything sent to DeepSeek is only the source data `adr-028` and `adr-030` list, plus, for the question-answering agent only, the question, graph facts and verse text that `adr-037` lists, which `adr-038` may send over several model turns, plus the fixed system prompt and the tool schemas, and nothing else from the repository (owner approval 2026-12-24).
- Never commit raw third-party source files. Test fixtures are small invented data.
- Commit subjects: `type(scope): imperative summary [FR-002][WI-007][TASK-017]`. Changes go through pull requests; leave the working tree on the pushed PR branch.
- Architecture changes need an Accepted ADR in `adr.md` first. Do not write ontology Turtle or graph content until the ADRs named in the constitution's project constraints are Accepted.
- Ask the owner for any decision the documents do not state; never guess.
- Agent workflow (`adr-031`, constitution section "Agent workflow"): one pull request per task, at least two commented review-and-fix rounds, agents by tier (cheap, medium, strong), long processes with progress bars that are idempotent and resumable (mandatory), short review rounds (`adr-033`: at most five mutation checks, a new Reviewer session per pull request). Choose open implementation details only when the documents leave them open, and report each one. The tier design is tried from WI-023.

## Commands

All through `uv`: `uv sync --locked`, `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`.
