# Size of the ontology and triples dataset

Measured on 2026-12-23 by `uv run python -m bible_ontology.dataset_size --build build`. 7 of 10 sources of `sources.toml` have a finished build.

## Assumptions

- The shards are uploaded as Turtle, as they are in `build/`, uncompressed.
- Hugging Face storage overhead and any compression are not decided.
- A source with no finished build (no `build/<source>.done`) or with no shard is `not built`, never zero, and is left out of the total.
- The AI-written part is the shards made from the answers of the model (`name-match-ai`, `place-match-ai` and the TIPNR `description` shards), as the release manifest marks them (ADR-034). A source with no such shard in the build shows 0, so 0 means none built yet, not none planned.
- Triples are counted by rdflib, one count per shard, kept in `build/<source>.triples.json`.

## Table

| Source | Shards | Bytes | Triples | AI-written bytes | AI-written triples |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `tipnr` | 8 | 39,903,566 (38.1 MiB) | 498,921 | 0 (0.0 MiB) | 0 |
| `tvtms` | 3 | 1,523,282 (1.5 MiB) | 20,425 | 0 (0.0 MiB) | 0 |
| `nave` | 5 | 85,472,596 (81.5 MiB) | 1,103,325 | 0 (0.0 MiB) | 0 |
| `cross-references` | 3 | 40,980,736 (39.1 MiB) | 515,431 | 0 (0.0 MiB) | 0 |
| `topic-scores` | 4 | 56,142,558 (53.5 MiB) | 699,651 | 0 (0.0 MiB) | 0 |
| `geocoding` | 2 | 2,021,812 (1.9 MiB) | 29,266 | 0 (0.0 MiB) | 0 |
| `name-match` | 3 | 3,326,342 (3.2 MiB) | 49,120 | 0 (0.0 MiB) | 0 |
| `name-match-ai` | not built | not built | not built | not built | not built |
| `place-match` | not built | not built | not built | not built | not built |
| `place-match-ai` | not built | not built | not built | not built | not built |
| **Total (built sources)** | 28 | 229,370,892 (218.7 MiB) | 2,916,139 | 0 (0.0 MiB) | 0 |

## Retrieval dataset estimate

Measured on 2026-12-23 by parsing the finished shards of `build/` and the `ontology/*.ttl` files (ADR-035). No model is loaded and no vector is computed: the vector bytes are rows times the dimension.

### Assumptions

- The model is `multilingual-e5-base`, 768 dimensions, with int8 for the parameters and for the output, so one vector is 768 bytes.
- The text fields counted are `bo:descriptionText` (AI descriptions), `bo:labelEn` (topics and search topics) and the `rdfs:label` and `rdfs:comment` of each `bo:` class and property (TBox terms), as characters of the text.
- The prefix the model expects ("passage: ") is NOT counted in the characters.
- A subject found in several shards counts once, so a topic that appears in two sources is one row.
- A term with no text, or a subject with no text property, has no row. A subject counts only when its type and its text are in the same shard (a topic typed in one shard and labelled in another is missed; not checked across shards).
- A subject typed as both a topic and a search topic counts in each class, and the total sums the classes.
- A class whose source has no finished build is shown as 0 and marked: 0 means none built yet, not none planned.

### Table

| Class | Rows | Characters of text | Dimension | int8 bytes per vector | Vector bytes in total |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `bo:AiDescription` (note 1) | 0 | 0 | 768 | 768 | 0 (0.0 MiB) |
| `bo:Topic` | 29,738 | 660,212 | 768 | 768 | 22,838,784 (21.8 MiB) |
| `bo:SearchTopic` | 6,714 | 86,954 | 768 | 768 | 5,156,352 (4.9 MiB) |
| TBox terms | 94 | 9,387 | 768 | 768 | 72,192 (0.1 MiB) |
| **Total** | 36,546 | 756,553 | 768 | 768 | 28,067,328 (26.8 MiB) |

Note 1: 0 rows because the source is not built for that class, so no finished shard holds it yet. It is not hidden and it is not a measured absence.

### Not decided

- The name index size (SQLite full-text search): not decided here, not measured by this tool; the index is measured in docs/design/retrieval-dataset.md.
- The passage index size (SQLite integer ranges): not decided here, not measured by this tool; the index is measured in docs/design/retrieval-dataset.md.
- The Parquet overhead (column metadata, compression): not decided here, not measured by this tool; docs/design/retrieval-dataset.md holds a proxy, and the real size is not decided until the owner's GPU run.
