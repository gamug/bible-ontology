# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-020, WI-027 and WI-028 are complete and recorded there; their task text stays in the git history.

WI-021 to WI-026 have no tasks yet.

## WI-029 — Same-name place matches

- [ ] **Done** (checked only when every task below is checked)

This Work Item writes a `PlaceMatch` claim for each geocoded place that has no TIPNR place by exact tag and has exactly one unjoined TIPNR place of the same name (665 places in the real run; `adr-030`).

### TASK-100 — Record `adr-030`, the requirement and the task list

- [x] **Done**
- **Work Item:** WI-029
- **Depends on:** TASK-099
- **Acceptance criteria:** AC-FR023-01
- **Action:** Add `adr-030` to `adr.md` (Accepted by the owner on 2026-12-22), FR-023, WI-029 and WI-030 to `SPEC.md` and `PLAN.md`, the `CLAUDE.md` allowance, and these tasks to this file.

### TASK-101 — The place-match claim and its shape

- [x] **Done**
- **Work Item:** WI-029
- **Depends on:** TASK-100
- **Acceptance criteria:** AC-FR023-01
- **Action:** Test first with invented fixtures: a `PlaceMatch` claim with a geocoded place id and a TIPNR place passes with method `name-match`, and with method `ai-suggested` only when it has `aiGenerated true`, a model, a date and a reason; it never carries an identity property. Then add the term and the shape to the ontology and shapes files.

### TASK-102 — The same-name converter and its report

- [ ] **Done**
- **Work Item:** WI-029
- **Depends on:** TASK-101
- **Acceptance criteria:** AC-FR023-01
- **Action:** Add the converter `place-match` (registered in `convert.py`, derived source in `sources.toml` with the same pins as geocoding and TIPNR), test first with invented places: one same-name candidate gives one claim, several candidates or none give none and are reported with the reason, an exact-tag join is left alone, and a rerun gives identical output. Run it on the real data and commit the report.

## WI-030 — AI-suggested place matches

- [ ] **Done** (checked only when every task below is checked)

This Work Item asks DeepSeek about the geocoded places with several same-name candidates (71) and, with Wikidata aliases as candidates, about the places with none (219), and writes each pick as a labelled claim (`adr-030`).

### TASK-103 — The Wikidata lookup

- [ ] **Done**
- **Work Item:** WI-030
- **Depends on:** TASK-102
- **Acceptance criteria:** AC-FR023-01
- **Action:** Add `src/bible_ontology/wikidata.py`, test first with a fake transport and no network: it asks for the labels and aliases of a Wikidata identifier, or searches by name when there is none; it sends only that identifier or name and a generic client name; it saves each reply and a rerun reads the saved reply; a failed call is retried and then reported with the place.

### TASK-104 — The place question and the resumable run

- [ ] **Done**
- **Work Item:** WI-030
- **Depends on:** TASK-103
- **Acceptance criteria:** AC-FR023-01
- **Action:** Extend `disambiguate.py` and its command with place jobs, test first with a fake transport: the question holds only what `adr-030` lists, candidates are named c1, c2, ..., an unlisted pick is rejected, the key never appears in output, errors or saved files, and a stopped run resumes.

### TASK-105 — Write the place suggestions and the report

- [ ] **Done**
- **Work Item:** WI-030
- **Depends on:** TASK-104
- **Acceptance criteria:** AC-FR023-01
- **Action:** Add the converter `place-match-ai` in its own shard with its own Source, not in `run_all`, test first: each pick is one `ai-suggested` claim, a place with no pick is reported with the reason, and the deterministic claims are unchanged.

### TASK-106 — The real run and the close of WI-029 and WI-030

- [ ] **Done**
- **Work Item:** WI-030
- **Depends on:** TASK-105
- **Acceptance criteria:** AC-FR023-01
- **Action:** Run the lookup and the disambiguation on the real data (about 290 places), convert, check the shapes, commit the report, and move both Work Items to `CHANGELOG.md`.
