# The question-answering GRAG agent

`uv run python -m bible_ontology.ask` answers a typed question from the built graph and a local Bible file (`FR-027`, `adr-037`, which extends the design file `adr-015-hybrid-grag-retrieval.md`). The graph holds no Bible text, so the verse text comes from the owner's own `bible/rvg_2004.csv` (Spanish, git-ignored, never committed).

## Pipeline

1. **Features**: one DeepSeek call (JSON, temperature 0) turns the question into entities, topics, references, relations and a language. A bad reply falls back to the plain question.
2. **Entry points** (ADR-015 stage 1): the retrieval dataset (`Retriever`: vector search over descriptions, topics, search topics and terms, plus the names index) and the passage references parsed from the question.
3. **Traversal** (stage 2): a breadth-first walk over the properties annotated `bo:chainable true`, each node once, to `--depth` (default 2), at most 200 nodes.
4. **Name bridging** (stage 3): `bo:NameMatch` links a Nave's topic to a TIPNR entity. A match with `bo:ambiguous true` is flagged and never traversed or merged (`adr-012`).
5. **Hydration** (stage 4): the `bo:Claim` records of the collected triples with their backing passages, qualifiers and `bo:Source`. Because the shortcut family claims carry no verses, passages are also routed from the seeds and their name partners through `bo:occursIn`, `bo:topicPassage` and `bo:relevantTo` claims.
6. **Answer**: the verse text of the passages found is read from the local file and one DeepSeek call (temperature 0.3) writes the answer in the language of the question, cites `BOOK C:V` references and says what is uncertain. The console prints the answer, then the references the answer cites, then the notes (what was cut or not found).

## What is sent to DeepSeek

The question, the graph facts (labels, claims, references, sources) and the text of the verses found, nothing else: never the key, `.env` or any environment value. The console prints a warning once at the start. `--show-evidence` prints the exact messages of the answer call before they are sent.

## Caps and Manager choices

These are choices made by the Manager, not by the owner, so the owner can change them:

- at most 60 facts, 40 verses and about 24,000 characters in the evidence, a range cut at 30 verses, 200 traversal nodes (`adr-037`);
- depth 2, three rows per class and five names from the retriever;
- `per_node`, the number of routed passage claims kept per seed node, is 20 (it was 10 in TASK-132 and is not listed in `adr-037`), ranked by votes, score, then IRI;
- the answer temperature is 0.3, the feature temperature 0.

## Running it

Build the graph (`bible_ontology.convert`), the retrieval dataset (`retrieval_rows`, `retrieval_index`, `retrieval_vectors`) and put your Bible CSV at `bible/rvg_2004.csv`, then run `uv run python -m bible_ontology.ask`. The first run builds `.cache/graph/index.sqlite` with a progress bar; a stopped build resumes and a rerun reparses only changed shards (`--rebuild-index` forces all). Set `LLM_API_KEY` in the environment or the local `.env`; a missing key exits 1 with a one-line message. An empty line, `/quit`, the end of the input or Ctrl-C leaves; a failing question prints one line on the error stream and the loop goes on.

## Caveats

- The verse text is Spanish; a question in another language still gets Spanish verses.
- The answer quality depends on DeepSeek and the notice of the Bible file forbids reproducing it for profit.
- Shortcut family claims carry no verses, so the verses come from the `occursIn`, `topicPassage` and `relevantTo` routing; a person with no such claim gets facts but no verse text.
- Measured on the owner's real data (TASK-132 smoke): the index build took 137 s and 532 MB, a rerun parsed 0 shards, and a question on Aaron found 49 facts and 10 routed ones with 10 verses.
