# Specification

## Functional requirements

### FR-001 — Discover and initialize the project

The project must complete the ordered Work Items in [`PLAN.md`](./PLAN.md). The hierarchy is strictly:

```text
FR-001
└── Work Items
    └── Tasks
```

FR-001 does not define the project's purpose, scope, product, stack, or architecture in advance. Those decisions are discovered through WI-001 and then applied by the remaining Work Items. FR-001 is reserved for initialization: the product requirements discovered in WI-001 are numbered from `FR-002`, and `validate_discovery.py` rejects an `FR-001` row in `docs/PRODUCT.md`.

### FR-002 — Design audit

- **EARS pattern:** Event-Driven
- **Statement:** WHEN the design audit is run, the repository shall record each discrepancy between `bible-ontology-design.md` and the `docs/research/` notes with its resolution as an accepted ADR or an amended specification.
- **Priority:** Must Have
- **Traceability:** UC-001 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR002-01

### FR-003 — Ontology classes and properties in Turtle

- **EARS pattern:** Ubiquitous
- **Statement:** The repository shall define the ontology as RDFS and OWL 2 classes and properties in Turtle files.
- **Priority:** Must Have
- **Traceability:** UC-002 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR003-01

### FR-004 — SHACL shapes

- **EARS pattern:** Ubiquitous
- **Statement:** The repository shall define SHACL shapes that constrain every ontology class, edge, and provenance field.
- **Priority:** Must Have
- **Traceability:** UC-002 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR004-01

### FR-005 — Passages as b-c-v Segments, no Bible text

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall contain no Bible text of any version and shall reference passages only by book, chapter, and verse (`b-c-v`) segments.
- **Priority:** Must Have
- **Traceability:** UC-002, UC-003, UC-005 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR005-01

### FR-006 — Pinned conversion with provenance

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a source is converted, the conversion script shall fetch the pinned source version and write Turtle nodes and arcs that each carry source, pinned version, licence, and attribution.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR006-01

### FR-007 — TIPNR content

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall hold TIPNR-derived people, groups, places, other proper nouns, family arcs, and name occurrences.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR007-01

### FR-008 — Nave's content

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall hold Nave's headings, subtopic arcs, see-also arcs, and verse-range index arcs.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR008-01

### FR-009 — OpenBible cross-references

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall hold OpenBible cross-reference arcs with 10 or more votes, storing target verse ranges as from-to bounds.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR009-01

### FR-010 — OpenBible search topics

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall hold OpenBible search topics in classes and arcs separate from Nave's topics and labelled as search-derived.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR010-01

### FR-011 — OpenBible geocoding

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall hold OpenBible geocoding places with coordinates and identification confidence.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR011-01

### FR-012 — TIPNR to Nave's name-match bridge

- **EARS pattern:** Event-Driven
- **Statement:** WHEN names in TIPNR and Nave's match, the conversion script shall write a labelled name-match arc and shall never assert identity with `owl:sameAs`.
- **Priority:** Must Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR012-01

### FR-013 — TVTMS versification alignment

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall hold the TVTMS versification alignment between numbering schemes as arcs between segments.
- **Priority:** Must Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR013-01

### FR-014 — Conversion coverage report

- **EARS pattern:** Unwanted / Error
- **Statement:** IF a source record cannot be converted, THEN the conversion script shall list it in a report with its reason and shall not drop it silently.
- **Priority:** Must Have
- **Traceability:** UC-003, UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR014-01

### FR-015 — CI shape validation

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a pull request changes Turtle files, continuous integration shall validate every changed ontology, shape, and fixture file against the SHACL shapes.
- **Priority:** Must Have
- **Traceability:** UC-002, UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR015-01

### FR-016 — Deterministic conversion

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a conversion is re-run from the same pinned source version, the script shall produce byte-identical Turtle.
- **Priority:** Must Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR016-01

### FR-017 — AI-labelled TIPNR descriptions

- **EARS pattern:** Ubiquitous
- **Statement:** The graph shall keep AI-written TIPNR descriptions in a separate property marked as AI-written so they can be removed without affecting any arc.
- **Priority:** Should Have
- **Traceability:** UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR017-01

### FR-018 — Release manifest

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a release is tagged, the repository shall include a manifest with attribution and licence records for every source, the pinned source versions, and the published dataset revision.
- **Priority:** Must Have
- **Traceability:** UC-004, UC-005 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR018-01

### FR-019 — Single command per step

- **EARS pattern:** Optional
- **Statement:** WHERE a conversion or validation step is run locally, the repository shall run it through a single documented command per step.
- **Priority:** Could Have
- **Traceability:** UC-002, UC-003 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR019-01

### FR-020 — CI publishing to Hugging Face

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a release is tagged and the whole graph validates against the shapes, continuous integration shall upload the graph content to the Hugging Face dataset repository, and the retrieval dataset of FR-025 to its own repository, using a token held only in the CI secret store.
- **Priority:** Must Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR020-01

### FR-021 — No secrets in the repository

- **EARS pattern:** Ubiquitous
- **Statement:** The repository shall contain no secret value: the Hugging Face token lives only in the ignored local `.env` file and in the CI secret store, and the repository shall provide a `.env.example` with a placeholder.
- **Priority:** Must Have
- **Traceability:** UC-003, UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR021-01

### FR-022 — AI-suggested name-match disambiguation

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a Nave's heading matches several TIPNR names, the disambiguation script shall write each model pick as a separate name-match claim marked as AI-suggested with its model, date and reason, shall keep the deterministic claims unchanged, and shall never assert identity.
- **Priority:** Should Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR022-01

### FR-023 — Matching geocoded places to TIPNR places

- **EARS pattern:** Event-Driven
- **Statement:** WHEN a geocoded place has no TIPNR place by exact tag, the place-match scripts shall write a place-match claim to each TIPNR place that has the same name, shall write each model pick among several candidates as a separate claim marked as AI-suggested with its model, date and reason, shall find candidates for the places with no same-name place from Wikidata aliases, and shall never assert identity.
- **Priority:** Should Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR023-01

### FR-024 — Size estimate of the published datasets

- **EARS pattern:** Ubiquitous
- **Statement:** The repository shall contain an estimate of the size of every dataset it publishes to Hugging Face: the ontology and triples dataset and the retrieval dataset of FR-025, with its vectors, each broken down by source or by vectorised class, and stating every assumption the estimate rests on.
- **Priority:** Must Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR024-01

### FR-025 — Retrieval dataset with vectors

- **EARS pattern:** Ubiquitous
- **Statement:** The repository shall build a retrieval dataset (published by FR-020) beside the ontology and triples dataset: the selectively vectorised graph of the hybrid GraphRAG design (dense vectors only for AI-written descriptions, topics and the ontology terms; deterministic indexes for names and passage bounds), so a consumer can run the retrieval pipeline without vectorising anything.
- **Priority:** Should Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR025-01

### FR-026 — Console chat over the retrieval dataset

- **EARS pattern:** Ubiquitous
- **Statement:** The repository shall provide a console chat that answers a question typed by the maintainer with the closest rows of the retrieval dataset of FR-025 (the AI-written descriptions, the topics and the ontology terms by vector similarity, and the names by the full-text index), reading only the local files of that dataset and storing or showing no Bible text.
- **Priority:** Could Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR026-01

### FR-027 — Question-answering GRAG agent

- **EARS pattern:** Event-Driven
- **Statement:** WHEN the maintainer types a question, the repository's console agent shall extract the features of the question with an LLM, resolve entry points in the retrieval dataset, traverse the shortcut triples annotated `bo:chainable true` to a bounded depth, bridge `bo:NameMatch` claims while flagging `bo:ambiguous true`, hydrate the claims with their backing passages, qualifiers and sources from the built graph shards, read the verse text of the passages found from a local Bible file that the repository never stores, and write a cited answer that states what is uncertain (`adr-037`). WHEN the maintainer asks the console agent to use the navigator, the agent shall instead answer by calling read-only tools over the built graph and the local Bible file in a bounded loop, cite only verses a tool returned, say what it did not find, and record a trace of its tool calls (`adr-038`). WHEN the maintainer asks the console agent to think over gathered evidence, the agent shall instead collect the graph facts and the verse text the question points to in code within a fixed budget, make one DeepSeek call with thinking enabled and no tools over that evidence, cite only verses of the evidence, say what the evidence does not contain, and record a trace of the gather without verse text (`adr-039`, Proposed). WHEN the maintainer asks the thinking agent a question, the agent shall interpret it in one plan call into its literal parts and its underlying theological, moral and narrative themes, gather the evidence per part in code over every subgraph of the graph with a guaranteed share for the literal parts, filter it, answer the literal parts first and then each theme citing evidence ids only, show the readings the evidence supports side by side, build the evidence section and the related topics in code, offer clarifying questions when nothing or no literal part is found, and make at most three DeepSeek calls per question (`adr-039`, amendment of 2026-12-25).
- **Priority:** Could Have
- **Traceability:** UC-004 in `docs/PRODUCT.md`
- **Acceptance criteria:** AC-FR027-01, AC-FR027-02, AC-FR027-03, AC-FR027-04, AC-FR027-05, AC-FR027-06, AC-FR027-07, AC-FR027-08, AC-FR027-09, AC-FR027-10, AC-FR027-11, AC-FR027-12, AC-FR027-13, AC-FR027-14, AC-FR027-15, AC-FR027-16, AC-FR027-17, AC-FR027-18, AC-FR027-19, AC-FR027-20, AC-FR027-21, AC-FR027-22, AC-FR027-23, AC-FR027-24, AC-FR027-25, AC-FR027-26

## Acceptance criteria

Each criterion uses the constitution's executable GIVEN-WHEN-THEN form. A criterion may have several scenarios under the same ID.

- **AC-FR001-01:**

  ```gherkin
  SCENARIO: Discovery package approved
    GIVEN the discovery phases are complete
    WHEN the user approves `docs/PRODUCT.md`
    THEN it contains the complete discovery package
    AND it has no unresolved decisions
    AND it records the user's approval
    AND `validate_discovery.py` passes without `--draft`
  ```

  ```gherkin
  SCENARIO: Discovery ADRs accepted
    GIVEN `docs/PRODUCT.md` is approved
    WHEN the seeded ADRs are accepted
    THEN the root `adr.md` holds the discovery ADRs
    AND each is `Accepted` with `Approved by` and `Approved on` filled from the approver and first approval date recorded in `docs/PRODUCT.md`
  ```

- **AC-FR001-02:**

  ```gherkin
  SCENARIO: Configuration built
    GIVEN an approved `docs/PRODUCT.md`
    WHEN root `config.yaml` is built
    THEN it defines every key the constitution template requires
    AND each value's source (`PRODUCT.md § <section>` or `user, YYYY-MM-DD`) is recorded in the `Configuration Decisions` table of `docs/PRODUCT.md`
    AND `validate_config.py check` passes
  ```

- **AC-FR001-03:**

  ```gherkin
  SCENARIO: Constitution rendered
    GIVEN a `config.yaml` that passes `validate_config.py check`
    WHEN `validate_config.py render` runs
    THEN `.sdd/constitution.md` has no placeholders left
  ```

  ```gherkin
  SCENARIO: SDD objects synchronized
    GIVEN a rendered `.sdd/constitution.md`
    WHEN the other canonical `.sdd/` artifacts are created
    THEN they are synchronized with `docs/PRODUCT.md`
  ```

- **AC-FR001-04:**

  ```gherkin
  SCENARIO: Project structure created
    GIVEN the approved constitution and `docs/PRODUCT.md`
    WHEN the project structure is created
    THEN the approved project structure and non-programmatic dependencies exist
    AND no product source code has been implemented
  ```

- **AC-FR001-05:**

  ```gherkin
  SCENARIO: Environment created
    GIVEN the approved project structure exists
    WHEN the selected development environment is created
    THEN its documented baseline checks pass without committed secrets
  ```

- **AC-FR001-06:**

  ```gherkin
  SCENARIO: Environment reproduced
    GIVEN a clean checkout and every documented prerequisite
    WHEN the environment initialization is run
    THEN it reproduces the documented setup
  ```

  ```gherkin
  SCENARIO: Missing prerequisite reported
    GIVEN a clean checkout missing a documented prerequisite
    WHEN the environment initialization is run
    THEN it reports an actionable error
  ```

- **AC-FR002-01:**

  ```gherkin
  SCENARIO: Design audit
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-007 is complete
    THEN wHEN the design audit is run, the repository shall record each discrepancy between `bible-ontology-design.md` and the `docs/research/` notes with its resolution as an accepted ADR or an amended specification.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR003-01:**

  ```gherkin
  SCENARIO: Ontology classes and properties in Turtle
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-008 is complete
    THEN the repository shall define the ontology as RDFS and OWL 2 classes and properties in Turtle files.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR004-01:**

  ```gherkin
  SCENARIO: SHACL shapes
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-009 is complete
    THEN the repository shall define SHACL shapes that constrain every ontology class, edge, and provenance field.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR005-01:**

  ```gherkin
  SCENARIO: Passages as b-c-v Segments, no Bible text
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-010 is complete
    THEN the graph shall contain no Bible text of any version and shall reference passages only by book, chapter, and verse (`b-c-v`) segments.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR006-01:**

  ```gherkin
  SCENARIO: Pinned conversion with provenance
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-011 is complete
    THEN wHEN a source is converted, the conversion script shall fetch the pinned source version and write Turtle nodes and arcs that each carry source, pinned version, licence, and attribution.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR007-01:**

  ```gherkin
  SCENARIO: TIPNR content
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-012 is complete
    THEN the graph shall hold TIPNR-derived people, groups, places, other proper nouns, family arcs, and name occurrences.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR008-01:**

  ```gherkin
  SCENARIO: Nave's content
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-013 is complete
    THEN the graph shall hold Nave's headings, subtopic arcs, see-also arcs, and verse-range index arcs.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR009-01:**

  ```gherkin
  SCENARIO: OpenBible cross-references
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-014 is complete
    THEN the graph shall hold OpenBible cross-reference arcs with 10 or more votes, storing target verse ranges as from-to bounds.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR010-01:**

  ```gherkin
  SCENARIO: OpenBible search topics
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-015 is complete
    THEN the graph shall hold OpenBible search topics in classes and arcs separate from Nave's topics and labelled as search-derived.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR011-01:**

  ```gherkin
  SCENARIO: OpenBible geocoding
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-016 is complete
    THEN the graph shall hold OpenBible geocoding places with coordinates and identification confidence.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR012-01:**

  ```gherkin
  SCENARIO: TIPNR to Nave's name-match bridge
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-017 is complete
    THEN wHEN names in TIPNR and Nave's match, the conversion script shall write a labelled name-match arc and shall never assert identity with `owl:sameAs`.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR013-01:**

  ```gherkin
  SCENARIO: TVTMS versification alignment
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-018 is complete
    THEN the graph shall hold the TVTMS versification alignment between numbering schemes as arcs between segments.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR014-01:**

  ```gherkin
  SCENARIO: Conversion coverage report
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-019 is complete
    THEN iF a source record cannot be converted, THEN the conversion script shall list it in a report with its reason and shall not drop it silently.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR015-01:**

  ```gherkin
  SCENARIO: CI shape validation
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-020 is complete
    THEN wHEN a pull request changes Turtle files, continuous integration shall validate every changed ontology, shape, and fixture file against the SHACL shapes.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR016-01:**

  ```gherkin
  SCENARIO: Deterministic conversion
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-021 is complete
    THEN wHEN a conversion is re-run from the same pinned source version, the script shall produce byte-identical Turtle.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR017-01:**

  ```gherkin
  SCENARIO: AI-labelled TIPNR descriptions
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-022 is complete
    THEN the graph shall keep AI-written TIPNR descriptions in a separate property marked as AI-written so they can be removed without affecting any arc.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR018-01:**

  ```gherkin
  SCENARIO: Release manifest
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-023 is complete
    THEN wHEN a release is tagged, the repository shall include a manifest with attribution and licence records for every source, the pinned source versions, and the published dataset revision.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR019-01:**

  ```gherkin
  SCENARIO: Single command per step
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-024 is complete
    THEN wHERE a conversion or validation step is run locally, the repository shall run it through a single documented command per step.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR020-01:**

  ```gherkin
  SCENARIO: CI publishing to Hugging Face
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-025 is complete
    THEN wHEN a release is tagged and the whole graph validates against the shapes, continuous integration shall upload the graph content to the Hugging Face dataset repository, and the retrieval dataset of FR-025 to its own repository, using a token held only in the CI secret store.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR021-01:**

  ```gherkin
  SCENARIO: No secrets in the repository
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-026 is complete
    THEN the repository shall contain no secret value: the Hugging Face token lives only in the ignored local `.env` file and in the CI secret store, and the repository shall provide a `.env.example` with a placeholder.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR022-01:**

  ```gherkin
  SCENARIO: AI-suggested name-match disambiguation
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-027 is complete
    THEN wHEN a Nave's heading matches several TIPNR names, the disambiguation script shall write each model pick as a separate name-match claim marked as AI-suggested with its model, date and reason, shall keep the deterministic claims unchanged, and shall never assert identity.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR023-01:**

  ```gherkin
  SCENARIO: Matching geocoded places to TIPNR places
    GIVEN the repository state this requirement applies to
    WHEN the Work Items WI-029 and WI-030 are complete
    THEN wHEN a geocoded place has no TIPNR place by exact tag, the place-match scripts shall write a place-match claim to each TIPNR place that has the same name, shall write each model pick among several candidates as a separate claim marked as AI-suggested with its model, date and reason, shall find candidates for the places with no same-name place from Wikidata aliases, and shall never assert identity.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR024-01:**

  ```gherkin
  SCENARIO: Size estimate of the published datasets
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-031 is complete
    THEN the repository shall contain an estimate of the size of every dataset it publishes to Hugging Face: the ontology and triples dataset and the retrieval dataset of FR-025, with its vectors, each broken down by source or by vectorised class, and stating every assumption the estimate rests on.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR025-01:**

  ```gherkin
  SCENARIO: Retrieval dataset with vectors
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-032 is complete
    THEN the repository shall build a retrieval dataset (published by FR-020) beside the ontology and triples dataset: the selectively vectorised graph of the hybrid GraphRAG design (dense vectors only for AI-written descriptions, topics and the ontology terms; deterministic indexes for names and passage bounds), so a consumer can run the retrieval pipeline without vectorising anything.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR026-01:**

  ```gherkin
  SCENARIO: Console chat over the retrieval dataset
    GIVEN the repository state this requirement applies to
    WHEN the Work Item WI-033 is complete
    THEN the repository shall provide a console chat that answers a question typed by the maintainer with the closest rows of the retrieval dataset of FR-025 (the AI-written descriptions, the topics and the ontology terms by vector similarity, and the names by the full-text index), reading only the local files of that dataset and storing or showing no Bible text.
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR027-01:**

  ```gherkin
  SCENARIO: Question-answering GRAG agent
    GIVEN a tiny invented graph shard folder, a tiny invented CSV in the layout of `bible/rvg_2004.csv`, a fake retriever and a fake chat function that returns canned JSON and a canned answer
    WHEN the question is asked
    THEN the agent extracts the features with the fake chat function, finds the seed nodes, follows only the properties annotated `bo:chainable true` up to the depth cap, bridges the `bo:NameMatch` claims and flags the ones with `bo:ambiguous true`, hydrates the claims with `bo:backedBy`, the qualifiers and the `bo:Source`, and reads the verse text of the passages found from the invented CSV
    AND the answer prompt holds the question, the facts and the verse text, and the printed answer carries the book-chapter-verse references and the uncertainty notes
    AND no network, no real model, no real Bible text and no key is used or printed, and the folder `bible/` is ignored by Git
    AND the result is verified by the commands in `config.yaml` (`commands.test` and the CI gates)
  ```

- **AC-FR027-02:**

  ```gherkin
  SCENARIO: The navigator answers by calling tools
    GIVEN a tiny invented graph index, a tiny invented CSV in the layout of `bible/rvg_2004.csv` and a scripted model that returns a fixed sequence of tool calls and a final text
    WHEN a question is asked with `--agent navigator`
    THEN the agent calls the tools in the scripted order, each tool returns JSON of at most 4,000 characters and a cut result says `"truncated": true`
    AND `search_text` finds a number written in digits (`144.000`, `144000`, `2300`) through its Spanish words in the masculine and feminine forms, ignoring accents and editorial brackets
    AND `topics_for_passage` returns the claims whose passage overlaps a given reference
    AND no network, no real model, no real Bible text and no key is used or printed
  ```

- **AC-FR027-03:**

  ```gherkin
  SCENARIO: Every cited reference was read by a tool
    GIVEN a scripted model whose final text cites one reference that `read_verses` returned and one that no tool returned
    WHEN the answer is printed
    THEN the reference that was read is accepted
    AND the other one is listed in the notes as cited without being read and shown on the console
  ```

- **AC-FR027-04:**

  ```gherkin
  SCENARIO: The answer says what was not found, within a budget
    GIVEN a scripted model, a tiny invented index and CSV in which one pivot of the question has no passage, and a session with a small budget
    WHEN the run ends
    THEN the final answer lists that pivot as not found
    AND a call that repeats the same tool with the same normalised arguments returns an error that tells the model to use the earlier result
    AND a call past the budget returns an error that tells the model to write the answer now, and the loop stops after three such calls
    AND the budget of 14 tool calls, 120 verses and 60,000 input tokens and the cap of 6 model turns are enforced by the session, whatever the model does
  ```

- **AC-FR027-05:**

  ```gherkin
  SCENARIO: The trace lists the tool calls and holds no verse text
    GIVEN a scripted run that read verses of an invented CSV
    WHEN the run ends with `--trace` or `--trace-file`
    THEN the trace lists the tool calls in order with their arguments and the references they returned
    AND the trace, the output and the error stream hold no verse text from the CSV, no prompt and no key
    AND the Bible text is never written to disk by the agent
  ```

- **AC-FR027-06:**

  ```gherkin
  SCENARIO: The old pipeline stays available and the Strands layer stays optional
    GIVEN the repository without the dependency group `agent`
    WHEN `ask` runs with `--agent pipeline` or without `--agent`
    THEN the pipeline of `AC-FR027-01` answers exactly as before and no Strands module is imported
    AND `--agent navigator` without the group `agent` exits with code 2 and a message that names the group
    AND the tool layer imports no Strands, so its tests run without the group
  ```

- **AC-FR027-07:**

  ```gherkin
  SCENARIO: The gather collects the evidence in code
    GIVEN a tiny invented graph index, a tiny invented CSV in the layout of `bible/rvg_2004.csv` and a fake retriever
    WHEN the gather runs on an invented question that holds a number in digits, a quoted phrase, a Spanish name and a reference
    THEN the evidence holds the verses the number, the phrase and the reference reach, the person whose name forms occur in the verses of the name is a seed marked as a likely match, and the topics and cross-references of those verses are graph facts
    AND every chunk records the routes that reached it, the same input gives the same evidence, and every budget of `docs/design/grag-thinking.md` is enforced
    AND no model, no network, no real Bible text and no key is used
  ```

- **AC-FR027-08:**

  ```gherkin
  SCENARIO: One thinking call over the evidence, with no tools
    GIVEN the evidence of an invented question and a scripted transport
    WHEN the agent asks with `--agent thinking --no-understanding`, and with `--no-clarify` once WI-040 adds the clarification call (amended in TASK-161)
    THEN exactly one request is sent, with thinking enabled, no `tools`, no temperature, the fixed system prompt, the question and the evidence inside a fence whose token was removed from the data
    AND the `reasoning_content` of the reply is not printed, not stored and not in the trace; only its size and the reported token counts are recorded
    AND an empty gather sends no request, and a reply with `finish_reason` `length`, a filter or no citation gets a stop reason other than `answer`
  ```

- **AC-FR027-09:**

  ```gherkin
  SCENARIO: Citations come from the evidence
    GIVEN a scripted answer that cites one verse of the evidence and one verse outside it
    WHEN the answer is printed
    THEN the verse of the evidence is accepted and the other one is listed in the notes as cited outside the evidence
    AND the trace and the trace file list the gather calls and the evidence references, never verse text, the prompt, the thinking text or the key
  ```

- **AC-FR027-10:**

  ```gherkin
  SCENARIO: The evaluation never passes a run without an answer
    GIVEN scripted runs of the evaluator over invented questions and an invented must-reach table
    WHEN a run ends with any stop reason other than `answer`
    THEN that question fails, whatever its citations
    AND the run file says, per must-reach verse, whether it was in the evidence and whether the answer cited it, and holds no thinking text
    AND the pipeline and `--agent navigator` behave as before
  ```

- **AC-FR027-11:**

  ```gherkin
  SCENARIO: One small call to understand the question, before the gather (the WI-038 record; superseded by `AC-FR027-12`, the plan call of WI-040 TASK-163, which replaces this call)
    GIVEN an invented question and a scripted transport
    WHEN the agent asks with `--agent thinking`
    THEN the first request holds only the fixed prompt and the question, with thinking disabled, no `tools` and no verse text, and the second request is the one of `AC-FR027-08`
    AND the reply is validated (four keys, at most six items of at most sixty characters, an item that reads as a Bible reference dropped) and its items only become extra pivots of the gather, never a verse
    AND any failure of the first request (transport, status, timeout, bad reply) gives the evidence the code pivots alone would give, and with `--no-understanding` or an empty question the first request is not sent
    AND the trace and the run files hold the status and the counts, never the prompt, the reply text or the key
  ```

- **AC-FR027-12:**

  ```gherkin
  SCENARIO: One plan call interprets the question into literal parts and underlying themes
    GIVEN an invented question and a scripted transport
    WHEN the agent asks with `--agent thinking`
    THEN the first request holds only the fixed plan prompt and the question, with `deepseek-flash`, thinking enabled, `reasoning_effort` `high`, no temperature, `max_tokens` 8,000, a JSON response format, no `tools`, no verse text, no graph fact and no answer language
    AND the reply is validated: exactly the key `parts`, each part with exactly `id`, `layer`, `text`, `kind`, `reason`, `names`, `topics` and `phrases`; 1 or 2 literal parts and at most 3 underlying themes kept in order; a part whose kind does not fit its layer, whose id is a duplicate, or an underlying part with an empty or rejected reason is dropped; an item or a `text` that is too long, holds a line break, a control character or the fence marks, or reads as a Bible reference is dropped
    AND the `reasoning_content` of the reply is not printed, not stored and not in the trace
    AND any transport, length, filter, JSON, key, type or empty failure, a reply with no literal part left, and `--no-understanding` give one literal part equal to the question with an empty kind and no theme, and the evidence the code gather alone gives
    AND a part's `text` and `reason` never reach `lookup_name`, `search_text` or `semantic_search`
  ```

- **AC-FR027-13:**

  ```gherkin
  SCENARIO: The gather runs per part and the literal parts keep a guaranteed share
    GIVEN a tiny invented graph index, a tiny invented CSV in the layout of `bible/rvg_2004.csv`, a fake retriever and a validated plan with literal parts and underlying themes
    WHEN the gather runs
    THEN the code verses, facts and routes are the same as with no plan, and one plan phase per part runs after round 2, literal parts first, each within its own budget of calls and seeds
    AND the plan phase adds at most 40 verses and 12 facts, of which the literal parts keep at least 20 verses and 6 facts when every theme has more candidates than its share, and with no theme the literal parts take all 40 verses and 12 facts
    AND a verse reachable only from a theme's topic is in the evidence with the route `suggested by the model for` followed by the theme's id, and one part never spends another part's budget
    AND the same input gives the same evidence, every cap stops, and no model, no network, no real Bible text and no key is used
    AND the seed of the search topic whose label equals a bridge person's label is built only after an offline replay of the 13 evaluation questions shows that it loses no must-reach item
  ```

- **AC-FR027-14:**

  ```gherkin
  SCENARIO: Evidence filtering is its own stage and a theme never pushes out a literal or code chunk
    GIVEN an invented gather result over the caps, with unrouted reverse-topic facts, theme chunks, literal plan-phase chunks and code chunks, and a validated plan
    WHEN the filtering stage runs
    THEN every chunk is tagged with the parts it serves, and a code chunk no part reaches is tagged as serving the whole question
    AND unrouted reverse-topic facts are dropped first, then theme chunks down to a quota of 4 verses and 1 fact per theme, then literal plan-phase chunks, then today's drop order
    AND the evidence stays under 60,000 characters, and the `filter` trace row gives per reason and per part the counts and the ids or references dropped, never text
  ```

- **AC-FR027-15:**

  ```gherkin
  SCENARIO: The answer cites evidence by id, so an unread verse cannot be cited
    GIVEN invented evidence with verse runs and fact lines, each with an id such as `V3` or `F7`, and scripted answers
    WHEN an answer is checked
    THEN each `[V..]` and `[F..]` id the answer cites is mapped by code to its references from the ledger of verses read and the fact lines
    AND an id that is not in the evidence fails the citation check
    AND a point labelled as direct text whose only support is a plain reference that is not a read verse fails (the genuine violation)
    AND any other plain reference the answer writes outside the evidence is listed in the notes as named outside the evidence and does not fail
    AND a reply with no valid evidence id while the evidence has verses gets the stop reason `uncited`
  ```

- **AC-FR027-16:**

  ```gherkin
  SCENARIO: The pipeline prompt names the answer language and the reference parser reads numbered books correctly
    GIVEN an invented book table with an unnumbered book and three numbered books of the same name, the third of one chapter
    WHEN the pipeline prompt is built for the language code `es` and the parser reads invented sentences
    THEN the prompt says "Answer in Spanish", not the code
    AND an ordinal before a numbered book reads as that numbered book, a numbered-book reading whose chapter does not exist falls back to the unnumbered book, a whole-chapter reading followed by a lower-case word is not a reference, and every reading of the existing parser tests is unchanged
  ```

- **AC-FR027-17:**

  ```gherkin
  SCENARIO: The answer gives the direct answer first, then each underlying theme, and states what is not covered
    GIVEN invented evidence tagged by part, a validated plan and scripted thinking replies
    WHEN the answer is rendered
    THEN the thinking request lists the parts with their ids, layers, kinds and texts but not their reasons, each chunk header names the parts it serves, and the request is still the one thinking call with no tools and no temperature
    AND the rendered answer has, in this order, the premise correction when there is one, the direct answer to the literal parts, one section per underlying theme in plan order marked as an underlying theme, and what the evidence does not contain
    AND a theme the evidence does not support is printed with the fixed not-covered line, never with text from memory
    AND readings the evidence supports side by side are kept, each on its own line with its ids, with the line that the evidence collected does not settle it
    AND the `COVERAGE` line is parsed and removed from the shown text, a missing or malformed entry gives `unknown` with a note, and any part, literal or underlying, whose section cites no evidence id is set to `not-found` whatever the line says
  ```

- **AC-FR027-18:**

  ```gherkin
  SCENARIO: Code builds the evidence section, never the model
    GIVEN an invented ledger, invented fact lines and a scripted answer that cites some of their ids by part
    WHEN the answer is printed
    THEN the evidence section lists, for the direct answer and then for each theme, the cited ids as their references, kinds and short routes, then the evidence the answer did not cite by part as references only
    AND a cited verse run that has a TVTMS alignment carries the note of its numbering in other Bibles, which is in no request
    AND the verse text appears only on the console, and the trace file and the run file hold the same structure without verse text
  ```

- **AC-FR027-19:**

  ```gherkin
  SCENARIO: Code offers related topics from the graph
    GIVEN an invented index with topic seeds that have a parent, sub-topics (a `parentTopic` claim pointing to them) and `seeAlso` neighbours, a person seed with family edges, parents and a tribe, and cited verses with cross-references
    WHEN the answer is printed
    THEN at most 8 related topics are listed in the order of the design, each with its kind and English label, and the user-voted search topics are marked as such
    AND a node whose facts the answer already cites is left out, no model writes them, and the store queries they need are capped and counted in the trace
  ```

- **AC-FR027-20:**

  ```gherkin
  SCENARIO: A clarification call helps the user focus the next question only when nothing or no literal part is found
    GIVEN scripted transports and invented evidence
    WHEN the gather is empty, or the coverage marks a literal part `not-found`
    THEN one clarification request is sent with `deepseek-flash`, thinking disabled, temperature 0, `max_tokens` 600 and a JSON response format, holding only the fixed clarification prompt, the question, the part texts with their layer, kind and coverage, the answer-language name and at most 12 graph topic labels with their kinds
    AND with an empty gather no thinking request is sent
    AND the reply is validated (exactly the key `clarifications`, at most 4 items with exactly `question` and `focus`), a `focus` that is not a given label is emptied, and an item that reads as a Bible reference or holds the fence marks is dropped
    AND an uncovered theme, a part marked `unknown`, a thinking error or `--no-clarify` sends no clarification request
    AND any failure, an invalid reply, `--no-clarify` or the cost guard gives the code-built list from the same labels, which never raises and never blocks the answer
  ```

- **AC-FR027-21:**

  ```gherkin
  SCENARIO: A question never costs more than three DeepSeek calls
    GIVEN scripted transports that count requests, and invented questions for every path: a plan failure, an empty gather, a literal part not found, every part covered, `--no-understanding` and `--no-clarify`
    WHEN each question is asked with `--agent thinking`
    THEN at most three requests are sent per question, at most one plan, one thinking and one clarification request, in that order
    AND no subgraph route, filtering step, evidence section or related-topics step sends a request
    AND the console warning names the three calls and when the third one runs
  ```

- **AC-FR027-22:**

  ```gherkin
  SCENARIO: A cost guard stops a run-away request
    GIVEN a scripted request whose worst-case cost, with the reported usage of the calls already made, would take the question past 0.08 US dollars
    WHEN the agent is about to send it
    THEN the request is not sent
    AND a blocked plan call falls back to the code gather, a blocked thinking call stops with a note and the stop reason `error`, and a blocked clarification call gives the code-built list
  ```

- **AC-FR027-23:**

  ```gherkin
  SCENARIO: The answer labels come from one fixed table in code
    GIVEN scripted replies that write their own headings and coverage values
    WHEN the answer is printed in Spanish and in English
    THEN every heading, the underlying-theme mark, the coverage values, the not-covered line, the readings line, the evidence section, the related topics, the clarification heading and the confidence labels come from the fixed table of `answer_labels.py`, Spanish by default and English for `en`
    AND no label the model writes changes what is printed
  ```

- **AC-FR027-24:**

  ```gherkin
  SCENARIO: Each call sends only what the amendment of `adr-039` of 2026-12-25 lists, and the trace holds no text
    GIVEN scripted transports that record every request, and a run with `--trace` and `--trace-file`
    WHEN a question goes through the plan, thinking and clarification calls
    THEN the plan request holds only the fixed prompt and the question; the thinking request only the fixed prompt, the question, the part texts, layers and kinds, the answer-language name, the fence token and the fenced graph facts and verse text; the clarification request only what `AC-FR027-12` and `AC-FR027-20` list
    AND no request holds a theme reason, a tool schema, an IRI outside the fence, an AI-written description text, anything else from the repository or the key
    AND the trace and the run files hold the status, counts, layers, kinds, ids and references of each stage, the part texts and reasons only in the console trace cut to 80 characters and in the evaluator's saved files outside the repository, and never a prompt, a raw reply, the thinking text, verse text or the key
  ```

- **AC-FR027-25:**

  ```gherkin
  SCENARIO: The gather reaches every subgraph the audit found unreached
    GIVEN a tiny invented index and invented shards with tribes, parent edges, name forms with occurrences, TIPNR and geocoded locations with coordinates, place matches, TVTMS alignments, sub-topics, ontology terms and AI-written descriptions, and a validated plan
    WHEN the plan phase runs for parts of each kind
    THEN a person or group part gets its tribe or members, a person part its parents read as the reverse of `parentOf`, a person, place or group part its passages through its name forms, a place part its coordinates (the TIPNR location, else the geocoded locations of the same TIPNR tag, else a place match marked as a match by the same name), a passage part its numbering in other Bibles, and a topic, event or theme part its sub-topics read as the reverse of `parentTopic`
    AND an ontology-term hit turns on the route it names and is never evidence, and an AI-written description hit seeds the node it describes without its text
    AND the local index keeps the coordinates and the description links and never the description text, and with no place-match claim in the index that step is skipped with a trace note
    AND each route runs only for its part kinds, within its query cap and at most 2 facts per route per part, fills only the share of the part that ran it, and carries its route text, so a theme's route never takes a literal slot, the fallback plan runs no route and no route sends a request
    AND a unit test shows that the 27th route store query of a question is refused (the route allowance of 26 cannot be exceeded, counted like the bridge's `left` counter, with a trace note), and a unit test shows how the fixed budget is shared across parts and routes, the literal parts keeping their guaranteed share of 20 verses and 6 facts when routes add candidates
    AND with an `ok` plan the gather makes at most 293 `Session` calls (the reads of round 1 and round 2 included), 40 plan-phase reads and 26 route store queries, and no network, no real model, no real Bible text and no key is used
  ```

- **AC-FR027-26:**

  ```gherkin
  SCENARIO: The evaluator measures deep-theme coverage apart from the pass rule
    GIVEN an invented theme file of the agreed format, keyed by question number with themes and their items, invented runs and an invented must-reach table
    WHEN the evaluator reports
    THEN the pass rule (the must-reach items, the stop reason `answer`, no failing citation) is unchanged
    AND a separate deep-theme report gives per question and in total the theme recall, the theme evidence coverage (in the evidence, and cited in a theme section), the literal safety (every must-reach item the plan-less gather reaches is still in the evidence) and the stated gaps
    AND the precision of the model's themes is reported, and under 0.5 it is flagged for review, never as a failure of the pass rule
    AND the validated plans and clarification items are saved to `plan/<number>.json` and `clarify/<number>.json` in the `--out` folder outside the repository, and no question, theme or item text is in the repository, its tests or its fixtures
  ```

## Traceability

- FR-001 contains WI-001 through WI-006.
- FR-002 contains WI-007.
- FR-003 contains WI-008.
- FR-004 contains WI-009.
- FR-005 contains WI-010.
- FR-006 contains WI-011.
- FR-007 contains WI-012.
- FR-008 contains WI-013.
- FR-009 contains WI-014.
- FR-010 contains WI-015.
- FR-011 contains WI-016.
- FR-012 contains WI-017.
- FR-013 contains WI-018.
- FR-014 contains WI-019 and WI-028.
- FR-015 contains WI-020.
- FR-016 contains WI-021.
- FR-017 contains WI-022.
- FR-018 contains WI-023.
- FR-019 contains WI-024.
- FR-020 contains WI-025.
- FR-021 contains WI-026.
- FR-022 contains WI-027.
- FR-023 contains WI-029 and WI-030.
- FR-024 contains WI-031.
- FR-025 contains WI-032.
- FR-026 contains WI-033.
- FR-027 contains WI-034 through WI-038 and WI-040 (WI-039 was folded into WI-040 on 2026-12-25).
- WI-001 through WI-006 implement `AC-FR001-01` through `AC-FR001-06`, respectively.
- Each product Work Item implements the `-01` criterion of its parent FR; the product requirements trace to the use cases of `docs/PRODUCT.md`.
- Each WI contains its own implementation tasks in [`TASKS.md`](./TASKS.md).
- Every task must identify exactly one parent WI.
- Every task must reference the acceptance-criteria ID it implements.
- No task may exist without a WI, and no WI may exist without FR-001.
