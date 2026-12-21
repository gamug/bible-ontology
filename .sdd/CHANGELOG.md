# Changelog

## Usage

Record completed Work Items and their associated tasks here after verification. Include the relevant WI/task identifiers, a concise summary of the delivered change, and the verification result. Keep active work in `TASKS.md`; this file is the historical record of completed work.

## 2026-12-21

- **WI-001** (TASK-001 to TASK-004): approved `docs/PRODUCT.md` and accepted `adr-001` to `adr-006` in `adr.md`. Verified with `validate_discovery.py docs/PRODUCT.md` (passed).
- **WI-002** (TASK-005 to TASK-008): created `config.yaml` with 41 keys and their sources. Verified with `validate_config.py check` (passed).
- **WI-003** (TASK-009, TASK-010): rendered `.sdd/constitution.md` and created `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, and this changelog. Verified with `validate_config.py render --verify`.
- **WI-004** (TASK-011, TASK-012): created `src/`, `releases/`, `scripts/`, `.env.example`, `CLAUDE.md`, and a project README. The move of the research notes to `docs/research/` is scheduled as the first task of WI-007.
- **WI-005** (TASK-013, TASK-014): set up the host-only `uv` environment (`pyproject.toml`, `uv.lock`, `.python-version`), ruff, pytest, and the local pre-commit gates (ruff, gitleaks, commitizen with the `[FR][WI][TASK]` suffix). Verified with `uv run pytest`, `uv run ruff check .`, and `uv run pre-commit run --all-files`.
- **WI-006** (TASK-015, TASK-016): added `scripts/init.sh` and replaced the template's maintenance CI with the project gates (ruff, format check, pytest, gitleaks). Verified from a fresh clone: the script reproduced the environment, a missing `uv` produced an actionable error, and `docs/PRODUCT.md` still validated. The SHACL gate and the publish job are added by WI-020 and WI-025.
- **FR-001** complete.
- **WI-007** (TASK-017 to TASK-021): recorded 33 discrepancies in `docs/audit/design-audit.md`, moved the research notes to `docs/research/`, re-approved `docs/PRODUCT.md` (persona line, `RSK-002`), accepted `adr-007` to `adr-014` in `adr.md`, and amended `bible-ontology-design.md`. Verified with `validate_discovery.py docs/PRODUCT.md` (passed) and `uv run pytest` (67 passed). **FR-002** complete.
- **WI-008 started** (TASK-022): recorded the dataset `gamug/bible-ontology-graph` (private, empty), updated the design-draft constraint, and re-rendered the constitution. Verified with `validate_config.py render --verify` (passed).
- **WI-008** (TASK-024): wrote `ontology/core.ttl` and `ontology/provenance.ttl` (`Source`, `Claim`, claim structure, signals, provenance fields) with `tests/test_ontology_core.py`, test first. Verified with `uv run pytest` (78 passed).
- **WI-008** (TASK-025): wrote `ontology/passage.ttl` (`Book`, `Passage`, `AlignmentClaim`, endpoint and ordinal properties, the 66 USFM books in canonical order) with `tests/test_ontology_passage.py`, test first. The per-source book-code crosswalks are declared but left empty: they are filled when each conversion verifies them against the real file. Verified with `uv run pytest` (88 passed).
- **WI-008** (TASK-026): wrote `ontology/entities.ttl` (`Person`, `Group`, `Place`, `OtherName`, `NameForm`, `Location`, `AiDescription`; `hasForm`, `formOf`, `occursIn`, `describes`; the entity datatype properties) with `tests/test_ontology_entities.py`, test first. No disjointness between `Person`, `Group` and `Place`. Placement calls made while writing: `hasLocation` stays in `edges.ttl` (TASK-027), as the approved file table lists location relations there; `sourceTag` and `labelEn` live here with a union domain that also names `Topic` and `SearchTopic`; `generatedOn` is a string because the source may say `unknown`. Verified with `uv run pytest` (97 passed).
