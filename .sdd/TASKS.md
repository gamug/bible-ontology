# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-016 (FR-001 to FR-011) are complete and recorded there; their task text stays in the git history.

WI-017 is in progress. WI-018 onwards have no tasks yet.

## WI-017 — TIPNR to Nave's name-match bridge

- [ ] **Done** (checked only when every task below is checked)

This Work Item writes a labelled name-match arc from a Nave's heading to each TIPNR name that matches it (FR-012). It reads the two files already pinned for `tipnr` and `nave`; tests use invented data, and the real files are read only when the converter is run.

Measured on the pinned files (2026-12-22), with the rule of `adr-012` and `adr-023`: 5,319 Nave's headings and 4,248 TIPNR records (11 excluded); 213 lines start `Also called`, of which 179 headings have a readable alias directly under the heading, 45 pieces are not written in capitals and 23 alias lines sit under a numbered sense; 1,609 headings have one candidate (39 of them only through an alias), 599 have several and 3,111 have none.

Calls agreed with the tasks (the owner decided the first two on 2026-12-22; all are in `adr-023`):

- The claims name their own Source, `name-match`, a third entry in `sources.toml` that repeats the two pinned files of `tipnr` and `nave`.
- An ambiguous heading gets one claim per candidate, each marked `ambiguous true` with the `candidateCount`, as `adr-012` says; `UC-004-EX1` in `docs/PRODUCT.md` is amended to match.
- A candidate is a TIPNR record that is not `EXCLUDED OTHER`, named by its `labelEn`. Only a heading is matched, by the normalisation of `adr-012`, and its aliases are read as `adr-023` says. Verse overlap is not used and not recorded.
- A claim is a `NameMatch` with `nameMatchTarget`, `method`, `ambiguous` and `candidateCount`, no predicate, no object and no shortcut triple, and nothing is ever `owl:sameAs`.

### TASK-069 — Pin the `name-match` source

- [x] **Done**
- **Work Item:** WI-017
- **Depends on:** TASK-068
- **Acceptance criteria:** AC-FR012-01
- **Action:** Add the `name-match` entry to `sources.toml` (`adr-023`) and test first that it loads, that its two files have the same name, URL and SHA-256 as those of `tipnr` and `nave`, and that its licence and attribution cover both.

### TASK-070 — Write a name-match claim

- [ ] **Done**
- **Work Item:** WI-017
- **Depends on:** TASK-069
- **Acceptance criteria:** AC-FR012-01
- **Action:** Add `add_name_match` to `src/bible_ontology/claims.py`, test first: a `NameMatch` claim with subject, target, method, ambiguous and candidate count, `noVerseInSource true` and no predicate, object or shortcut triple; the same input gives the same claim IRI; a count under 1, an unknown method or a non-IRI term is refused; the claim passes the shapes and no `owl:sameAs` appears.

### TASK-071 — Find the candidates of each heading

- [ ] **Done**
- **Work Item:** WI-017
- **Depends on:** TASK-070
- **Acceptance criteria:** AC-FR012-01
- **Action:** Write `src/bible_ontology/name_match.py`, test first on invented records and lines: the normalisation of `adr-012` (case-folded, diacritics removed, leading article removed), the aliases of `adr-023`, the candidates with their method, and the report items for ambiguous headings, unmatched headings, unused alias pieces and excluded records.

### TASK-072 — Write the bridge graph

- [ ] **Done**
- **Work Item:** WI-017
- **Depends on:** TASK-071
- **Acceptance criteria:** AC-FR012-01
- **Action:** Add `add_matches` to `src/bible_ontology/name_match.py`, test first: one claim per candidate (kind `match`) and the type, `sourceTag`, `labelEn` and `depth` of both ends (kind `endpoint`) so that the shards check alone; the output passes the shapes and the same input gives the same bytes.

### TASK-073 — Run on the real files

- [ ] **Done**
- **Work Item:** WI-017
- **Depends on:** TASK-072
- **Acceptance criteria:** AC-FR012-01
- **Action:** Register the `name-match` converter in `src/bible_ontology/convert.py` (its test pins the registry), run it on the pinned files with `--jobs`, fix what the shapes reject, record the counts, the check time and memory (`RSK-001`) and the shard sizes (`adr-009`), and close WI-017.
