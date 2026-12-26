# Implementation Plan

> Derived from the approved `docs/PRODUCT.md` (approved 2026-12-21).

## FR-001 — Discover and initialize the project

FR-001 is the initialization requirement. It is fulfilled by completing WI-001 through WI-006 in order, and is complete. The product requirements discovered in WI-001 are `FR-002` to `FR-021`; their Work Items (WI-007 to WI-026) are under "Product Work Items" below.

### Acceptance criteria

The acceptance criteria `AC-FR001-01` through `AC-FR001-06` are defined in [`SPEC.md`](./SPEC.md#acceptance-criteria). Each Work Item below names the criterion it satisfies.

## Work items

### WI-001 — Run the discovery skill and create PRODUCT.md

**Parent:** FR-001  
**Depends on:** none  
**Acceptance criteria:** AC-FR001-01

Run [`SKILL.md`](../skills/sdd-init/SKILL.md) through all six phases. Collect the user's problem definition, actors, workflows, requirements, user stories, stack evaluation, ADRs, environment and governance decisions, risks, and roadmap in `docs/PRODUCT.md`, built from the skill's `templates/product-template.md`, and seed the root `adr.md` from its ADRs. Discovery runs first: no other FR-001 work starts before it, and `validate_config.py` refuses to run until `docs/PRODUCT.md` is approved; it does not check `adr.md`, so the acceptance of the seeded ADRs is a manual exit criterion below.

The skill must ask focused questions interactively. It must not guess missing inputs. When an answer is required, the question must state what decision is needed, why it affects the project, and what concrete options or examples the user should consider.

**Exit criteria:** Every `UNRESOLVED:` decision has been resolved with the user, `docs/PRODUCT.md` records the user's approval and the hash of the approved content in its `## Approval` section, `validate_discovery.py docs/PRODUCT.md` passes without `--draft`, and every seeded ADR in `adr.md` is `Accepted` with `Approved by` and `Approved on` filled from the approver and first approval date recorded in `docs/PRODUCT.md`.

### WI-002 — Create config.yaml

**Parent:** FR-001  
**Depends on:** WI-001 (approved `docs/PRODUCT.md` and accepted seeded ADRs)  
**Acceptance criteria:** AC-FR001-02

Build root `config.yaml` from scratch with `validate_config.py scaffold`, which lists every key required by the generic `$SKILL_DIR/memory/constitution.md` template and the PRODUCT.md section each one usually comes from.

1. Fill values that `docs/PRODUCT.md` states explicitly, with source `PRODUCT.md § <section>`. The cited section must have no subsections and contain each value (every item, for lists and maps) as a whole token.
2. Define the project's domain sections (`domain_sections`) from the use cases, requirements, ADRs, and risks, and confirm them with the user. The template carries no domain rules of its own. Their source is always `user, YYYY-MM-DD`.
3. Ask the user for every other value. A value PRODUCT.md only implies is proposed and confirmed, never written silently. Record answers with source `user, YYYY-MM-DD`.

Every value and its source is recorded in the `Configuration Decisions` table of `docs/PRODUCT.md`. `validate_config.py check` must pass.

**Exit criteria:** `check` passes: every key is defined and has a recorded source matching its value.

### WI-003 — Render constitution.md and synchronize SDD objects

**Parent:** FR-001  
**Depends on:** WI-002  
**Acceptance criteria:** AC-FR001-03

Render `.sdd/constitution.md` from root `config.yaml` and the immutable `$SKILL_DIR/memory/constitution.md` template with `validate_config.py render`. Rendering re-runs `check` and fails on any missing value or leftover placeholder; no questions are asked in this WI. The rendered file is never edited by hand: any later `config.yaml` change updates its `Configuration Decisions` row and re-runs `render`.

Then create or update all SDD objects under `.sdd/`—`SPEC.md`, `PLAN.md`, `TASKS.md`, and `CHANGELOG.md`—to match the approved `docs/PRODUCT.md` definition while preserving the `FR > WI > Task` hierarchy and traceability. `FR-001` stays the initialization requirement; product requirements are numbered from `FR-002`. Task and Work Item progress starts being tracked in `.sdd/TASKS.md` here, with the tasks completed so far, and the Work Items they complete, checked.

**Exit criteria:** `validate_config.py render --verify` passes, and all SDD objects agree with `docs/PRODUCT.md`.

### WI-004 — Create folders and non-programmatic dependencies

**Parent:** FR-001  
**Depends on:** WI-003  
**Acceptance criteria:** AC-FR001-04

Create the directories, configuration locations, documentation locations, environment templates, container metadata, and other non-programmatic dependencies selected in `docs/PRODUCT.md`. Do not implement application source code in this WI.

**Exit criteria:** Required non-programmatic project structure exists and matches the approved constitution and PRODUCT definition.

### WI-005 — Set up the system environment

**Parent:** FR-001  
**Depends on:** WI-004  
**Acceptance criteria:** AC-FR001-05

Set up the development environment using the approach selected in `docs/PRODUCT.md`: devcontainer, Docker, host tooling, or an explicitly approved no-container setup. Configure runtimes, package managers, services, environment variables, quality tools, and CI prerequisites as applicable.

**Exit criteria:** The selected environment can be created and the documented baseline checks can run without committed secrets.

### WI-006 — Automate environment reproduction

**Parent:** FR-001  
**Depends on:** WI-005  
**Acceptance criteria:** AC-FR001-06

Create the automation needed to reproduce the environment setup from a clean checkout. Prefer `scripts/init.sh` when compatible with the approved environment; otherwise use the project-appropriate equivalent and document why. Configure the fork's pre-commit hook and `.github/workflows/validators.yml` with the project's own quality gates. The discovery and configuration validators serve initialization only and are not part of them.

**Exit criteria:** Re-running the initialization automation produces the documented environment or reports actionable errors, the procedure is documented for contributors, and the pre-commit hook and CI run the project's quality gates.

## Product Work Items

Each product requirement from `docs/PRODUCT.md` has one Work Item, ordered vertically by source: the audit and the ontology first, then one source at a time, then bridges, the manifest, and publishing. The Work Items' tasks are decomposed in `.sdd/TASKS.md` when each Work Item starts, never before its dependencies are done. No ontology Turtle or graph content is written until the ADRs named in the constitution's project constraints are Accepted (exit criterion of WI-007).

### WI-007 — Design audit

**Parent:** FR-002  
**Depends on:** WI-006  
**Acceptance criteria:** AC-FR002-01

First task of this Work Item: move the research notes from `ontology/` to `docs/research/` (owner decision, 2026-12-21; `ontology/` becomes the home of the Turtle ontology), update every reference to them including `docs/PRODUCT.md`, and have the owner re-approve `docs/PRODUCT.md`, which keeps `First approved on`.

Implement FR-002: WHEN the design audit is run, the repository shall record each discrepancy between `bible-ontology-design.md` and the `docs/research/` notes with its resolution as an accepted ADR or an amended specification.

**Exit criteria:** AC-FR002-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-008 — Ontology classes and properties in Turtle

**Parent:** FR-003  
**Depends on:** WI-007  
**Acceptance criteria:** AC-FR003-01

Implement FR-003: The repository shall define the ontology as RDFS and OWL 2 classes and properties in Turtle files.

**Exit criteria:** AC-FR003-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-009 — SHACL shapes

**Parent:** FR-004  
**Depends on:** WI-008  
**Acceptance criteria:** AC-FR004-01

Implement FR-004: The repository shall define SHACL shapes that constrain every ontology class, edge, and provenance field.

**Exit criteria:** AC-FR004-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-010 — Passages as b-c-v Segments, no Bible text

**Parent:** FR-005  
**Depends on:** WI-008, WI-009  
**Acceptance criteria:** AC-FR005-01

Implement FR-005: The graph shall contain no Bible text of any version and shall reference passages only by book, chapter, and verse (`b-c-v`) segments.

**Exit criteria:** AC-FR005-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-011 — Pinned conversion with provenance

**Parent:** FR-006  
**Depends on:** WI-009  
**Acceptance criteria:** AC-FR006-01

Implement FR-006: WHEN a source is converted, the conversion script shall fetch the pinned source version and write Turtle nodes and arcs that each carry source, pinned version, licence, and attribution.

**Exit criteria:** AC-FR006-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-012 — TIPNR content

**Parent:** FR-007  
**Depends on:** WI-010, WI-011  
**Acceptance criteria:** AC-FR007-01

Implement FR-007: The graph shall hold TIPNR-derived people, groups, places, other proper nouns, family arcs, and name occurrences.

**Exit criteria:** AC-FR007-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-013 — Nave's content

**Parent:** FR-008  
**Depends on:** WI-010, WI-011  
**Acceptance criteria:** AC-FR008-01

Implement FR-008: The graph shall hold Nave's headings, subtopic arcs, see-also arcs, and verse-range index arcs.

**Exit criteria:** AC-FR008-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-014 — OpenBible cross-references

**Parent:** FR-009  
**Depends on:** WI-010, WI-011  
**Acceptance criteria:** AC-FR009-01

Implement FR-009: The graph shall hold OpenBible cross-reference arcs with 10 or more votes, storing target verse ranges as from-to bounds.

**Exit criteria:** AC-FR009-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-015 — OpenBible search topics

**Parent:** FR-010  
**Depends on:** WI-013  
**Acceptance criteria:** AC-FR010-01

Implement FR-010: The graph shall hold OpenBible search topics in classes and arcs separate from Nave's topics and labelled as search-derived.

**Exit criteria:** AC-FR010-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-016 — OpenBible geocoding

**Parent:** FR-011  
**Depends on:** WI-012  
**Acceptance criteria:** AC-FR011-01

Implement FR-011: The graph shall hold OpenBible geocoding places with coordinates and identification confidence.

**Exit criteria:** AC-FR011-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-017 — TIPNR to Nave's name-match bridge

**Parent:** FR-012  
**Depends on:** WI-012, WI-013  
**Acceptance criteria:** AC-FR012-01

Implement FR-012: WHEN names in TIPNR and Nave's match, the conversion script shall write a labelled name-match arc and shall never assert identity with `owl:sameAs`.

**Exit criteria:** AC-FR012-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-018 — TVTMS versification alignment

**Parent:** FR-013  
**Depends on:** WI-010  
**Acceptance criteria:** AC-FR013-01

Implement FR-013: The graph shall hold the TVTMS versification alignment between numbering schemes as arcs between segments.

**Exit criteria:** AC-FR013-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-019 — Conversion coverage report

**Parent:** FR-014  
**Depends on:** WI-011  
**Acceptance criteria:** AC-FR014-01

Implement FR-014: IF a source record cannot be converted, THEN the conversion script shall list it in a report with its reason and shall not drop it silently.

**Exit criteria:** AC-FR014-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-020 — CI shape validation

**Parent:** FR-015  
**Depends on:** WI-009  
**Acceptance criteria:** AC-FR015-01

Implement FR-015: WHEN a pull request changes Turtle files, continuous integration shall validate every changed ontology, shape, and fixture file against the SHACL shapes.

**Exit criteria:** AC-FR015-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-021 — Deterministic conversion

**Parent:** FR-016  
**Depends on:** WI-011  
**Acceptance criteria:** AC-FR016-01

Implement FR-016: WHEN a conversion is re-run from the same pinned source version, the script shall produce byte-identical Turtle.

**Exit criteria:** AC-FR016-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-022 — AI-labelled TIPNR descriptions

**Parent:** FR-017  
**Depends on:** WI-012  
**Acceptance criteria:** AC-FR017-01

Implement FR-017: The graph shall keep AI-written TIPNR descriptions in a separate property marked as AI-written so they can be removed without affecting any arc.

**Exit criteria:** AC-FR017-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-023 — Release manifest

**Parent:** FR-018  
**Depends on:** WI-014, WI-015, WI-016, WI-017, WI-018, WI-019, WI-022  
**Acceptance criteria:** AC-FR018-01

Implement FR-018: WHEN a release is tagged, the repository shall include a manifest with attribution and licence records for every source, the pinned source versions, and the published dataset revision.

**Exit criteria:** AC-FR018-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-024 — Single command per step

**Parent:** FR-019  
**Depends on:** WI-011  
**Acceptance criteria:** AC-FR019-01

Implement FR-019: WHERE a conversion or validation step is run locally, the repository shall run it through a single documented command per step.

**Exit criteria:** AC-FR019-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-025 — CI publishing to Hugging Face

**Parent:** FR-020  
**Depends on:** WI-020, WI-021, WI-023, WI-026, WI-032  
**Acceptance criteria:** AC-FR020-01

Implement FR-020: WHEN a release is tagged and the whole graph validates against the shapes, continuous integration shall upload the graph content to the Hugging Face dataset repository, and the retrieval dataset of FR-025 to its own repository, using a token held only in the CI secret store.

**Exit criteria:** AC-FR020-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-026 — No secrets in the repository

**Parent:** FR-021  
**Depends on:** WI-006  
**Acceptance criteria:** AC-FR021-01

Implement FR-021: The repository shall contain no secret value: the Hugging Face token lives only in the ignored local `.env` file and in the CI secret store, and the repository shall provide a `.env.example` with a placeholder.

**Exit criteria:** AC-FR021-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-027 — AI-suggested name-match disambiguation

**Parent:** FR-022  
**Depends on:** WI-017, WI-009  
**Acceptance criteria:** AC-FR022-01

Implement FR-022: WHEN a Nave's heading matches several TIPNR names, the disambiguation script shall write each model pick as a separate name-match claim marked as AI-suggested with its model, date and reason, shall keep the deterministic claims unchanged, and shall never assert identity.

**Exit criteria:** AC-FR022-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

## Planning rules

- `TASKS.md` must contain the tasks for these Work Items, with one explicit parent WI per task.
- Work Items and tasks must be completed in dependency order.
- Material ambiguity is a question for the user, not an implementation guess.

### WI-028 — Psalm titles and subverses stay out of scope

**Parent:** FR-014  
**Depends on:** WI-019  
**Acceptance criteria:** AC-FR014-01

Implement FR-014 for the references that have no passage: IF a source reference is a verse 0 (a Psalm title) or a subverse (such as 1 Kings 18:33a), THEN the conversion reports list it with its reason, the documents state that these references are outside the graph, and no claim points at a wider passage in their place.

**Exit criteria:** AC-FR014-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-029 — Same-name place matches

**Parent:** FR-023  
**Depends on:** WI-016, WI-017  
**Acceptance criteria:** AC-FR023-01

Implement FR-023: WHEN a geocoded place has no TIPNR place by exact tag, the place-match scripts shall write a place-match claim to each TIPNR place that has the same name, and shall never assert identity.

**Exit criteria:** AC-FR023-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-030 — AI-suggested place matches

**Parent:** FR-023  
**Depends on:** WI-029, WI-027  
**Acceptance criteria:** AC-FR023-01

Implement FR-023: WHEN a geocoded place has several same-name TIPNR places, or none, the place-match script shall write each model pick as a separate place-match claim marked as AI-suggested with its model, date and reason, and shall take the candidates for a place with no same-name place from Wikidata aliases.

**Exit criteria:** AC-FR023-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-031 — Size estimate of the Hugging Face datasets

**Parent:** FR-024  
**Depends on:** WI-023  
**Acceptance criteria:** AC-FR024-01

Implement FR-024: estimate the size of the ontology and triples dataset from the real build (shards, bytes and triples per source, as the manifest of WI-023 records them) and of the retrieval dataset of FR-025 (rows, vector dimension, bytes per vector and index sizes per vectorised class), and write the estimate with every assumption (the embedding model and dimension, the text fields counted) into `docs/design`. A figure that depends on a decision no document states is marked `not decided`, not guessed.

**Exit criteria:** AC-FR024-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-032 — Retrieval dataset with vectors

**Parent:** FR-025  
**Depends on:** WI-031, WI-023  
**Acceptance criteria:** AC-FR025-01

Implement FR-025: build the selectively vectorised retrieval dataset (dense vectors for AI-written descriptions, topics and ontology terms; full-text and passage-bound indexes for names and canon structure; no vectors for claims or sources) beside the ontology and triples dataset, and record it in the release manifest; WI-025 uploads it. The design is `adr-035` (Accepted by gamug on 2026-12-23): the model `multilingual-e5-base` int8 (the Xenova ONNX file) with 768 dimensions run by ONNX Runtime on the GPU, Parquet vectors, one SQLite index file, the private repository `gamug/bible-ontology-retrieval`. WI-032 starts when the constitution amendment that removes the "vector store" and "SQLite build and index-builder" exclusions (`config.yaml` and the hash-guarded `docs/PRODUCT.md`) is merged; the upload needs the owner's explicit approval.

**Exit criteria:** AC-FR025-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-033 — Console chat over the retrieval dataset

**Parent:** FR-026  
**Depends on:** WI-032  
**Acceptance criteria:** AC-FR026-01

Implement FR-026: a console chat (`python -m bible_ontology.chat`) that reads the local retrieval dataset built by WI-032 (the Parquet files, `ranges.json` and `index.sqlite` in `.cache/retrieval`), turns each typed question into a vector with the same pinned model `multilingual-e5-base` int8 (the `query: ` prefix the model card prescribes for questions, the `passage: ` prefix already used for the rows) and prints, per vectorised class, the closest rows by cosine similarity, plus the names the full-text index matches. It needs no new dependency (the optional group `retrieval` already holds `onnxruntime-gpu`, `tokenizers`, `numpy` and `pyarrow`), runs the encoder on the CPU unless asked for the GPU, writes nothing and uploads nothing. The retrieval dataset holds no Bible text, so the chat shows the descriptions, topic headings and term labels, not verses. The CPU default for the encoder and the `Could Have` priority are the Manager's choices, reported to the owner.

**Exit criteria:** AC-FR026-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-034 — Question-answering GRAG agent

**Parent:** FR-027  
**Depends on:** WI-033  
**Acceptance criteria:** AC-FR027-01

Implement FR-027 as `adr-037` (Accepted by gamug on 2026-12-24) decides, with the four stages of `adr-015-hybrid-grag-retrieval.md`: a read-only loader over the built graph shards (`graph_store`), a reader of the verse text of the owner's local Bible file `bible/rvg_2004.csv` (`bible_text`, the folder `bible/` git-ignored), the agent core (`grag_agent`: DeepSeek extracts the features, the existing `Retriever` and the names index give the seeds, a bounded traversal of the `bo:chainable true` properties, `bo:NameMatch` bridging that flags `bo:ambiguous true`, claim hydration, an evidence bundle with a size cap, and an answer prompt) and the console command `python -m bible_ontology.ask`. The DeepSeek call is an injected function, so every test runs offline on invented data. The default traversal depth 2 (`bo:suggestedMaxDepth` has no value), the evidence cap, the SQLite index under `.cache/graph` and the `Could Have` priority are the Manager's choices, reported to the owner. Each task is verified by the commands in `config.yaml` (`commands.test` and the CI gates), and one CI job installs the group `agent` and runs the scripted-model test of the Strands layer. Gate: before the dependency is added, the owner decides whether the constitution sentence "New libraries ... require a reviewed rationale and a constitution amendment when they alter these guarantees" applies; TASK-138 does not start until the owner answers. The budget counts the tokens the model reports per turn when available, else characters divided by 4 of the messages sent (a Manager choice). The question, graph facts and verse text go to DeepSeek only as `adr-037` allows; the key is never shown.

**Exit criteria:** AC-FR027-01 holds, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-035 — Graph-navigating question-answering agent

**Parent:** FR-027  
**Depends on:** WI-034  
**Acceptance criteria:** AC-FR027-02, AC-FR027-03, AC-FR027-04, AC-FR027-05, AC-FR027-06

Implement the new criteria of FR-027 as `adr-038` (Accepted by gamug on 2026-12-24) decides, following `docs/design/grag-navigator.md`: a Spanish number-word converter and a verse text normaliser with `search_text` over the in-memory `Bible`, two new `GraphStore` queries (`find_labels`, `claims_to_range`), a tool layer with a per-question session (budget, duplicate guard, ledger of verses read, data fence) and eight read-only tools, a Strands Agents loop over DeepSeek in the optional dependency group `agent`, the option `ask --agent navigator|pipeline` with `--trace`, and an evaluation script over `validation/queries.txt`. The old pipeline stays the default of `ask` until the 13-question run passes at least 10; a later Work Item switches the default and removes it. The model id is a separate `NAVIGATOR_MODEL` constant whose function-calling support is unverified, so it is checked in TASK-138 (documentation first, then one owner-approved test call with an invented prompt and a dummy tool). The question, graph facts and verse text go to DeepSeek only as `adr-037` and `adr-038` allow; the key is never shown.

The owner decided: the extension of FR-027, the group `agent`, one CI job for it, the default agent rule, the budget (14 tool calls, 120 verses, 60,000 input tokens per question), `NAVIGATOR_MODEL`, the in-memory text scan, the trace content, doctrinal neutrality and one approved real run (TASK-140). The Manager's choices, for the owner to change (each is also marked in `adr-038` or `docs/design/grag-navigator.md`): the tool names (`lookup_name`, `describe_node`, `node_passages`, `topics_for_passage`, `cross_references`, `read_verses`, `search_text`, `semantic_search`) and their number, eight; the caps: at most 4,000 characters per tool result, 30 verses per `read_verses` call, 20 `search_text` hits (snippets of 160 characters), 10 rows for `lookup_name`, 30 edges for `describe_node`, 15 passages for `node_passages`, 20 rows for `topics_for_passage`, 10 rows for `cross_references`, 5 per class for `semantic_search`; at most 6 model turns; a hard stop after 3 calls past the budget; the duplicate-call guard and the data fence with a random token; the token count source (reported usage, else characters divided by 4); model temperature 0.2; the module names `navigator_tools.py` and `navigator_strands.py`; the result size and hit count per call in the trace, which are outside the owner's "references and arguments only"; the wording that the agent "names the readings the evidence supports" and names no tradition, because the owner decided only "present texts, no verdict"; the must-reach list of the evaluation; the Spanish section labels and confidence labels of the answer, which the owner has not decided (decision 9, open); the `Could Have` priority; and that the 14 tool calls, 120 verses and 60,000 tokens, which are the owner's numbers, are enforced by `Session` and tested with a scripted model.

**Exit criteria:** AC-FR027-02 to AC-FR027-06 hold, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-036 — Gather the evidence, then think over it

**Parent:** FR-027  
**Depends on:** WI-035  
**Acceptance criteria:** AC-FR027-07, AC-FR027-08, AC-FR027-09, AC-FR027-10

Implement the thinking path of FR-027 as `adr-039` proposes, following `docs/design/grag-thinking.md`, once the owner accepts `adr-039`: no code task starts while it is Proposed. The owner's run of the `adr-038` navigator on 2026-12-24 answered 5 of the 13 questions and passed 2; 8 stopped at the turn cap, the model never thought (thinking disabled because of the `reasoning_content` round trip with tools) and the graph served as an index to verse numbers. The new path gathers the evidence in code with the eight `adr-038` functions called as plain functions (pivots from the question, text search with the testament split, a bridge from Spanish names and words to English nodes through the persons and topics of the hit verses, reverse topics per source, seed expansion, cross-references, a ranked and shared verse budget), assembles fenced fact and verse chunks, makes one DeepSeek call with thinking enabled and no tools, and checks the citations against the evidence. It adds `ask --agent thinking`, imports no Strands, needs no new dependency (the DeepSeek call is `urllib`, as in `disambiguate.deepseek`) and needs the group `retrieval` for the semantic search. The pipeline stays the default of `ask` under `adr-038` decision 4; `--agent navigator`, `navigator_strands.py` and the group `agent` stay unchanged. The evaluator parked on `feat/wi-035-evaluation` (commit `be67558`) is brought over with `--agent thinking|navigator` and the rule that a stop reason other than `answer` never passes. The question, graph facts and verse text go to DeepSeek only as `adr-037` and `adr-039` allow; the thinking text is never printed or stored; the key is never shown.

Open for the owner (`docs/design/grag-thinking.md` section 12): one extra gather round (recommended off for the first run), the thinking model (`deepseek-flash` recommended), a console-only `--show-thinking` (recommended no), a feature-call fallback (recommended no), the budgets and weights (proposals), the answer labels (`adr-038` decision 9), how WI-035 closes (decided on 2026-12-25: closed, with the owner's navigator run as the TASK-140 result), whether `adr-039` supersedes or extends `adr-038`, and the `CLAUDE.md` sentence on what goes to DeepSeek. The Designer's choices, for the owner to change: the module names `thinking_gather.py` and `thinking_answer.py`, the constant `THINKING_MODEL`, `max_tokens` 32,000, `reasoning_effort` `high`, the stop reasons `answer`, `empty`, `error`, `truncated`, `filtered` and `uncited`, the route weights, one verse of context around a text hit, and every budget number of the design file.

**Exit criteria:** AC-FR027-07 to AC-FR027-10 hold, the project's tests and CI gates pass, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-037 — The extra gather round

**Parent:** FR-027  
**Depends on:** WI-036  
**Acceptance criteria:** AC-FR027-07, AC-FR027-10

The first real run of the thinking agent on 2026-12-24 passed 3 of 13 questions after the citation checker learned the Spanish book abbreviations; all ten failures were gather misses: the evidence never held a verse the question needs. `docs/design/grag-thinking.md` section 14 finds two causes. The read budget of the gather ran out before the chosen verses of the New Testament were read (a defect of WI-036, rows 5, 10, 11 and 13), and some routes were missing (rows 3, 4, 9, 11 and 12). WI-037 fixes the read first, filters question words from the single-word pivots, then adds one deterministic round 2 (semantic search of the zero-hit windows, neighbours of the precise hits, promotion of weak candidates) with its own 60 verse slots. No model call and nothing new goes to DeepSeek. The owner decided on 2026-12-24: 60 verses, one amendment line in `adr-039`, rows 7 and 8 accepted as known misses (the model-requested round stays out), and the read fix as its own first task. Every budget number is a proposal of the design file.

**Exit criteria:** the offline replay reports the must-reach coverage of the 13 questions, the project's tests and CI gates pass, one owner-approved real run is reported, and the affected SDD artifacts, ADRs, and `adr.md` are updated.

### WI-038 — Understand the question before the gather

**Parent:** FR-027  
**Depends on:** WI-037  
**Acceptance criteria:** AC-FR027-07, AC-FR027-08, AC-FR027-09, AC-FR027-10, AC-FR027-11 (the owner decided on 2026-12-24 to keep `AC-FR027-08` for the thinking request and add `AC-FR027-11` for the understanding request, `docs/design/grag-thinking.md` section 15.10)

After WI-037 the offline re-score passes 8 of 13 questions, and rows 4, 7 and 8 remain gather misses: the code pivots only find what the question writes, so a question that names nobody (row 7) never reaches the persons it is about. The owner decided on 2026-12-24 that the gather must identify whether a question is about a person, a topic or another node of the graph, and that the model identifies it. WI-038 adds one small DeepSeek call before the gather (stage 0, `docs/design/grag-thinking.md` section 15): thinking disabled, temperature 0, `max_tokens` 800, `deepseek-flash`, sending only a fixed prompt and the question text, and returning a small JSON object (`about`, `names`, `topics`, `phrases`); the model names no Bible reference, so every verse comes from the graph or the text search. A strict validation drops bad items, and any failure falls back to today's code pivots, so the call never raises and never blocks the gather. The items become pivots of their own kinds with their own budgets and routes ("suggested by the model"), share the 120 verses of round 1 and feed round 2 through their precise hits. The upper-bound cost is about 0.0011 US dollars a question at peak. The owner decided on 2026-12-24 (section 15.12): the amendment of `adr-039` (at most two calls per question) is Accepted; the call is on by default with `--no-understanding` to turn it off; the model suggests names, topics and phrases but no references, as all evidence must come from the knowledge graph (the Manager's reading of the owner's answer); the evaluator saves the validated items in its `--out` folder, outside the repository; the answer language is not sent. Still open: the wording of `AC-FR027-08` ("exactly one request"), the owner's own edit of the `CLAUDE.md` sentence on what goes to DeepSeek, and every budget. The Designer's choices, for the owner to change: the constant `UNDERSTAND_MODEL`, the four keys and their caps (6 items of 60 characters, phrases of 4 words), the route weights (10 and 30), the budgets of section 15.5, no cache in `ask`, and the replay option `--understanding`.

The first real run with the understanding call (2026-12-24) passed 7 of 13 questions, and the offline replay with its saved items reached 11 of the 14 must-reach items, against 12 without them. The offline diagnosis is in `docs/design/grag-thinking.md` section 15.14.2. In round 1 the model pivots joined the equal share and took code slots, and row 1 lost EXO 2:10. In row 7, budget order kept the model names from reaching GEN 5:24. In row 4, TYPES#3 is lost to the fact cap with or without the items. `TASK-158` moves the model items into a model phase after round 2, with their own 20 verse slots and 6 fact slots on top of the caps (the owner's decision of 2026-12-24) and at most 6 model seeds in all (section 15.14.3). The code verses, facts and routes are then the same with and without the items. `TASK-158` also writes the node id decoded in the fact line (`TYPES#3`, not `TYPES%233`, the owner's decision of 2026-12-24). That changes the fact text of every id with `#`, so a fallback gives today's evidence except for that decoded id text. A throwaway prototype reached 13 of the 14 must-reach verse items offline (only row 8 missed), with no item lost against the gather without items; the `text` item TYPES#3 is not one of the 14. The first run of `TASK-157` is already done and does not block `TASK-158`. `TASK-157` is re-gated: a new real run needs the owner's new approval after `TASK-158`.

**Exit criteria:** the offline replay reports the must-reach coverage of the 13 questions with and without supplied understanding files, and with the model phase it loses no item the gather without items reaches; the project's tests and CI gates pass; one owner-approved real run after `TASK-158` is reported (row 4 may still fail after `TASK-158`, because TYPES#3 is not in its facts in any variant measured: open decision 3 of section 15.14.6); and the affected SDD artifacts, ADRs, and `adr.md` are updated.

**Closed on 2026-12-25 (exit result):** the offline replay reaches 13 of the 14 must-reach verse items with the model phase and loses no item the gather without items reaches. The owner-approved real runs passed 7 of 13 (before `TASK-158`) and 8 of 13 (after it); fewer than 10, so no default switch is proposed. Row 4 still misses `TYPES#3` (fact cap), row 8 misses its gather, and row 10 is a thinking miss. The remaining failures on unread citations, the fact cap and row 8 moved to WI-039, which the owner folded into WI-040 on 2026-12-25. Details in `.sdd/CHANGELOG.md` and `docs/design/grag-thinking.md` section 15.14.8.

### WI-040 — Church answering pipeline: split the question, gather per sub-question, structured answer

**Parent:** FR-027  
**Depends on:** WI-038  
**Acceptance criteria:** AC-FR027-08 (amended in TASK-161 to hold with `--no-understanding` and `--no-clarify`), AC-FR027-12 to AC-FR027-26 (written in TASK-161 before any code task; `AC-FR027-11` stays the record of WI-038 and is superseded by `AC-FR027-12` when TASK-163 is merged)

Developed in TASK-159 to TASK-177 and closed on 2026-12-26 (see below); design `docs/design/grag-church.md`, confirmed in TASK-161 (linked from `docs/design/grag-thinking.md` section 16). The owner decided on 2026-12-25, in an interactive session: the agent serves Christian people in a church who want to settle a doubt, over all the subgraphs of the graph; it interprets each question deeply, giving the literal topic and its underlying theological, moral and narrative themes (the owner's examples: the Cain question is also about sin, responsibility for our actions and murder; the Jonah question also about the consequences of not following God's advice and orders), each marked literal or underlying with the reason it was inferred; the gather runs per part and the literal topic keeps a guaranteed share; the answer gives the direct answer first, then each theme tied to its evidence, and a theme with no evidence is stated as not covered; when nothing is found the agent gives clarification; passages that support more than one reading are shown side by side, neutral, saying the evidence does not settle it; a question costs at most three DeepSeek calls (plan, thinking, clarification), recorded as the Accepted amendment of `adr-039` of 2026-12-25; the evidence will later serve sermon building, but no sermon mode, mode flag or saved evidence file is in scope. The pipeline order is the owner's: question analysis and fraction, queries and subqueries over the graph, evidence collecting, evidence filtering, model answer structuring, evidence section structuring, possible related topics, answering.

WI-039 (tune the unread-citation rule, the fact cap of question 4 and the question 8 gather) was folded into WI-040 by the owner on 2026-12-25. Its three items are tasks here: the read-only diagnosis of question 8 (`TASK-160`), the fact cap through the filtering stage (`TASK-165`, open decision 3 of `docs/design/grag-thinking.md` section 15.14.6) and the unread-citation rule, where the relaxations recorded in section 15.14.8 are replaced, as a proposal for the owner to confirm, by citation by evidence id with the genuine-violation rule kept (`TASK-166`).

The owner decided on 2026-12-25 in TASK-161, in a second interactive session (`docs/design/grag-church.md` section 17): citation by evidence id in place of the relaxations, with the genuine-violation rule kept; the plan call on `deepseek-flash` with thinking enabled, compared with thinking disabled on the same questions, `deepseek-v4-pro` only for the rows it misses; unrouted facts dropped first for the fact cap of question 4; the plan size, slots and shares as proposed (1 or 2 literal parts, at most 3 themes, 40 verses and 12 facts, at least 20 and 6 for the literal parts, a theme quota of 4 verses and 1 fact, 60,000 characters); a cost guard of 0.08 US dollars per question; the saved plan and clarification files outside the repository; the clarification only on an empty gather or a literal part not found; the theme reasons kept out of the thinking call; the precision threshold 0.5 as a review rule; the flags `--no-clarify` and `gather_replay --plan`, with `--no-understanding` kept; follow-up questions deferred to a later Work Item with its own ADR line; a route for every unreached subgraph (TASK-172 to TASK-177: tribes, parents, person and place passages, coordinates with the geocoding and the place matches, TVTMS alignments, sub-topics, ontology terms and description hits), with no new DeepSeek call and no new slot, and 26 local store queries in their own allowance outside `GATHER_MAX_CALLS` (273 calls today, 293 with the plan phase, 333 with its 40 reads, 359 local operations with the route queries); a fixed Spanish label table in code, with English for `en`; uncited parts set to `not-found` by code; the same-label seed with JHN 12:6 left to the per-part share. The owner edits the `CLAUDE.md` sentence on what goes to DeepSeek before any real run, from the wording proposed in section 13 of the design. The owner also decided on 2026-12-25 (decisions 17 to 20): the theme file is JSON by question number (`validation/themes.json`, untracked); the AI-written description text is not sent to DeepSeek, description hits are seeds only; the maintainer runs the `place-match` step locally and `place-match-ai` stays out of the agent; the index extension needs an ADR line first, written in `adr.md` as an amendment of `adr-037`, which the owner accepted on 2026-12-25. The Designer's choices are listed at the end of section 17.

**Exit criteria:** AC-FR027-08 and AC-FR027-12 to AC-FR027-26 hold; the offline replay of the 13 questions loses no must-reach item the plan-less gather reaches, with and without each subgraph route; the deep-theme report of the owner's theme file is produced; the project's tests and CI gates pass; the owner-approved real run of TASK-171 is reported; and the affected SDD artifacts, ADRs and `adr.md` are updated.

**Closed on 2026-12-26 (exit result):** the code tasks are merged (pull requests #171 to #191) and the owner closed TASK-170 and TASK-171 on 2026-12-26. The owner-approved real run passed 11 of 13 questions (questions 4 and 8 failed). The exit criterion on the deep-theme report of the owner's theme file stays open: `validation/themes.json` was not written, so theme recall, coverage and precision were not measured against it, and the comparison of the plan call with thinking on and off was not run. No default switch was decided. The record is in `CHANGELOG.md`.

