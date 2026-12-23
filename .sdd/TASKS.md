# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-023, WI-027, WI-028, WI-029 and WI-030 are complete and recorded there; their task text stays in the git history.

WI-025, WI-026, WI-031 and WI-032 have no tasks yet.

## WI-024 - Single command per step

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-019` (Could Have): each conversion or validation step run locally has one documented command. The owner chose on 2026-12-23 to document the existing `uv run python -m bible_ontology.<step>` commands in one table of the README, with no new entry point, no task runner and so no new ADR. Today the README documents only `convert` and `run_all`; the modules with a command line are `convert`, `run_all`, `disambiguate` (also with `--places`), `validate_ttl`, `manifest` and `ci_scope`. Nothing here changes what a step does, and nothing is uploaded.

### TASK-116 - Add the command table and a test that keeps it complete

- [ ] **Done**
- **Work Item:** WI-024
- **Depends on:** none
- **Acceptance criteria:** AC-FR019-01
- **Tier:** medium (a table and a test, with no design choice left)
- **Action:** Test first, `tests/test_commands_documented.py`: every module of `src/bible_ontology` that has an `if __name__ == "__main__"` block appears in the README section "Commands" as `uv run python -m bible_ontology.<module>`, and each command of the table answers `--help` with exit code 0, run in a subprocess whose environment has `LLM_API_KEY` and `HF_TOKEN` removed (`--help` only prints the usage, so it does no work). Then add the section "Commands" to `README.md` with one row per step: the command, what it reads, what it writes, whether a stopped run resumes (mandatory for long steps, `adr-031`), and whether it needs the network or `LLM_API_KEY`. The Developer reads each module's own `--help` and code for these facts and reports any it cannot confirm and lists `ci_scope` too, with a note that CI uses it to choose the tests, if that is what the code says. The existing `convert` and `run_all` paragraphs stay and are linked from the table.

### TASK-117 - Make the README prose match the commands

- [ ] **Done**
- **Work Item:** WI-024
- **Depends on:** TASK-116
- **Acceptance criteria:** AC-FR019-01
- **Tier:** cheap (small corrections, each checked against the code)
- **Action:** Test first: the sources named in the `run_all` paragraph of the README are exactly `run_all.ORDER`, and the README says that the two keys of `convert.CONVERTERS` that `run_all.ORDER` leaves out (`name-match-ai` and `place-match-ai`, the keys of `convert.CONVERTERS` minus `run_all.ORDER`) are made from the answers of `disambiguate`, with the reason (the test computes that set and compares it with what the README names). Then correct the README: the line "Only `tipnr` has a converter so far" (`convert.CONVERTERS` has ten keys, all of `sources.toml`), using only what the code and `sources.toml` state; the `run_all` paragraph already names `run_all.ORDER` exactly and only gains the test. Tick the task and move WI-024 to `CHANGELOG.md`, with the owner's choice and the open choices made.
