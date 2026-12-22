# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-014 (FR-001 to FR-009) are complete and recorded there; their task text stays in the git history.

WI-015 and WI-016 are in progress. WI-017 onwards have no tasks yet.

## WI-015 — OpenBible search topics

- [ ] **Done** (checked only when every task below is checked)

This Work Item converts the pinned `topic-scores.zip` into `SearchTopic` nodes and `relevantTo` arcs to passages (FR-010). Tests use invented data; the real file is read only when the converter is run.

Measured on the pinned file (2026-12-22): 71,427 rows of `Topic`, `OSIS` and `Quality Score`; 6,714 topics; scores from 2 to 100; every reference is a verse or a range inside one book, with the book codes of the cross-references; no repeated topic and passage; 69 topic labels end with a space (534 rows) and none of them collides with another label once trimmed.

Calls agreed with the tasks (from `adr-008`, `adr-011` and `adr-014`; none needs a new ADR):

- A search topic is a `SearchTopic` node whose key is its label, trimmed; the label is kept as `labelEn`. A trailing space is a scan artefact: it is removed and each label that had one is reported once. A search topic is never merged with a Nave's topic, whatever the label.
- The source's score stays on the claim of the arc as the integer the source gives (`bo:score`), and a node carries no score. The claim is backed by the passage itself.
- The row's passage is a verse or a from-to range, written with the passage model and the OpenBible book codes of `adr-008`; a row that cannot be read is reported with its line, never dropped.
- Nothing is filtered (`adr-014`): all 71,427 rows are imported.

### TASK-061 — Read the topic score rows

- [x] **Done**
- **Work Item:** WI-015
- **Depends on:** TASK-060
- **Acceptance criteria:** AC-FR010-01
- **Action:** Write `src/bible_ontology/topic_scores.py` that reads `topic-scores.txt` from the zip into rows with the topic label, the passage and the score, reusing the reference reader of `openbible.py` (made public for it), trims a trailing space and reports each label so fixed, and reports a row it cannot read, test first on an invented file in the same layout.

### TASK-062 — Search topics and relevance arcs

- [x] **Done**
- **Work Item:** WI-015
- **Depends on:** TASK-061
- **Acceptance criteria:** AC-FR010-01
- **Action:** Write a `SearchTopic` with its label for each topic and a `relevantTo` arc with its claim and `score` for each row, the passages in their own shard kind, test first (`adr-008`, `adr-011`); the same input gives the same bytes.

### TASK-063 — Run on the real file

- [ ] **Done**
- **Work Item:** WI-015
- **Depends on:** TASK-062
- **Acceptance criteria:** AC-FR010-01
- **Action:** Register the `topic-scores` converter, run it on the pinned file with `--jobs`, fix what the shapes reject, record the measured counts, the validation time and memory (`RSK-001`) and the shard sizes (`adr-009`), and close WI-015.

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

- [ ] **Done**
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

