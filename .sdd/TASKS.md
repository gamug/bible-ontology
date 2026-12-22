# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-011 (FR-001 to FR-006) are complete and recorded there; their task text stays in the git history.

WI-012 is in progress.

## WI-012 — TIPNR content

- [ ] **Done** (checked only when every task below is checked)

This Work Item converts the pinned TIPNR file into people, groups, places, other names, name forms, occurrences, locations and family arcs. AI descriptions stay with WI-022, name matching with WI-017, the geocoding join with WI-016 and the full coverage report with WI-019. Tests use invented data; the real file is read only when the converter is run.

Measured on the pinned file (2026-12-21): 3,129 person, 996 place, 10 place and person, 102 other and 11 excluded records; 5,590 name forms; 32,861 distinct form and verse pairs; all 66 books; 972 places with coordinates.

Owner decisions (2026-12-21), the first three recorded in `adr-017` and the fourth in `adr-018`:

1. `parentOf`, `childOf`, `siblingOf` and `partnerOf` allow a person or a group at either end.
2. Each distinct tribe or nation value becomes a `Group`, with `memberOfTribe` arcs. "Early Patriarch" is skipped and reported; a `(?)` is kept as the marker.
3. Original text is optional on a name form, so entries without it keep their verses.
4. A record's type word (`Male`, `Time` and so on) is kept in a new optional property `sourceType`, recorded in `adr-018`.
5. Where the parent list and the offspring list differ, the marker is kept and the difference reported.

Calls agreed with the tasks:

- A record's tag is its `UnifiedName` (the text before `=`), as other records refer to it. The label is the part before `@`, with underscores as spaces.
- A verse named twice by one form counts once. A comma list such as `Num.13.8,16` is read as both verses. The 24 references found only in the Greek Septuagint and the 4 "etc" notes are not imported; they are reported.
- Parent links are written as `parentOf` only; sibling and partner links are written as the source lists them. The marker `(d?)` is kept as `?`.
- An `(f)` link to a person, a group or a place and person is a family arc with its marker. A link to a place alone, the founder column, the people living in a place, the area column and the OpenBible name have no property in the ontology, so they are not imported; they are reported.
- A stray `>` left by the spreadsheet is stripped from a tribe or nation value. Only persons get `memberOfTribe`; the value on a record of type Group is reported.
- A reference to verse 0, the title of a psalm, is not imported and is reported: 166 in TIPNR, in 101 psalms (owner, 2026-12-21). TVTMS has 63 rows with verse 0, which WI-015 will meet.
- A name form whose references are all in the Septuagint has no verse to occur in, so it is not imported and is reported. Combined forms keep the original text as the source writes it, including the second Strong's number.
- Skipped items go to a report file beside the output, which WI-019 will extend.

### TASK-047 — Read the TIPNR records

- [x] **Done**
- **Work Item:** WI-012
- **Depends on:** TASK-046
- **Acceptance criteria:** AC-FR007-01
- **Action:** Parse the file into records with their tag, category, type, relations, name forms, references and coordinates, test first on an invented file in the same layout. A line that cannot be read is reported, never dropped. Fill `bo:tipnrBookCode` for the 66 books, checked against the real file.

### TASK-048 — Names, forms and locations

- [x] **Done**
- **Work Item:** WI-012
- **Depends on:** TASK-047
- **Acceptance criteria:** AC-FR007-01
- **Action:** Write `Person`, `Group`, `Place` and `OtherName` nodes (both classes for place and person, the `excluded` flag for excluded records), their `NameForm` nodes with claims, and a `Location` for each place with coordinates, test first (`adr-008`, `adr-011`), after adding `sourceType` and making original text optional in the ontology and shapes (`adr-017`, `adr-018`).

### TASK-049 — Occurrences

- [x] **Done**
- **Work Item:** WI-012
- **Depends on:** TASK-048
- **Acceptance criteria:** AC-FR007-01
- **Action:** Write one `occursIn` arc with its claim for each form and verse, test first.

### TASK-050 — Family arcs and tribes

- [x] **Done**
- **Work Item:** WI-012
- **Depends on:** TASK-048
- **Acceptance criteria:** AC-FR007-01
- **Action:** Write the family arcs with their markers and `noVerseInSource` claims, and the tribe or nation relation, as owner decisions 1, 2 and 5 say, widening the four relations in the ontology and shapes, test first (`adr-010`).

### TASK-051 — Run on the real file

- [ ] **Done**
- **Work Item:** WI-012
- **Depends on:** TASK-049, TASK-050
- **Acceptance criteria:** AC-FR007-01
- **Action:** Register the converter, run it on the pinned file, fix what the shapes reject, record the measured counts, the validation time and memory (`RSK-001`) and the shard sizes (`adr-009`), and close WI-012.
- **Status (2026-12-21):** the converter is registered, the check is parallel, resumable and shows progress (`adr-019`), and the run on the real file takes about 16 minutes. The shapes reject 13 name forms whose only verses are psalm titles (verse 0), which the owner decided to skip and report, while `NameForm` requires at least one `occursIn`. Waiting for the owner to decide between relaxing that rule to a warning and not importing those forms; the task stays open until then.
