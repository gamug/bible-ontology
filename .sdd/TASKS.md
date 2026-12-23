# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-019 (FR-001 to FR-014) are complete and recorded there; their task text stays in the git history.

WI-020 is in progress. WI-021 onwards have no tasks yet.

## WI-020 — CI shape validation

- [ ] **Done** (checked only when every task below is checked)

This Work Item adds the CI gate that validates the changed Turtle files (FR-015). The shapes, ontology and fixtures exist; the gate reads them and the pull request diff.

Calls agreed with the tasks (the owner decided them on 2026-12-22; all are in `adr-027`):

- The gate takes the changed `.ttl` files from `git diff` against the pull request base; `--all` checks every file by hand.
- Every changed file must parse. Ontology files are checked against all shapes files; shape files are checked as well-formed SHACL.
- A changed fixture is judged against one shared table of expected results, moved out of the `CASES` tables in the tests; a fixture with no entry fails.

### TASK-089 — Record `adr-027` and the task list

- [x] **Done**
- **Work Item:** WI-020
- **Depends on:** TASK-088
- **Acceptance criteria:** AC-FR015-01
- **Action:** Add `adr-027` to `adr.md` (Accepted by the owner on 2026-12-22) and these tasks to this file.

### TASK-090 — One table of expected fixture results

- [x] **Done**
- **Work Item:** WI-020
- **Depends on:** TASK-089
- **Acceptance criteria:** AC-FR015-01
- **Action:** Move the six `CASES` tables out of `tests/test_shapes_*.py` into one data module, `src/bible_ontology/fixture_cases.py` (in the package so the CI command can import it), and make the tests import it. Test first that the table holds exactly the cases the six modules held (same count per shapes file) and that every fixture file other than `base.ttl` has an entry and every entry has a file.

### TASK-091 — The validation command

- [x] **Done**
- **Work Item:** WI-020
- **Depends on:** TASK-090
- **Acceptance criteria:** AC-FR015-01
- **Action:** Add `src/bible_ontology/validate_ttl.py` (`python -m bible_ontology.validate_ttl [--base REF] [--all] [FILE...]`), test first with invented files: a file that does not parse fails; an ontology file with a violation fails and names the rule; a malformed shape file fails; a fixture whose result differs from the table fails and one with no entry fails; a matching fixture passes; with no changed `.ttl` file it passes and says so; the exit code is 0 only when every file passes.

### TASK-092 — The CI step

- [ ] **Done**
- **Work Item:** WI-020
- **Depends on:** TASK-091
- **Acceptance criteria:** AC-FR015-01
- **Action:** Add the step to `.github/workflows/validators.yml` after pytest and before gitleaks, passing the pull request base, and test first that the workflow holds the step in the order of `quality.ci_gate_order`. Run the command on the real repository to show it passes, then record WI-020 in `.sdd/CHANGELOG.md`, remove its section from this file and close the Work Item.
