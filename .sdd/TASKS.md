# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-024, WI-026, WI-027, WI-028, WI-029 and WI-030 are complete and recorded there; their task text stays in the git history.

WI-025 has no tasks yet; it now uploads both datasets and waits for WI-032 (the owner's decision of 2026-12-23). The owner asked that its tests use a small invented sample dataset; how the tagged-release CI gets the real built files (it cannot build the graph or run the GPU) is still open and is asked when WI-025 is planned.

## WI-031 - Size estimate of the Hugging Face datasets

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-024` (Must Have): an estimate of the size of both datasets with every assumption stated, written into `docs/design/dataset-size.md`. It depends on WI-023, which is complete. The ontology and triples dataset is measured from the real `build/` (bytes and triples per source, from the same shard records as the release manifest of `adr-034`). The retrieval dataset (`adr-035`, Accepted) is estimated by class: rows counted from the real build and the ontology, 768 dimensions, int8 for the vectors (the owner's decisions of 2026-12-23). A figure that depends on something no document states is written `not decided`: the Parquet and SQLite overhead per row and the effect of int8 output calibration are measured only when WI-032 builds the files. A source with no finished build is listed as `not built`, not as zero. The estimate is a script and a document; it needs no GPU, no model and no network, and uploads nothing.

### TASK-119 - Estimate the size of the ontology and triples dataset

- [ ] **Done**
- **Work Item:** WI-031
- **Depends on:** none
- **Acceptance criteria:** AC-FR024-01
- **Tier:** medium (a reader of shard files and a table)
- **Action:** Test first, with small invented shards in a temporary folder, `tests/test_dataset_size.py`; then `src/bible_ontology/dataset_size.py` with `python -m bible_ontology.dataset_size --build build [--out docs/design/dataset-size.md]`. It reads the finished shards of a build folder (the same finished-shard rule as `bible_ontology.manifest`, reusing its functions and its triple-count cache `<source>.triples.json`, never re-parsing a shard whose cache entry is current) and returns, per source of `sources.toml`: shard count, bytes, triples and the AI-written part, with a total; a source with no finished build is `not built`. It states its assumptions (the files are uploaded as Turtle as they are, uncompressed; Hugging Face storage overhead and any compression are `not decided`), writes the table to a temporary file renamed at the end, and is idempotent. Run it on the real `build/` and put the result in `docs/design/dataset-size.md` with the date and the number of finished sources. Add a row to the README Commands table (the test `tests/test_commands_documented.py` then passes for the new module). No upload.

### TASK-120 - Estimate the size of the retrieval dataset

- [ ] **Done**
- **Work Item:** WI-031
- **Depends on:** TASK-119
- **Acceptance criteria:** AC-FR024-01
- **Tier:** medium (counts by class and arithmetic, with unknowns marked)
- **Action:** Test first, with invented shards and a tiny invented ontology. Extend `dataset_size` with the retrieval estimate by class, counted by parsing the real shards and the ontology, never guessed: AI-written descriptions (`bo:AiDescription`, `bo:descriptionText`), topics and search topics (`bo:Topic`, `bo:SearchTopic`, `bo:labelEn`), TBox terms (the `bo:` classes and properties with their labels and comments). For each class: rows, characters of embedded text, vector dimension 768, int8 bytes per vector (768 by arithmetic) and the vector bytes in total; the name index and passage index sizes are `not decided` (measured by WI-032), and so is the Parquet overhead. List the assumptions (model `multilingual-e5-base`, int8 for the parameters and the output, the text fields counted, the prefix the model expects not counted). Write the result into the same `docs/design/dataset-size.md` beside the first table, and update the `Writes` cell of the README row. No model is loaded, no vector is computed, nothing is uploaded. Tick the task and move WI-031 to `CHANGELOG.md`.

## WI-032 - Retrieval dataset with vectors

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-025` (Should Have) as `adr-035` describes: it builds the retrieval dataset (Parquet files of selected rows with int8 vectors of 768 dimensions, one SQLite file with the full-text name index and the passage ordinal index) and records it in the release manifest. It does not upload; WI-025 uploads both datasets. It depends on WI-031 and WI-023, and it starts when the constitution amendment that removes the exclusions "vector store" and "SQLite build and index-builder" is merged (`adr-035` is Accepted). TASK-121 and TASK-122 need no model. TASK-123 runs the int8 ONNX file of `Xenova/multilingual-e5-base` with ONNX Runtime on the owner's 6 GB GPU (GPU package in an optional dependency group, so CI never installs it) and asks the owner about the points `adr-035` leaves open (CUDA fallback of int8 layers, pooling and normalisation, Parquet overhead, SQLite rerun test). Every long step is idempotent and resumable with a progress bar.

### TASK-121 - Extract the rows to be vectorised

- [ ] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-120
- **Acceptance criteria:** AC-FR025-01
- **Tier:** medium (parsing shards into rows, no model)
- **Action:** Test first, with invented shards and a tiny invented ontology. `src/bible_ontology/retrieval_rows.py` reads the finished shards and the ontology Turtle and yields rows for the three classes of `adr-035` (id, class, the IRI of the entity or term, the text to embed), in a fixed order so a rerun gives the same rows. It never reads `bo:Claim`, `bo:Source`, a name, a passage or any Bible text, and the tests assert this by giving it shards that hold them. It reuses the shard-finishing rule of the manifest. No model, no network, no upload.

### TASK-122 - Build the SQLite name and passage index

- [ ] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-121
- **Acceptance criteria:** AC-FR025-01
- **Tier:** medium (SQLite FTS5 and integer ranges)
- **Action:** Test first. `src/bible_ontology/retrieval_index.py` builds one SQLite file with an FTS5 table over the name fields (`bo:labelEn`, `bo:translatedName`, `bo:originalText`, `bo:dStrong`) of the named entities and name forms, and a table of books and passages (`bo:usfmCode`, `bo:fromOrdinal`, `bo:toOrdinal`) with an index on the ordinals; the tests query it by name prefix, by Strong's number and by an ordinal range. It writes through a temporary file renamed at the end, skips the work when the inputs are unchanged, and shows a progress bar. SQLite files are not promised byte-identical, so the rerun test compares the rows read back, not the bytes (an open choice made by the Manager and to be reported). It holds no Bible text and no `bo:Claim`.

### TASK-123 - Compute the int8 vectors

- [ ] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-121
- **Acceptance criteria:** AC-FR025-01
- **Tier:** strong design, then medium (the four open points are the owner's)
- **Action:** First ask the owner the open points that `adr-035` lists (which layers of the int8 file run on CUDA and which fall back to the CPU, the pooling and normalisation the model card requires, and the Parquet overhead from WI-031) and write each answer into the ADR; do not guess them. Then, test first with a fake encoder (the real model is never loaded by the tests): `src/bible_ontology/retrieval_vectors.py` downloads the int8 ONNX file and the tokenizer of `Xenova/multilingual-e5-base` pinned by revision and SHA-256 (never committed), prefixes each text with `passage: `, encodes in batches of a configurable size with ONNX Runtime on CUDA (the CPU fallback is reported, never silent, and a missing GPU build fails with a clear message), computes the per-dimension int8 ranges over the whole corpus, scales the vectors to int8 with them, and writes one Parquet file per class with the row id, the IRI, the text and the 768 int8 values, plus the ranges for the manifest. It is resumable per batch (a stop keeps the finished batches and a rerun starts after them; rows already encoded are never encoded again; the float vectors the model returns are cached in a separate resumable file per class, the ranges are computed from that cache and the Parquet files hold only the int8 values, so the final scaling does not re-run the model), shows a progress bar, and writes the final files through a temporary file renamed at the end. The packages go in an optional dependency group with the lock file updated.

### TASK-124 - Record the retrieval dataset in the release manifest

- [ ] **Done**
- **Work Item:** WI-032
- **Depends on:** TASK-122, TASK-123
- **Acceptance criteria:** AC-FR025-01
- **Tier:** medium (an extension of a tested module)
- **Action:** Test first. Extend `bible_ontology.manifest` (and `adr-034` by an amendment recorded as owner-approved only if the owner approves it) with a retrieval record: the files, bytes, SHA-256, rows per class, vector dimension, model name and revision, and the repository `gamug/bible-ontology-retrieval`; `check` refuses a missing file, a hash that does not match, a row count that does not match the file, or a dimension other than the one recorded. Add the README Commands row for the retrieval steps and a design record `docs/design/retrieval-dataset.md` with the measured sizes that WI-031 marked `not decided`. No upload. Tick the task and move WI-032 to `CHANGELOG.md`.
