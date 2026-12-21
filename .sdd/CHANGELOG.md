# Changelog

## Usage

Record completed Work Items and their associated tasks here after verification. Include the relevant WI/task identifiers, a concise summary of the delivered change, and the verification result. Keep active work in `TASKS.md`; this file is the historical record of completed work.

## 2026-12-21

- **WI-001** (TASK-001 to TASK-004): approved `docs/PRODUCT.md` and accepted `adr-001` to `adr-006` in `adr.md`. Verified with `validate_discovery.py docs/PRODUCT.md` (passed).
- **WI-002** (TASK-005 to TASK-008): created `config.yaml` with 41 keys and their sources. Verified with `validate_config.py check` (passed).
- **WI-003** (TASK-009, TASK-010): rendered `.sdd/constitution.md` and created `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, and this changelog. Verified with `validate_config.py render --verify`.
