# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-013 (FR-001 to FR-008) are complete and recorded there; their task text stays in the git history.

WI-014 is in progress. WI-015 onwards have no tasks yet.

## WI-014 — OpenBible cross-references

- [ ] **Done** (checked only when every task below is checked)

This Work Item converts the pinned `cross-references.zip` into `crossReference` arcs between passages (FR-009). Tests use invented data; the real file is read only when the converter is run.

Measured on the pinned file (2026-12-22): 344,799 rows of `From Verse`, `To Verse` and `Votes`; 66 book codes, none outside the 66 books; 46,298 rows with 10 or more votes (1,166 rows have negative votes); in those rows the from side is always one verse, 35,345 targets are one verse, 10,871 a range inside one chapter, 80 a range across chapters and 2 a range across books; no repeated pair, no reversed range.

Calls agreed with the tasks (from `adr-008`, `adr-011`, FR-009 and the passage model; none needs a new ADR):

- Only rows with 10 or more votes become arcs; the other rows are counted in the report line and not listed one by one. The vote count stays on the claim as the source states it (`bo:votes`), and no arc gets a relation type.
- The from side is a verse passage and the target is a verse or a from-to range, written with the passage model. A range across books cannot be a passage of one book, so it is reported with its row and not written.
- `bo:openbibleBookCode` is filled for the 66 books, each checked against the real file; a code that is not in the crosswalk is a reported error, never a guess.
- The claim lists the from passage in `backedBy`, as the source's own verse (as the Nave's arcs do).
- A row that cannot be read is reported with its line number, never dropped silently.

### TASK-058 — Read the cross-reference rows

- [x] **Done**
- **Work Item:** WI-014
- **Depends on:** TASK-057
- **Acceptance criteria:** AC-FR009-01
- **Action:** Fill `bo:openbibleBookCode` for the 66 books (the test that kept it empty changes to check all 66, and the real file is checked for a code outside the set), then write `src/bible_ontology/openbible.py` that reads the zip member into rows with from passage, to passage and votes, applies the threshold of 10 and reports what it cannot read (a range across books, a malformed reference, a chapter or verse out of range), test first on an invented file in the same layout.

### TASK-059 — Cross-reference arcs

- [x] **Done**
- **Work Item:** WI-014
- **Depends on:** TASK-058
- **Acceptance criteria:** AC-FR009-01
- **Action:** Write one `crossReference` arc with its claim and `votes` for each row, with the passages in their own shard kind, test first (`adr-008`, `adr-011`); the same input gives the same bytes.

### TASK-060 — Run on the real file

- [ ] **Done**
- **Work Item:** WI-014
- **Depends on:** TASK-059
- **Acceptance criteria:** AC-FR009-01
- **Action:** Register the converter, run it on the pinned file with `--jobs`, fix what the shapes reject, record the measured counts, the validation time and memory (`RSK-001`) and the shard sizes (`adr-009`), and close WI-014.

