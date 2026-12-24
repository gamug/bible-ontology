# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-024, WI-026, WI-027, WI-028, WI-029, WI-030 and WI-031 are complete and recorded there; their task text stays in the git history.

WI-025 has no tasks yet; it now uploads both datasets and waits for WI-032 (the owner's decision of 2026-12-23). The owner asked that its tests use a small invented sample dataset; how the tagged-release CI gets the real built files (it cannot build the graph or run the GPU) is still open and is asked when WI-025 is planned.

## WI-032 - Retrieval dataset with vectors

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-025` (Should Have) as `adr-035` describes: it builds the retrieval dataset (Parquet files of selected rows with int8 vectors of 768 dimensions, one SQLite file with the full-text name index and the passage ordinal index) and records it in the release manifest. It does not upload; WI-025 uploads both datasets. It depends on WI-031 and WI-023, and it starts when the constitution amendment that removes the exclusions "vector store" and "SQLite build and index-builder" is merged (`adr-035` is Accepted). TASK-121 and TASK-122 need no model. TASK-123 runs the int8 ONNX file of `Xenova/multilingual-e5-base` with ONNX Runtime on the owner's 6 GB GPU (GPU package in an optional dependency group, so CI never installs it) and asks the owner about the points `adr-035` leaves open (pooling and normalisation, Parquet overhead) and reports the measured CUDA fallback; the owner also decided one Parquet file per class, a SQLite rerun test that compares rows, and that an empty class (the AI descriptions, not built yet) is skipped and reported. Every long step is idempotent and resumable with a progress bar.

### TASK-121 - Extract the rows to be vectorised

- [x] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-120
- **Acceptance criteria:** AC-FR025-01
- **Tier:** medium (parsing shards into rows, no model)
- **Action:** Test first, with invented shards and a tiny invented ontology. `src/bible_ontology/retrieval_rows.py` reads the finished shards and the ontology Turtle and yields rows for the three classes of `adr-035` (id, class, the IRI of the entity or term, the text to embed), in a fixed order so a rerun gives the same rows. It never reads `bo:Claim`, `bo:Source`, a name, a passage or any Bible text, and the tests assert this by giving it shards that hold them. It reuses the shard-finishing rule of the manifest. No model, no network, no upload.

### TASK-122 - Build the SQLite name and passage index

- [x] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-121
- **Acceptance criteria:** AC-FR025-01
- **Tier:** medium (SQLite FTS5 and integer ranges)
- **Action:** Test first. `src/bible_ontology/retrieval_index.py` builds one SQLite file with an FTS5 table over the name fields (`bo:labelEn`, `bo:translatedName`, `bo:originalText`, `bo:dStrong`) of the named entities and name forms, and a table of books and passages (`bo:usfmCode`, `bo:fromOrdinal`, `bo:toOrdinal`) with an index on the ordinals; the tests query it by name prefix, by Strong's number and by an ordinal range. It writes through a temporary file renamed at the end, skips the work when the inputs are unchanged, and shows a progress bar. SQLite files are not promised byte-identical, so the rerun test compares the rows read back, not the bytes (the owner's decision of 2026-12-23). It holds no Bible text and no `bo:Claim`.

### TASK-123 - Compute the int8 vectors

- [ ] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-121
- **Acceptance criteria:** AC-FR025-01
- **Tier:** strong design, then medium (the pooling, the normalisation and the Parquet overhead are the owner's to decide)
- **Action:** First ask the owner the pooling and normalisation the model card requires and the Parquet overhead from WI-031, and write each answer into the ADR; do not guess them. The fallback of layers the GPU cannot run is decided (they run on the CPU and are reported); the task measures which layers and how many, and tells the owner before the real run, which happens on the owner's machine. Then, test first with a fake encoder (the real model is never loaded by the tests): `src/bible_ontology/retrieval_vectors.py` downloads the int8 ONNX file and the tokenizer of `Xenova/multilingual-e5-base` pinned by revision and SHA-256 (never committed), prefixes each text with `passage: `, encodes in batches of a configurable size with ONNX Runtime on CUDA (the CPU fallback is reported, never silent, and a missing GPU build fails with a clear message), computes the per-dimension int8 ranges over the whole corpus, scales the vectors to int8 with them, and writes one Parquet file per class with the row id, the IRI, the text and the 768 int8 values, plus the ranges for the manifest. It is resumable per batch (a stop keeps the finished batches and a rerun starts after them; rows already encoded are never encoded again; the float vectors the model returns are cached in a separate resumable file per class, the ranges are computed from that cache and the Parquet files hold only the int8 values, so the final scaling does not re-run the model), shows a progress bar, and writes the final files through a temporary file renamed at the end. The packages go in an optional dependency group with the lock file updated.

### TASK-124 - Record the retrieval dataset in the release manifest

- [ ] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-122, TASK-123
- **Acceptance criteria:** AC-FR025-01
- **Tier:** medium (an extension of a tested module)
- **Action:** Test first. Extend `bible_ontology.manifest` (and `adr-034` by an amendment recorded as owner-approved only if the owner approves it) with a retrieval record: the files, bytes, SHA-256, rows per class (a class with no rows has no file and no record, and `check` does not require all three classes), vector dimension, model name and revision, and the repository `gamug/bible-ontology-retrieval`; `check` refuses a missing file, a hash that does not match, a row count that does not match the file, or a dimension other than the one recorded. Add the README Commands row for the retrieval steps and a design record `docs/design/retrieval-dataset.md` with the measured sizes that WI-031 marked `not decided`. No upload. Tick the task and move WI-032 to `CHANGELOG.md`.
