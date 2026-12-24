# The retrieval dataset

This note describes the retrieval dataset that `FR-025` requires, as ADR-035 decided it, and its record in the release manifest of ADR-034 (WI-032, TASK-124). The dataset is published to the Hugging Face repository `gamug/bible-ontology-retrieval`, private like the graph dataset. The upload belongs to WI-025 and needs the owner's approval; nothing here uploads. The dataset holds no Bible text, only the labels, names and descriptions of the graph, and book-chapter-verse ordinals.

## Layout

The files live in `.cache/retrieval` (outside `build/`, because `manifest.shard_records` refuses a `build/` folder that is not a key of `sources.toml`):

- `<Class>.parquet`, one per non-empty class (`AiDescription`, `Topic`, `SearchTopic`, `TBox`), written by `python -m bible_ontology.retrieval_vectors`. Columns: `id`, `iri`, `text` (the embedded text, without the `passage: ` prefix) and `vector` (a fixed-size list of 768 int8 values). A class with no rows has no file; the AI-description class has no built shard yet, so it has none.
- `index.sqlite`, written by `python -m bible_ontology.retrieval_index`: the FTS5 table `names`, and the tables `books` and `passages` (`usfm_code`, `from_ordinal`, `to_ordinal`, indexed), plus a `meta` table with the fingerprint of the inputs.
- `ranges.json`: the per-dimension `min` and `max` of the corpus, the dimension, the model name and revision, the row count per class, the prefix, the pooling and the scaling formula. A consumer needs it to scale its query vectors to int8, so it is published with the files.

## The manifest record

The record is the key `retrieval` of the manifest, present only when the manifest is written with `--retrieval .cache/retrieval`; a manifest without the option has no such key and keeps its earlier shape. It holds:

- `repository`: `gamug/bible-ontology-retrieval` (the check refuses any other value).
- `model`: `name` and `revision`, read from `ranges.json` (`model` and `model_revision`).
- `dimension`: 768, read from `ranges.json`.
- `ranges`: the file name of the ranges file, `ranges.json`.
- `rows`: the number of rows per non-empty class. A class with no rows is absent here and has no file record.
- `files`: one record per file, sorted by path: `path`, `bytes` and `sha256`, and for a Parquet file also `class` and `rows`. They are the Parquet files, `index.sqlite` and `ranges.json`.

## The check

`check(manifest, build, retrieval=folder)` raises `ManifestError` when a recorded file is missing, when its hash or its byte size does not match, when the file holds a number of rows other than the recorded one, when the vector column is not an int8 list of the recorded dimension, or when `ranges.json` states another dimension. It does not require every class: only the classes in `rows` are looked up. Without `retrieval=folder` only the record itself is checked (the fields, the repository, one file record per class with rows). The row count and the vector dimension are read with pyarrow, which is an optional package; when it is missing, the hash checks still run, the row and dimension checks are skipped, and `check` returns a note that says so (the command prints it to the error stream as `manifest: note: ...`), so a skipped check is never reported as a pass. The record is deterministic: the manifest is byte-identical on a rerun with the same files.

## Sizes

SQLite name and passage index: measured on the real build, read from `.cache/retrieval/index.sqlite`. The file is 13,533,184 bytes (12.9 MiB). It holds 9,859 rows in `names` (3,054 `Person`, 1,006 `Place`, 118 `Group`, 101 `OtherName` and 5,580 `NameForm`), 66 rows in `books` and 46,148 rows in `passages`. The FTS5 index of `names` and the two ordinal indexes are inside this size. The built file is not byte-reproducible (rows are equal on a rerun, bytes are not promised), so the manifest records the hash of the file it saw.

Parquet overhead, an upper-bound proxy and not a real measurement: the GPU encoding has not run, so there are no real vectors. To bound the overhead, one Parquet file per class was written in a temporary folder from the real rows of `retrieval_rows` (Topic 29,738, SearchTopic 6,714, TBox 94; AiDescription has none) with RANDOM int8 vectors (seeded numpy values from -127 to 127), the same columns as the real files and the default pyarrow settings. Random vectors do not compress, which is the worst case; real e5 vectors scaled to int8 may compress somewhat.

| Class | Rows | Parquet bytes | Bytes per row | Raw vector bytes | Text, id and IRI bytes |
| --- | --- | --- | --- | --- | --- |
| Topic | 29,738 | 24,300,742 | 817.2 | 22,838,784 | 2,913,592 |
| SearchTopic | 6,714 | 5,485,134 | 817.0 | 5,156,352 | 658,116 |
| TBox | 94 | 84,360 | 897.4 | 72,192 | 15,848 |
| Total | 36,546 | 29,870,236 (28.5 MiB) | 817.3 | 28,067,328 | 3,587,556 |

Against the 768 raw bytes of a vector, a row costs about 817 bytes in this proxy, which is 49 bytes (6.4 percent) above the raw vector, even though the rows also carry the id, the IRI and the text (3,587,556 bytes uncompressed over all rows, about 98 per row). The text, id and IRI columns compress well enough that the Parquet metadata and the strings add little over the vectors. Do not read this as the real size: it depends on random vectors and on the real compression of the text.

Real vector bytes per row and the real Parquet size stay `not decided` until the owner's GPU run of `retrieval_vectors`; the size estimate of `dataset-size.md` (768 raw bytes per row, 26.8 MiB) is the figure to replace then. The Hugging Face storage overhead is not decided either.

## Ask the dataset

`uv run python -m bible_ontology.chat` opens a console chat over the dataset in `.cache/retrieval`: type a question and it prints, for each class, the rows nearest by cosine similarity, then the names that match. The question is encoded with the `query: ` prefix, while the rows were encoded with `passage: `, as the E5 model expects. The questions are encoded on the CPU by default, so the chat runs without a GPU; `--gpu` uses CUDA. It shows descriptions, topic headings and term labels and never Bible text or verses, because the dataset holds none. An empty line, `/quit` or the end of the input leaves.
