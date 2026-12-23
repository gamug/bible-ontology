# bible-ontology

An open Bible knowledge graph in Turtle: an OWL 2 ontology, SHACL shapes, and the Python scripts that build the graph content from human-curated open datasets (STEPBible TIPNR and TVTMS, Nave's Topical Bible, OpenBible.info). The graph holds no Bible text; it points to passages only by book, chapter, and verse, so it works with any Bible version.

## Where things live

| Path | Contents |
| :--- | :--- |
| `ontology/` | The Turtle ontology and SHACL shapes (six Turtle ontology files and one SHACL shapes file for each, written under the Accepted ADRs) |
| `docs/research/` | Source-research notes on the datasets |
| `docs/audit/` | The design-audit register |
| `bible-ontology-design.md` | Draft design, audited before any ontology is written |
| `src/` | Conversion and publishing scripts (Python 3.12, managed by `uv`) |
| `releases/` | Release manifests and coverage reports |
| `docs/PRODUCT.md`, `adr.md`, `.sdd/` | Approved discovery, architecture decisions, and the spec-driven plan |
| Hugging Face dataset | The graph content (nodes and arcs); its id is set at the first release |

## Getting started

Prerequisites: `git`, [`uv`](https://docs.astral.sh/uv/), and [`gitleaks`](https://github.com/gitleaks/gitleaks). Then, from a clean checkout:

```bash
bash scripts/init.sh
```

The script installs the locked Python 3.12 environment, installs the git hooks, and runs the baseline checks (`ruff`, `pytest`, `pre-commit`). A missing prerequisite or a failing step stops it with the error and a recovery hint. Re-running it is safe.

## Converting a source

`uv run python -m bible_ontology.convert <source>` converts one source pinned in `sources.toml` and writes Turtle under `build/<source>/` and a tab-separated report of what it could not use, `build/<source>.report.tsv`. Only `tipnr` has a converter so far. The shape check is the slow part (about 16 minutes for the real TIPNR graph on 8 workers), so it runs in chunks on `--jobs N` worker processes (default: processors minus one, at most 8, each holding the whole graph in about 0.75 GB), prints its progress on stderr, and keeps every finished chunk in `build/<source>.work/`: stop it at any time, run the same command again and it resumes (a repeat on the real file took 24 seconds). The folder is removed once the shards are written (`adr-019`). The raw inputs are cached in `.cache/sources/`, which Git ignores. Keep a copy of that folder: OpenBible replaces its downloads in place, so your copy may be the only way to rebuild a pinned version.

### All sources at once

`uv run python -m bible_ontology.run_all` converts the eight sources in a fixed order (`tipnr`, `nave`, `cross-references`, `topic-scores`, `geocoding`, `name-match`, `place-match`, `tvtms`), copies each report to `reports/` and stops at the first failure, naming the source. Run the same command again to continue: a source already converted from the same pinned inputs and the same code is skipped (`--force` converts it again), and the finished chunks of the shape check of the one that stopped are reused. Every stage shows a tqdm bar on stderr (read, build the graph, load, check in chunks, write); in a log file, or with `--no-bars`, it prints plain lines instead, and the files written are the same byte for byte (`adr-026`). `--only nave tvtms` converts just those sources, `--jobs N` sets the workers, and nothing is uploaded.

## Working here

The repository follows Specification-Driven Development: see `.sdd/constitution.md`, `.sdd/SPEC.md`, `.sdd/PLAN.md`, and `.sdd/TASKS.md`. Copy `.env.example` to `.env` for the publishing token; `.env` is git-ignored and must never be committed.

## Licences

Scripts: MIT (see `LICENSE`). Ontology and graph content: CC BY 4.0, with the attributions to STEP Bible and Tyndale House, Nave's via Brady Stephenson's BibleData, and OpenBible.info recorded in each release manifest. Built from the [SDD Template](https://github.com/gamug/sdd-template).
