# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-018 (FR-001 to FR-013) are complete and recorded there; their task text stays in the git history.

WI-019 is in progress. WI-020 onwards have no tasks yet.

## WI-019 — Conversion coverage report

- [ ] **Done** (checked only when every task below is checked)

This Work Item makes sure no source record is dropped without a line in the report, and commits the reports (FR-014). The converters and their reports exist; tests use invented data, and the real files are read only when the reports are refreshed.

Calls agreed with the tasks (the owner decided the first two on 2026-12-22; all are in `adr-025`):

- The full reports are committed in `reports/`, one file per source, refreshed by one command and byte-identical for the same pins.
- Each converter states the unit it reads, how many it read, wrote and left out, and a test fails when read is not written plus left out or a unit left out has no line and no count.
- A report holds references, tags and reasons, never source text beyond a name or tag the source gives.

### TASK-080 — Record `adr-025` and the task list

- [x] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-079
- **Acceptance criteria:** AC-FR014-01
- **Action:** Add `adr-025` to `adr.md` (Accepted by the owner on 2026-12-22) and these tasks to this file.

### TASK-081 — The read, written and left-out lines

- [x] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-080
- **Acceptance criteria:** AC-FR014-01
- **Action:** Add `reconcile(unit, read, written, left_out)` to `src/bible_ontology/report.py`, test first: it returns the three count lines for the unit, and raises when read is not written plus left out, or when a count is negative or not an integer.

### TASK-082 — Reconcile TIPNR and Nave's

- [x] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-081
- **Acceptance criteria:** AC-FR014-01
- **Action:** Name the unit of each converter (`tipnr`, `nave`), emit its three lines and test first on invented files that nothing read is missing from both the graph and the report; measure the real counts without writing output.

### TASK-083 — Reconcile the OpenBible and geocoding converters

- [x] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-082
- **Acceptance criteria:** AC-FR014-01
- **Action:** The same for `cross-references`, `topic-scores` and `geocoding`, test first.

### TASK-084 — Reconcile the bridges

- [x] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-083
- **Acceptance criteria:** AC-FR014-01
- **Action:** The same for `name-match` and `tvtms`, test first.

### TASK-086 — Record `adr-026` and the task list

- [x] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-084
- **Acceptance criteria:** AC-FR014-01
- **Action:** Add `adr-026` to `adr.md` (Accepted by the owner on 2026-12-22) and TASK-087 to TASK-089 to this file.

### TASK-087 — A bar in every stage

- [ ] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-086
- **Acceptance criteria:** AC-FR014-01
- **Action:** Add `tqdm` with `uv add`, add `src/bible_ontology/progress.py` (`track`, `enable`), test first that `track` returns the iterable untouched when bars are off and counts every item when on. Use it in the main loops of the parsers, the `add_*` steps, the shape check (replacing the text line) and the shard writer, and test that the written files are the same with bars on and off.

### TASK-088 — One command for all sources

- [ ] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-087
- **Acceptance criteria:** AC-FR014-01
- **Action:** Add `src/bible_ontology/run_all.py`, test first with invented sources: it converts the sources in a fixed order, shows one bar over the sources, copies each report to `reports/`, stops at the first failure with the source named, and a second run gives the same bytes.

### TASK-085 — Commit the reports

- [ ] **Done**
- **Work Item:** WI-019
- **Depends on:** TASK-088
- **Acceptance criteria:** AC-FR014-01
- **Action:** Add the command that refreshes `reports/<source>.report.tsv` from a conversion, test first that two runs give the same bytes; run it for the seven sources on the pinned files, commit the reports, record the counts in `.sdd/CHANGELOG.md` and close the Work Item. Nothing is uploaded to Hugging Face.
