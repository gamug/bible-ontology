# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-022, WI-027, WI-028, WI-029 and WI-030 are complete and recorded there; their task text stays in the git history.

WI-024 to WI-026, WI-031 and WI-032 have no tasks yet.

## WI-023 - Release manifest

- [ ] **Done** (checked only when every task below is checked)

This Work Item builds the release manifest of `FR-018` as `releases/<tag>.json`, the format and the unset revision decided in `adr-034` (owner, 2026-12-23): a record for every source in `sources.toml` (version, licence, attribution, change note, input hashes), every shard with its hash, its triple count and an AI-written mark, the triple count of every source and a total, the accepted risks of `adr-014` and `RSK-002`, and a dataset revision that stays `null` until WI-025 records it. It depends on WI-014 to WI-019 and WI-022, which are complete. The tier design of `adr-031` is tried here for the first time: each task has a `Tier:` and the Manager joins the last review round. The manifest holds no Bible text and no secret, and its rerun is byte-identical (`FR-016`). The real manifest of a release is committed when the release is tagged, not in this Work Item.

### TASK-111 - Write the source records of the manifest

- [x] **Done**
- **Work Item:** WI-023
- **Depends on:** none
- **Acceptance criteria:** AC-FR018-01
- **Tier:** medium (one module and clear tests, no design choice left)
- **Action:** Test first, with an invented `sources.toml` fixture: `bible_ontology.manifest.source_records(pins)` returns one record for every source of `sources.toml`, sorted by key, with name, version, licence, attribution, source URL, change note and, for each input file, its name and SHA-256. A source with no licence or no attribution stops the run and names its key. The record holds no file content. Check it on the real `sources.toml` (10 sources).

### TASK-112 - List the shards with their hashes and the AI-written mark

- [x] **Done**
- **Work Item:** WI-023
- **Depends on:** TASK-111
- **Acceptance criteria:** AC-FR018-01
- **Tier:** medium (reads the converters and `adr-013`, `adr-028` and `adr-030` to find the AI-written kinds)
- **Action:** Test first, with a small invented build folder: `shard_records(build)` lists every `<source>/<kind>-<NNNN>.ttl` with its path, size in bytes, SHA-256 and exact triple count in the key `triples` (parsed with rdflib, not estimated), sorted by path, and marks as AI-written the `description` shard of `tipnr` and every shard of the sources `name-match-ai` and `place-match-ai` (both are keys of `sources.toml`; the Developer confirms the `description` kind in the code and in `adr-013`, `adr-028` and `adr-030`, and reports it). A source folder with no `<source>.done` file beside it in the build folder, or that is not in `sources.toml`, stops the run with its name. Hashing and counting show a progress bar; counting parses each shard and takes minutes on the real build, so counts are kept in `<source>.triples.json` beside `<source>.done` in the build folder (not in the `<source>.work/` folder, which `adr-019` removes), mapping each shard to its SHA-256, the rdflib version and the count and a rerun skips a shard whose SHA-256 and rdflib version are unchanged. The scan for source folders ignores `*.work` folders and `*.triples.json` files, and neither the sidecar nor the rdflib version enters the manifest (resumable, `adr-031`); a rerun gives the same list.

### TASK-113 - Record the accepted risks and the dataset revision field

- [x] **Done**
- **Work Item:** WI-023
- **Depends on:** TASK-111
- **Acceptance criteria:** AC-FR018-01
- **Tier:** medium (transcribes text from `adr-014`, `adr-013` and `RSK-002`; a Reader finds the passages first)
- **Action:** Test first: add `releases/metadata.toml` with the dataset id `gamug/bible-ontology-graph`, the accepted risks and the consumer advice of `adr-013` (show AI-written descriptions only when labelled), each taken from `adr-014`, `RSK-002` and `adr-013` and invented nowhere. `risk_records()` reads it; every risk names a source key of `sources.toml` or `all`, and a risk with no source or text stops the run. `adr-007` says each source's verified numbering is recorded in its release metadata, so it is recorded here only where `adr-007`, `adr-024` or the research notes state it, and as `not stated` otherwise. The manifest field `datasetRevision` is `null`, and the check says it is unset.

### TASK-114 - Build and check the manifest with one command

- [ ] **Done**
- **Work Item:** WI-023
- **Depends on:** TASK-111, TASK-112, TASK-113
- **Acceptance criteria:** AC-FR018-01
- **Tier:** medium (joins the three parts; the Manager checks the code against this design record in the last review round, as `adr-031` says)
- **Action:** Test first: `python -m bible_ontology.manifest --tag <tag> --build build --out releases` writes `releases/<tag>.json` with sorted keys and a final newline, through a temporary file renamed at the end, so a rerun is byte-identical and a stop leaves no half file. The manifest joins `source_records` (TASK-111, merged) with the shard counts and adds `triples` per source and `totalTriples`, each the sum of its shard counts. `check(manifest)` refuses a manifest whose source or total count is not that sum, with a source of `sources.toml` missing, a licence or attribution missing, a shard whose hash does not match its file, or no `datasetRevision` key. A tag must be a safe file name; no format is imposed. Run it on the real `build/` folder into a folder outside the repository and report the counts. Write `docs/design/release-manifest.md`, and add a test that every manifest committed under `releases/` passes `check`. Tick the task and move WI-023 to `CHANGELOG.md`. The upload and the revision belong to WI-025.
