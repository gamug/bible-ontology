# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-017 (FR-001 to FR-012) are complete and recorded there; their task text stays in the git history.

WI-018 is in progress. WI-019 onwards have no tasks yet.

## WI-018 — TVTMS versification alignment

- [ ] **Done** (checked only when every task below is checked)

This Work Item writes an alignment arc from an English-numbered passage to the passage with the same text in the Hebrew, Latin or Greek numbering (FR-013). It reads the one file pinned for `tvtms`; tests use invented data, and the real file is read only when the converter is run.

Measured on the pinned file (2026-12-22): 429 sections in the condensed part, 332 in canonical books and 97 in other books; about 2,100 cells equal the English cell and about 2,500 differ, some of them subverses, `Absent` or `NoVerse`.

Calls agreed with the tasks (the owner decided the first four on 2026-12-22; all are in `adr-024`, which the owner approved on 2026-12-22):

- The traditions are English (the spine), Hebrew, Latin and Greek; other columns are counted and not read.
- Rows of books outside the 66-book canon are reported and not written.
- The tradition of each end is a property of the claim (`subjectNumbering`, `objectNumbering`); passages stay shared.
- The test conditions of a row are not stored.
- A cell writes an arc only if it is a plain reference different from the English cell; every other cell is counted or reported with its reason.

### TASK-074 — Record `adr-024` and the task list

- [ ] **Done**
- **Work Item:** WI-018
- **Depends on:** TASK-073
- **Acceptance criteria:** AC-FR013-01
- **Action:** Add `adr-024` to `adr.md` and these tasks to this file; the ADR is Accepted by the owner on 2026-12-22.

### TASK-075 — Add the numbering to the alignment claim

- [ ] **Done**
- **Work Item:** WI-018
- **Depends on:** TASK-074
- **Acceptance criteria:** AC-FR013-01
- **Action:** Add `subjectNumbering` and `objectNumbering` to the ontology and the `AlignmentClaim` shape (one of `english`, `hebrew`, `latin`, `greek`; exactly one each), test first with an alignment claim that lacks one, has two, or has an unknown value.

### TASK-076 — Write an alignment claim

- [ ] **Done**
- **Work Item:** WI-018
- **Depends on:** TASK-075
- **Acceptance criteria:** AC-FR013-01
- **Action:** Add `add_alignment` to `src/bible_ontology/claims.py`, test first: the claim, its shortcut triple and `backedBy` both passages; the numbering is in the claim IRI, so the same passages in two traditions are two claims and the same input is one; an unknown numbering, a non-IRI term and two English ends are refused.

### TASK-077 — Read the TVTMS rows

- [ ] **Done**
- **Work Item:** WI-018
- **Depends on:** TASK-076
- **Acceptance criteria:** AC-FR013-01
- **Action:** Write `src/bible_ontology/tvtms.py`, test first on invented lines in the file's layout: the condensed part only, the four columns, `Greek*` read as Greek, plain references and ranges, and the report items for equal cells (a count), other columns, other books, `Absent`, `NoVerse`, brackets, subverses and comma lists.

### TASK-078 — Write the alignment graph

- [ ] **Done**
- **Work Item:** WI-018
- **Depends on:** TASK-077
- **Acceptance criteria:** AC-FR013-01
- **Action:** Add `add_alignments` to `tvtms.py` writing the claims and their passages to deterministic shards, test first: every claim passes the shapes, a shard checks alone, and the same input writes the same files.

### TASK-079 — Register the converter and run it on the real file

- [ ] **Done**
- **Work Item:** WI-018
- **Depends on:** TASK-078
- **Acceptance criteria:** AC-FR013-01
- **Action:** Register `tvtms` in `src/bible_ontology/convert.py` and run it on the pinned file; check the shards with the shape check (`adr-019`) and record the counts and the report in `.sdd/CHANGELOG.md`. Nothing is uploaded to Hugging Face.
