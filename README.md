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

## Commands

One command per step, all run from the repository root. `uv run python -m bible_ontology.<module> --help` prints the options of each. None of them uploads anything. Facts marked `not stated` are not in the code or the ADRs.

| Step | Command | Reads | Writes | A stopped run resumes | Network or `LLM_API_KEY` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Fetch and convert one source | `uv run python -m bible_ontology.convert <source>` | `sources.toml`, inputs cached in `.cache/sources/` | `build/<source>/` shards and `build/<source>.report.tsv` | Yes, by the finished chunks in `build/<source>.work/` (`adr-019`) | Network to fetch an input not yet cached; no key. See [Converting a source](#converting-a-source) |
| Convert all sources | `uv run python -m bible_ontology.run_all` | `sources.toml`, `.cache/sources/` | the same as `convert` for each source, the reports in `reports/`, a `build/<source>.done` mark | Yes: a source already converted is skipped and the chunks of the one that stopped are reused (`adr-026`). See [All sources at once](#all-sources-at-once) | Network to fetch inputs not yet cached; no key |
| AI matching of Nave's headings to TIPNR names | `uv run python -m bible_ontology.disambiguate` | the cached sources in `.cache/sources/` | one answer file per heading under `build/disambiguate/<model>/` | Yes, a heading with a saved answer is not asked again (`adr-028`) | Network to the DeepSeek API and `LLM_API_KEY` (from the environment or `.env`); `--dry-run` sends nothing |
| AI matching of geocoded places to TIPNR places | `uv run python -m bible_ontology.disambiguate --places` | the cached sources in `.cache/sources/` | answer files under `build/disambiguate/<model>/places/`, `build/disambiguate/<model>/places-no-candidate.json` and the Wikidata cache `build/wikidata/` | Yes, the same rule as above (`adr-030`) | Network to the DeepSeek API and Wikidata, and `LLM_API_KEY`; `--dry-run` sends nothing |
| Shape check of Turtle files | `uv run python -m bible_ontology.validate_ttl` | the Turtle files changed against `--base` (default `origin/master`), or `--all`, or the files named, or `--graph <folder>` for the whole graph of a folder (the release workflow) | nothing; prints one line per file | Not applicable: it writes nothing and a rerun checks again (`not stated` for a long run) | No network, no key |
| Release manifest | `uv run python -m bible_ontology.manifest --tag <tag> --build build --out releases` | `sources.toml`, the finished shards in `--build` and the `ontology/*.ttl` files (`--ontology`) | `<out>/<tag>.json`, through a temporary file renamed at the end (`adr-034`), and the triple-count caches `<build>/<source>.triples.json` | Not applicable: a stop leaves no half file and a rerun writes it again | No network, no key. See `docs/design/release-manifest.md` |
| Size of the ontology and triples dataset | `uv run python -m bible_ontology.dataset_size --build build --out docs/design/dataset-size.md` | `sources.toml` and the finished shards in `--build` | the Markdown tables (shards, bytes and triples per source; the retrieval estimate by class) at `--out` (printed when `--out` is not given), through a temporary file renamed at the end, and the caches `<build>/<source>.triples.json` and `<build>/retrieval-size.json` | Not applicable: a stop leaves no half file and a rerun writes it again | No network, no key. A source with no `build/<source>.done` is `not built`. See `docs/design/dataset-size.md` |
| Rows to vectorise for the retrieval dataset | `uv run python -m bible_ontology.retrieval_rows --build build --out .cache/retrieval` | the finished shards in `--build` and `ontology/*.ttl` | one JSON-lines file per non-empty class (`AiDescription`, `Topic`, `SearchTopic`, `TBox`) in `--out`, each line `id`, `class`, `iri`, `text`, through a temporary file renamed at the end, and the cache `<build>/retrieval-rows.json` | Idempotent and resumable: a stop keeps the parsed shards in the cache, a rerun parses only the changed shards and writes byte-identical files | No network, no model, no key. An empty class is skipped and reported, not an error |
| SQLite name and passage index for the retrieval dataset | `uv run python -m bible_ontology.retrieval_index --build build --ontology ontology --out .cache/retrieval/index.sqlite` | the finished shards in `--build` and `ontology/*.ttl` | one SQLite file: an FTS5 table `names` (`labelEn`, `translatedName`, `originalText` without vowel points so bare consonants match, `dStrong`, with `iri`, `entity_iri`, `kind` and the pointed text `originalPointed`) and the tables `books` and `passages` (`usfm_code`, `from_ordinal`, `to_ordinal`, indexed), through a temporary file renamed at the end, and the cache `<build>/retrieval-index.json` | Idempotent and resumable: a rerun with unchanged inputs (fingerprint kept in the file) does nothing, a stop keeps the parsed shards in the cache; rows are equal on a rerun, bytes are not promised | No network, no model, no key. No Bible text and no `bo:Claim` row |
| int8 vectors for the retrieval dataset | `uv run python -m bible_ontology.retrieval_vectors --rows .cache/retrieval --out .cache/retrieval --batch-size 32` (1 to 1024; `--probe` loads the model and a tiny batch and reports the layers that fall back to the CPU) | the JSON-lines files of `retrieval_rows` in `--rows`; the int8 ONNX file and `tokenizer.json` of `Xenova/multilingual-e5-base`, pinned by revision and SHA-256 and downloaded to `.cache/retrieval-model` (never committed) | one Parquet file per non-empty class in `--out` (`id`, `iri`, `text`, 768 int8 values), `ranges.json` (per-dimension min and max over the corpus, model name and revision), and the float-vector cache `<out>/vectors/` | Idempotent and resumable per batch: a stop keeps the finished batches, a rerun never encodes a finished row and writes byte-identical files; files go through a temporary file renamed at the end | Needs the optional group `retrieval` (`uv sync --locked --group retrieval`; never installed in CI) and an ONNX Runtime GPU build; layers the GPU cannot run fall back to the CPU and are reported; a missing GPU build fails with a clear message; the group pins the CUDA 12 build of `onnxruntime-gpu` (below 1.23) and ships its CUDA and cuDNN libraries as `nvidia-*` wheels, so a driver that supports CUDA 12.x is enough and no CUDA Toolkit is installed; the probe on the owner's RTX 4050 reported 127 layers on the CPU (`MatMulInteger`, `DynamicQuantizeLinear`) and 634 on CUDA. Model download from Hugging Face without a token; no upload. An empty class is skipped and reported |
| Retrieval record in the release manifest | `uv run python -m bible_ontology.manifest --tag <tag> --build build --retrieval .cache/retrieval --out releases` | the same inputs as the release manifest, and the retrieval folder: `<Class>.parquet` per non-empty class, `index.sqlite` and `ranges.json` | the `retrieval` key of `<out>/<tag>.json` (repository `gamug/bible-ontology-retrieval`, model name and revision, dimension, rows per class, path, bytes and SHA-256 per file), through a temporary file renamed at the end | Not applicable: a stop leaves no half file and a rerun writes a byte-identical manifest | No network, no key, no upload. `check` refuses a missing file, a hash or row count that does not match, or another dimension; without pyarrow the row and dimension checks are skipped and a note says so. See `docs/design/retrieval-dataset.md` |
| Verify and promote a release | `uv run python -m bible_ontology.publish --tag <tag> --manifest releases/<tag>.json` (`--promote` to promote, `--download <folder>` to keep the verified files, `--out <file>` for the filled manifest copy) | the manifest and the `staging` branch of `gamug/bible-ontology-graph` and of `gamug/bible-ontology-retrieval`; the token in the environment variable `HF_TOKEN` | without `--promote` nothing; with it, `staging` merged into `main` of both repositories, `manifest.json` on `main`, and the filled copy at `--out` (default `build/release-<tag>.json`) (`adr-036`) | Yes: a rerun promotes only what is not yet promoted | Network to Hugging Face and `HF_TOKEN`; only the release workflow, run by the owner's tag push, promotes. See `docs/design/release-publishing.md` |
| Choose the CI tests | `uv run python -m bible_ontology.ci_scope --base origin/master` | the git diff against the base | prints `docs_only=true` or `docs_only=false` on stdout | Not applicable: it does no long work | No network, no key |

`ci_scope` is not a step you run by hand: the CI workflow `.github/workflows/validators.yml` runs it so a change that touches only documents runs a reduced set of tests instead of the full suite (`adr-032`).

## Converting a source

`uv run python -m bible_ontology.convert <source>` converts one source pinned in `sources.toml` and writes Turtle under `build/<source>/` and a tab-separated report of what it could not use, `build/<source>.report.tsv`. `convert.CONVERTERS` has a converter for each of the ten sources in `sources.toml`. `name-match-ai` and `place-match-ai` are made from the answers of `disambiguate`: each reads the answers saved under `build/disambiguate/<model>/` (the places under `places/`) and never calls the model; a heading or place with no saved answer gives no claim and is listed in the report. The shape check is the slow part (about 16 minutes for the real TIPNR graph on 8 workers), so it runs in chunks on `--jobs N` worker processes (default: processors minus one, at most 8, each holding the whole graph in about 0.75 GB), prints its progress on stderr, and keeps every finished chunk in `build/<source>.work/`: stop it at any time, run the same command again and it resumes (a repeat on the real file took 24 seconds). The folder is removed once the shards are written (`adr-019`). The raw inputs are cached in `.cache/sources/`, which Git ignores. Keep a copy of that folder: OpenBible replaces its downloads in place, so your copy may be the only way to rebuild a pinned version.

### All sources at once

`uv run python -m bible_ontology.run_all` converts the eight sources in a fixed order (`tipnr`, `nave`, `cross-references`, `topic-scores`, `geocoding`, `name-match`, `place-match`, `tvtms`), copies each report to `reports/` and stops at the first failure, naming the source. Run the same command again to continue: a source already converted from the same pinned inputs and the same code is skipped (`--force` converts it again), and the finished chunks of the shape check of the one that stopped are reused. Every stage shows a tqdm bar on stderr (read, build the graph, load, check in chunks, write); in a log file, or with `--no-bars`, it prints plain lines instead, and the files written are the same byte for byte (`adr-026`). `--only nave tvtms` converts just those sources, `--jobs N` sets the workers, and nothing is uploaded.

## Working here

The repository follows Specification-Driven Development: see `.sdd/constitution.md`, `.sdd/SPEC.md`, `.sdd/PLAN.md`, and `.sdd/TASKS.md`. Copy `.env.example` to `.env` for the publishing token; `.env` is git-ignored and must never be committed.

## Secrets

`HF_TOKEN`, the Hugging Face write token, lives only in your local `.env` and in the CI secret store. `LLM_API_KEY`, the DeepSeek key, lives in your local `.env`. `.env.example` is the template: copy it to `.env` and set the values there. Never commit `.env`; Git ignores it, and `tests/test_no_secrets.py` checks that no tracked file holds a token.

## Licences

Scripts: MIT (see `LICENSE`). Ontology and graph content: CC BY 4.0, with the attributions to STEP Bible and Tyndale House, Nave's via Brady Stephenson's BibleData, and OpenBible.info recorded in each release manifest. Built from the [SDD Template](https://github.com/gamug/sdd-template).
