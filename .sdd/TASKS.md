# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-015 (FR-001 to FR-010) are complete and recorded there; their task text stays in the git history.

WI-016 is in progress. WI-017 onwards have no tasks yet.

## WI-016 — OpenBible geocoding

- [ ] **Done** (checked only when every task below is checked)

This Work Item converts the pinned geocoding files (`ancient.jsonl`, `modern.jsonl`, `source.jsonl`) into `Location` nodes (FR-011). Tests use invented data in the same layout; the real files are read only when the converter is run.

Measured on the pinned files (2026-12-22): 1,342 ancient places, 1,596 modern places and 442 sources; 4,662 resolutions with a `lonlat` that can become a `Location`, 479 of them with a negative `time_total`; 144 resolutions whose modern place takes its coordinates from OpenStreetMap, and 200 resolutions with no `lonlat`; 655 ancient places with a Wikidata identifier and 1,221 with a TIPNR tag.

Owner decisions (2026-12-22), recorded in `adr-022`:

1. `confidence` is the identification's `time_total`, kept as stated, so the shape loses its minimum of 0.
2. A coordinate from OpenStreetMap is refused and reported; the place and its other locations stay.

Calls agreed with the tasks:

- One `Location` for each resolution with a `lonlat` (longitude first in the source), keyed by the ancient place's id, the identification's position and the resolution's position; it carries latitude, longitude, `confidence`, `wikidataId` and `tipnrTag` where the data gives them, and its Source. Several candidates for a place are all kept and none is preferred (`adr-011`).
- The Wikidata source and the TIPNR source are found in `source.jsonl` by their display names, not by their ids, which belong to the pinned version.
- Only coordinates, confidence and identifiers are imported: no geometry, image, name, description or text (`adr-014`).
- A resolution with no `lonlat`, and a coordinate refused for OpenStreetMap, are reported with the place and the reason.
- The join with TIPNR is a lookup on `tipnrTag`; the report gives the join coverage and the unmatched geocoded places and TIPNR places.

### TASK-064 — Relax the confidence shape

- [x] **Done**
- **Work Item:** WI-016
- **Depends on:** TASK-063
- **Acceptance criteria:** AC-FR011-01
- **Action:** Remove the minimum of 0 from the `confidence` shape in `ontology/shapes/entities.ttl` as `adr-022` says, with the shape tests and `docs/design/shacl-shape-plan.md` changed first and the test for a negative value kept as a valid case.

### TASK-065 — Read the geocoding files

- [ ] **Done**
- **Work Item:** WI-016
- **Depends on:** TASK-064
- **Acceptance criteria:** AC-FR011-01
- **Action:** Write `src/bible_ontology/geocoding.py` that reads the three JSON Lines files into candidate locations (place id, identification, resolution, longitude, latitude, `time_total`, Wikidata identifier, TIPNR tag, and the source type of the modern place's coordinates), reports a resolution with no `lonlat` and a line that is not valid JSON, test first on invented files in the same layout.

### TASK-066 — Locations and the OpenStreetMap refusal

- [ ] **Done**
- **Work Item:** WI-016
- **Depends on:** TASK-065
- **Acceptance criteria:** AC-FR011-01
- **Action:** Write a `Location` for each candidate, refuse and report each whose modern place has the source type `osm` and check that no refused value is in the output, test first with invented places (`adr-014`, `adr-022`); the same input gives the same bytes.

### TASK-067 — Join coverage

- [ ] **Done**
- **Work Item:** WI-016
- **Depends on:** TASK-066
- **Acceptance criteria:** AC-FR011-01
- **Action:** Compute the join coverage with the place tags of the pinned TIPNR file and report the geocoded places with no TIPNR place and the TIPNR places with no geocoded place, test first on invented files.

### TASK-068 — Run on the real files

- [ ] **Done**
- **Work Item:** WI-016
- **Depends on:** TASK-067
- **Acceptance criteria:** AC-FR011-01
- **Action:** Register the `geocoding` converter, run it on the pinned files with `--jobs`, fix what the shapes reject, record the measured counts, the join coverage, the validation time and memory (`RSK-001`) and the shard sizes (`adr-009`), and close WI-016.

