# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-009 (FR-001 to FR-004) are complete and recorded there; their task text stays in the git history.

WI-010 is in progress.

## WI-010 — Passages as b-c-v segments, no Bible text

- [ ] **Done** (checked only when every task below is checked)

The ontology and `ontology/shapes/passage.ttl` already define and check passages. This Work Item adds the Python code that every importer will use to create them, and a guard against Bible text. Reading each source's reference syntax stays with its importer (WI-012 to WI-015). The tasks are a proposal until the owner agrees them.

Open points for the owner:

1. A reference to several whole chapters has no key form in `adr-008`. Proposal: treat it as a range, such as `GEN.1.1-GEN.3.999`, with `wholeChapter` left false as the shape requires.
2. Which check guards against Bible text. Proposal: an approved list of the text-valued properties, each with its reason; any other string literal fails. It cannot tell whether an allowed field, such as an AI description, quotes a verse.

### TASK-038 — Passage values in Python

- [ ] **Done**
- **Work Item:** WI-010
- **Depends on:** TASK-037
- **Acceptance criteria:** AC-FR005-01
- **Action:** Write `src/bible_ontology/passage.py`, test first: a passage built from a book code and its endpoints, with ordinals (`adr-007`), the `wholeChapter` flag, the canonical key and IRI (`adr-008`), and book lookup by USFM or per-source code read from `ontology/passage.ttl`. An unmapped code or an impossible range is an error, never a guess.

### TASK-039 — Passage triples

- [ ] **Done**
- **Work Item:** WI-010
- **Depends on:** TASK-038
- **Acceptance criteria:** AC-FR005-01
- **Action:** Turn passages into Turtle, test first: one node per key however often it is referenced, the same bytes on every run, and output that passes the passage shapes.

### TASK-040 — No Bible text guard

- [ ] **Done**
- **Work Item:** WI-010
- **Depends on:** TASK-039
- **Acceptance criteria:** AC-FR005-01
- **Action:** Add the check chosen under open point 2, test first, run it over the ontology and the generated triples, and close WI-010.
