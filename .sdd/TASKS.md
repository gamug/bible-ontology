# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-010 (FR-001 to FR-005) are complete and recorded there; their task text stays in the git history.

WI-011 is in progress.

## WI-011 — Pinned conversion with provenance

- [ ] **Done** (checked only when every task below is checked)

This Work Item builds what every conversion shares: pinned fetching, provenance, claims, output files and a way to run them. Parsing each source stays with WI-012 to WI-017, the coverage report with WI-019 and the re-run check with WI-021. Tests use invented data and never reach the network. The owner agreed the tasks on 2026-12-21.

Owner decisions (2026-12-21):

1. `bible_ontology` becomes an installable package built with the `uv_build` backend and is run with `uv run`; a new ADR records it.
2. A download that is replaced in place is pinned by its SHA-256, with a local copy kept outside Git. A file that differs stops the run. CI or a new machine cannot rebuild an old version without that copy.

### TASK-041 — Run the package

- [x] **Done**
- **Work Item:** WI-011
- **Depends on:** TASK-040
- **Acceptance criteria:** AC-FR006-01
- **Action:** Record decision 1 in `adr.md` and make `bible_ontology` runnable outside the tests, with a test that imports it in a fresh process.

### TASK-042 — Source pins

- [x] **Done**
- **Work Item:** WI-011
- **Depends on:** TASK-041
- **Acceptance criteria:** AC-FR006-01
- **Action:** Add a committed pin file, read with the standard library, and its loader, test first: for each input file its source name, address, pinned commit or header date (decision 2), SHA-256, licence, attribution, repository link and change note (`adr-014`). Inputs: TIPNR, TVTMS, the Nave's CSV and patch, and the OpenBible cross-references, topic scores and geocoding. Hashes come from real downloads kept outside Git; the owner approves the licence and attribution wording in the pull request.

### TASK-043 — Pinned fetch

- [x] **Done**
- **Work Item:** WI-011
- **Depends on:** TASK-042
- **Acceptance criteria:** AC-FR006-01
- **Action:** Fetch a pinned file into a cache that Git ignores, test first, using only the standard library. A file that cannot be fetched or whose hash differs stops the run before any output (`UC-003-EX2`).

### TASK-044 — Sources and claims

- [x] **Done**
- **Work Item:** WI-011
- **Depends on:** TASK-042
- **Acceptance criteria:** AC-FR006-01
- **Action:** Write the `Source` nodes from the pins and one function that adds an arc as its shortcut triple plus its `Claim`, test first: the claim IRI is a hash of source, kind, subject, object and pinned version (`adr-008`), signals and backing passages are kept as given (`adr-010`), and two different claims with one IRI are an error. Output passes the `core` and `provenance` shapes.

### TASK-045 — Output files

- [x] **Done**
- **Work Item:** WI-011
- **Depends on:** TASK-044
- **Acceptance criteria:** AC-FR006-01
- **Action:** Write graph content as `<source>/<kind>-<NNNN>.ttl` shards, test first: subjects sorted, one fixed prefix block, at most 50 MB each (`adr-009`, `adr-015`), the text guard run first, and no partial output on failure.

### TASK-046 — Conversion run

- [ ] **Done**
- **Work Item:** WI-011
- **Depends on:** TASK-043, TASK-045
- **Acceptance criteria:** AC-FR006-01
- **Action:** Add the command that fetches a source's pins, converts, validates the result against the shapes and writes the shards, test first with an invented source read from local files, and close WI-011.
