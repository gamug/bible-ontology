# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-012 (FR-001 to FR-007) are complete and recorded there; their task text stays in the git history.

WI-013 is in progress. WI-014 onwards have no tasks yet.

## WI-013 — Nave's content

- [ ] **Done** (checked only when every task below is checked)

This Work Item converts the pinned Nave's CSV into topics, subtopic arcs, see-also arcs and verse arcs. Name matching with TIPNR stays with WI-017. Tests use invented data; the real file is read only when the converter is run.

Measured on the pinned file (2026-12-21): 5,319 headings; 29,006 lines (16,567 first-level, 11,993 second-level, 443 third-level, 3 deeper); 41,066 reference tokens, 1,021 of them whole chapters and none a cross-chapter range; 4,511 "See" lines, 3,189 naming a heading exactly; 68 lines with scan artefacts; one entry (`JESUS, THE CHRIST`) cut off at 32,767 characters.

Owner decisions (2026-12-21), recorded in `adr-021`:

1. The cut-off entry takes its references from the Bible Study Tools page, as a small references-only data file with the address and fetch date.
2. Scan artefacts are fixed by a fixed list of rules, and each fix is reported.

Calls agreed with the tasks:

- A topic's tag is the heading plus the path of line numbers within it; its label is the line's text without its references, and `depth` is 1 for a heading and one more than the nearest topic above for a line (the `TopicDepth` shape). A line that only points elsewhere is no topic; its pointer belongs to the nearest topic above it, and a line with no text, reference or pointer is reported.
- A line's references go on that line only; a line with no references is a topic with no passage arcs.
- A whole chapter such as `NUM 17` is a passage with `wholeChapter` true; a range keeps its from and to bounds. The three-letter Nave's code is `bo:naveBookCode`, and a code that is not a book (`GOD`, `OF`, `IN`) is not a reference.
- A "See" target that equals a heading, after upper-casing and trimming, becomes a `seeAlso` arc between topics; every other target keeps its raw text in `unresolvedTarget` on the claim.
- Nothing is dropped silently: a line or reference that cannot be read goes to the conversion report with its line and reason.

### TASK-052 — Read the Nave's lines

- [x] **Done**
- **Work Item:** WI-013
- **Depends on:** TASK-051
- **Acceptance criteria:** AC-FR008-01
- **Action:** Parse the CSV into headings and lines with their depth, text, references (verse, chapter and range, including shorthand such as `with 1KI 2:8,9` and `EXO 28; 29`) and "See" pointers, test first on an invented file in the same layout, applying the artefact rules of `adr-021` with each fix reported. A line or reference that cannot be read is reported, never dropped. Fill `bo:naveBookCode` for the 66 books, checked against the real file.

### TASK-053 — Topics and nesting

- [x] **Done**
- **Work Item:** WI-013
- **Depends on:** TASK-052
- **Acceptance criteria:** AC-FR008-01
- **Action:** Write a `Topic` for each heading and subtopic line with `sourceTag`, `labelEn` and `depth`, and a `parentTopic` arc with its claim from each subtopic to its parent, test first (`adr-008`, `adr-011`).

### TASK-054 — Verse arcs

- [ ] **Done**
- **Work Item:** WI-013
- **Depends on:** TASK-053
- **Acceptance criteria:** AC-FR008-01
- **Action:** Write a `topicPassage` arc with its claim for each reference, with the passages in their own shard kind and whole chapters and ranges as the passage model allows, test first.

### TASK-055 — See-also arcs

- [ ] **Done**
- **Work Item:** WI-013
- **Depends on:** TASK-053
- **Acceptance criteria:** AC-FR008-01
- **Action:** Write a `seeAlso` arc with its claim for each target that equals a heading, and keep the raw text in `unresolvedTarget` for each that does not, test first.

### TASK-056 — Patch for the cut-off entry

- [ ] **Done**
- **Work Item:** WI-013
- **Depends on:** TASK-052
- **Acceptance criteria:** AC-FR008-01
- **Action:** Build the references-only data file for `JESUS, THE CHRIST` from the Bible Study Tools page named in `adr-021` (headings as labels, references, the address and the fetch date, no prose), apply it in place of the CSV's lines for that entry, and report the entry as patched, test first on an invented patch.

### TASK-057 — Run on the real file

- [ ] **Done**
- **Work Item:** WI-013
- **Depends on:** TASK-054, TASK-055, TASK-056
- **Acceptance criteria:** AC-FR008-01
- **Action:** Register the converter, run it on the pinned file with `--jobs`, fix what the shapes reject, record the measured counts, the validation time and memory (`RSK-001`) and the shard sizes (`adr-009`), and close WI-013.
