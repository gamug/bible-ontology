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
