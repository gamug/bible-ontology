# Technical Discovery Specification Package

## Application: Bible Ontology and Knowledge Graph (Turtle)

- **Project Name**: bible-ontology
- **Document Version**: `1.0.0`
- **Author**: gamug (repository owner), drafted with Claude Code

---

## 1. Executive Summary & Vision

- **Problem Statement**: No ready-made Bible ontology is both human-curated and complete. Human-made open datasets exist (STEPBible TIPNR and TVTMS, Nave's Topical Bible, OpenBible.info) but they are heterogeneous files with no shared schema, so people and applications cannot traverse characters, places, topics, and verse links together or know where each fact comes from.
- **Vision**: A public, open Bible knowledge graph in Turtle, split across two homes. This GitHub repository holds the design: an OWL 2 ontology, the SHACL shapes that enforce coherence, the conversion and publishing scripts, small test fixtures, and the release manifests and coverage reports. The graph content itself, every node and arc derived from the accepted sources with full provenance, is large and lives in the owner's Hugging Face dataset repository. The graph never contains Bible text. It points to passages only by book-chapter-verse, so it works with any Bible version. The Evangeliza app is one consumer; anyone studying the Bible may use it.
- **Success Metrics**: (1) the ontology, the shapes, the fixtures, and every published graph file pass all SHACL shapes (`FR-004`, `FR-015`); (2) every arc carries source, pinned source version, licence, and attribution (`FR-006`); (3) per-source row counts reconcile with the `docs/research/` notes and every dropped or unresolved record is listed in a report, none silently (`FR-014`); (4) re-running a conversion from the pinned sources yields byte-identical Turtle (`FR-016`).
- **Personas**: Ontology Maintainer (owner): designs the ontology, runs the conversions, reviews and approves content. Evangeliza index-builder (system consumer): reads the graph content published to the Hugging Face dataset to build the app's database. Bible student or researcher (any person): reads or queries the open graph for biblical facts. Reviewer or future contributor: audits coherence or adds sources later.

---

## 2. Use Case Specifications

### Use Case `UC-001`: Audit the design

- **Primary Actor**: Ontology Maintainer
- **Secondary Actors**: Reviewer
- **Brief Description**: The maintainer audits `bible-ontology-design.md` against the five notes in `docs/research/` and records every discrepancy with a resolution before any ontology is written.
- **Preconditions**: `bible-ontology-design.md` and `docs/research/` are in the repository; the SDD objects exist.
- **Triggers**: The audit Work Item is started.

#### Basic Flow (Happy Path)
1. The maintainer compares each class, edge, count, bridge, and guardrail in the design with the evidence in the matching `docs/research/` note.
2. The maintainer lists each discrepancy, gap, or contradiction.
3. The maintainer resolves each one with an accepted ADR or an amended specification.
4. The reviewer confirms that no unresolved item remains.

#### Exception Flow `UC-001-EX1`: Source evidence missing
1. At step 1, if the notes do not support a claim in the design, the maintainer marks it unverified.
2. The item stays open and blocks the ontology work that depends on it.

#### Postconditions
- **Success**: Every design claim is confirmed, corrected, or removed, and traceable to an ADR or specification change.
- **Failure**: Open items remain listed and block dependent Work Items (`UC-001-EX1`).

### Use Case `UC-002`: Define and validate the ontology

- **Primary Actor**: Ontology Maintainer
- **Secondary Actors**: Reviewer
- **Brief Description**: The maintainer authors the OWL 2 classes and properties and the SHACL shapes in Turtle and validates them.
- **Preconditions**: The audit has produced accepted ADRs for the modelling decisions.
- **Triggers**: The ontology Work Item is started or an ontology change is proposed.

#### Basic Flow (Happy Path)
1. The maintainer writes or changes classes and properties in Turtle.
2. The maintainer writes or changes the SHACL shapes that constrain them.
3. The validation script checks that the ontology parses and is consistent and that the shapes parse.
4. The maintainer reviews the change and merges it through a pull request.

#### Exception Flow `UC-002-EX1`: Ontology or shape invalid
1. At step 3, if a file does not parse or the shapes contradict the ontology, the script reports the file and the violation.
2. The change is not merged until it is fixed.

#### Postconditions
- **Success**: The ontology and its shapes validate and are merged.
- **Failure**: The invalid change stays out of the integration branch (`UC-002-EX1`).

### Use Case `UC-003`: Convert a source into graph content

- **Primary Actor**: Ontology Maintainer
- **Secondary Actors**: Upstream source datasets
- **Brief Description**: A conversion script fetches a pinned version of a source (TIPNR, Nave's, or an OpenBible dataset), emits Turtle nodes and arcs with provenance, and validates them against the shapes.
- **Preconditions**: The ontology and shapes for that source are merged; the source version is pinned.
- **Triggers**: The maintainer runs the conversion for one source.

#### Basic Flow (Happy Path)
1. The script downloads the pinned source version; raw files are not committed.
2. The script parses and cleans the source records.
3. The script writes Turtle nodes and arcs with source, version, licence, and attribution.
4. The script validates the output against the shapes and writes a coverage report.
5. The maintainer reviews the report; the report is committed to this repository through a pull request and the Turtle is kept for publishing to the Hugging Face dataset repository (`UC-004`).

#### Exception Flow `UC-003-EX1`: Record cannot be converted
1. At step 2, if a record is unparseable or an unresolved reference remains, the script lists it in the report with its reason.
2. The record is not silently dropped and not guessed.

#### Exception Flow `UC-003-EX2`: Source version unavailable
1. At step 1, if the pinned version cannot be fetched, the script stops without writing output.

#### Postconditions
- **Success**: Validated Turtle for the source is ready to publish, with a committed coverage report.
- **Failure**: No Turtle is written (`UC-003-EX2`) or the unconverted records are listed (`UC-003-EX1`).

### Use Case `UC-004`: Bridge sources and publish a release

- **Primary Actor**: Ontology Maintainer
- **Secondary Actors**: Evangeliza index-builder
- **Brief Description**: The maintainer links entities across sources (TIPNR to geocoding by identifier, TIPNR to Nave's by labelled name matching, TVTMS versification alignment), then tags a release: CI publishes the graph content to the Hugging Face dataset repository and a manifest committed here pins the published revision, attribution, and source versions.
- **Preconditions**: The source slices to be bridged are valid; the CI publishing secret is configured.
- **Triggers**: Bridges are requested or a release is prepared.

#### Basic Flow (Happy Path)
1. The script generates the bridge arcs, each labelled with how it was derived.
2. The script validates the whole graph against the shapes.
3. The maintainer updates the attribution and provenance metadata and the release manifest.
4. The maintainer tags the release on the integration branch.
5. CI uploads the graph content to the Hugging Face dataset repository with the secret token and records the published revision in the manifest.

#### Exception Flow `UC-004-EX1`: Ambiguous match
1. At step 1, if a name matches more than one entity, one name-match arc is written for each candidate and marked ambiguous, and the case is listed for review (ADR 012 and ADR 023 in `adr.md`).

#### Exception Flow `UC-004-EX2`: Publish fails or validation fails
1. At step 2 or 5, if the graph is invalid or the upload fails, nothing is published and the manifest is not updated.

#### Postconditions
- **Success**: A tagged release, a published dataset revision, and a manifest that pins it with attribution and source versions.
- **Failure**: No release is published while the graph is invalid (`UC-004-EX1`, `UC-004-EX2`).

### Use Case `UC-005`: Use the graph

- **Primary Actor**: Bible student or researcher
- **Secondary Actors**: Evangeliza index-builder
- **Brief Description**: A person or a system reads the released Turtle to find who or what an entity is, how it relates to others, and which passages it is tied to.
- **Preconditions**: A release is published: the ontology in this repository and the graph content in the Hugging Face dataset repository.
- **Triggers**: The consumer clones this repository for the ontology and downloads the dataset revision named in the release manifest.

#### Basic Flow (Happy Path)
1. The consumer loads the Turtle files with any RDF tool.
2. The consumer follows arcs between entities, topics, and passage references.
3. The consumer reads each arc's source label and backing `b-c-v` references.
4. The consumer renders passage text from its own Bible version.

#### Postconditions
- **Success**: The consumer finds entities, links, sources, and passage references without any Bible text being supplied by the graph.
- **Failure**: None; the graph is read-only for consumers.

---

## 3. Functional Requirements & User Stories

### Functional Requirements (EARS Syntax)

| Requirement ID | EARS Pattern | Statement | MoSCoW Priority | Traceability |
| :--- | :--- | :--- | :--- | :--- |
| `FR-002` | Event-Driven | WHEN the design audit is run, the repository shall record each discrepancy between `bible-ontology-design.md` and the `docs/research/` notes with its resolution as an accepted ADR or an amended specification. | Must Have | `UC-001` |
| `FR-003` | Ubiquitous | The repository shall define the ontology as RDFS and OWL 2 classes and properties in Turtle files. | Must Have | `UC-002` |
| `FR-004` | Ubiquitous | The repository shall define SHACL shapes that constrain every ontology class, edge, and provenance field. | Must Have | `UC-002` |
| `FR-005` | Ubiquitous | The graph shall contain no Bible text of any version and shall reference passages only by book, chapter, and verse (`b-c-v`) segments. | Must Have | `UC-002`, `UC-003`, `UC-005` |
| `FR-006` | Event-Driven | WHEN a source is converted, the conversion script shall fetch the pinned source version and write Turtle nodes and arcs that each carry source, pinned version, licence, and attribution. | Must Have | `UC-003` |
| `FR-007` | Ubiquitous | The graph shall hold TIPNR-derived people, groups, places, other proper nouns, family arcs, and name occurrences. | Must Have | `UC-003` |
| `FR-008` | Ubiquitous | The graph shall hold Nave's headings, subtopic arcs, see-also arcs, and verse-range index arcs. | Must Have | `UC-003` |
| `FR-009` | Ubiquitous | The graph shall hold OpenBible cross-reference arcs with 10 or more votes, storing target verse ranges as from-to bounds. | Must Have | `UC-003` |
| `FR-010` | Ubiquitous | The graph shall hold OpenBible search topics in classes and arcs separate from Nave's topics and labelled as search-derived. | Must Have | `UC-003` |
| `FR-011` | Ubiquitous | The graph shall hold OpenBible geocoding places with coordinates and identification confidence. | Must Have | `UC-003` |
| `FR-012` | Event-Driven | WHEN names in TIPNR and Nave's match, the conversion script shall write a labelled name-match arc and shall never assert identity with `owl:sameAs`. | Must Have | `UC-004` |
| `FR-013` | Ubiquitous | The graph shall hold the TVTMS versification alignment between numbering schemes as arcs between segments. | Must Have | `UC-004` |
| `FR-014` | Unwanted / Error | IF a source record cannot be converted, THEN the conversion script shall list it in a report with its reason and shall not drop it silently. | Must Have | `UC-003`, `UC-004` |
| `FR-015` | Event-Driven | WHEN a pull request changes Turtle files, continuous integration shall validate every changed ontology, shape, and fixture file against the SHACL shapes. | Must Have | `UC-002`, `UC-003` |
| `FR-016` | Event-Driven | WHEN a conversion is re-run from the same pinned source version, the script shall produce byte-identical Turtle. | Must Have | `UC-003` |
| `FR-017` | Ubiquitous | The graph shall keep AI-written TIPNR descriptions in a separate property marked as AI-written so they can be removed without affecting any arc. | Should Have | `UC-003` |
| `FR-018` | Event-Driven | WHEN a release is tagged, the repository shall include a manifest with attribution and licence records for every source, the pinned source versions, and the published dataset revision. | Must Have | `UC-004`, `UC-005` |
| `FR-019` | Optional | WHERE a conversion or validation step is run locally, the repository shall run it through a single documented command per step. | Could Have | `UC-002`, `UC-003` |
| `FR-020` | Event-Driven | WHEN a release is tagged and the whole graph validates against the shapes, continuous integration shall upload the graph content to the Hugging Face dataset repository using a token held only in the CI secret store. | Must Have | `UC-004` |
| `FR-021` | Ubiquitous | The repository shall contain no secret value: the Hugging Face token lives only in the ignored local `.env` file and in the CI secret store, and the repository shall provide a `.env.example` with a placeholder. | Must Have | `UC-003`, `UC-004` |

- **MVP Won't Have**: Graph content committed to this GitHub repository (it is published to Hugging Face); Spanish translation of labels; Bible text of any version; the Adventist selection lens and any layer derived from third-party commentary sources (for example the SDA Bible Commentary or Ellen G. White compilations), which are future releases.

### User Story `US-001`: Audit before building

- **Card**: As the ontology maintainer, I want every claim of the design document checked against its source evidence, so that the ontology is built on a coherent specification.
- **Priority**: Must Have
- **Traceability**: `FR-002`, `UC-001`

#### Acceptance Criteria (Given-When-Then)
```gherkin
SCENARIO: A design claim contradicts the evidence
  GIVEN a class, edge, or count in the design document that the notes do not support
  WHEN the audit reviews it
  THEN the discrepancy is recorded with a resolution as an accepted ADR or an amended specification
  AND no ontology work that depends on it starts before it is resolved.
```

### User Story `US-002`: Coherence enforced mechanically

- **Card**: As the ontology maintainer, I want every pull request validated against the SHACL shapes, so that incoherent nodes or arcs never reach the integration branch.
- **Priority**: Must Have
- **Traceability**: `FR-004`, `FR-015`, `UC-002`

#### Acceptance Criteria (Given-When-Then)
```gherkin
SCENARIO: An arc violates a shape
  GIVEN a pull request adds an arc whose source or target class the shapes forbid
  WHEN continuous integration validates the Turtle files
  THEN the check fails and names the file and the violated shape.
```

### User Story `US-003`: Provenance on every arc

- **Card**: As a Bible student, I want to see where every link in the graph comes from, so that I can judge it and cite it.
- **Priority**: Must Have
- **Traceability**: `FR-006`, `FR-018`, `UC-005`

#### Acceptance Criteria (Given-When-Then)
```gherkin
SCENARIO: Reading an arc's origin
  GIVEN a converted arc in the graph
  WHEN a consumer reads it
  THEN it shows its source, pinned source version, licence, and attribution
  AND its backing passages as `b-c-v` references.
```

### User Story `US-004`: Version-agnostic passages

- **Card**: As a consumer of the graph, I want passage references without any Bible text, so that I can use my own Bible version.
- **Priority**: Must Have
- **Traceability**: `FR-005`, `FR-013`, `UC-005`

#### Acceptance Criteria (Given-When-Then)
```gherkin
SCENARIO: No Bible text in the graph
  GIVEN the committed Turtle files
  WHEN the shapes are validated
  THEN no node carries verse text
  AND every passage is a book, chapter, verse segment aligned through the versification arcs.
```

### User Story `US-005`: Nothing silently lost

- **Card**: As the ontology maintainer, I want a report of every source record that could not be converted, so that I can resolve it instead of losing it.
- **Priority**: Must Have
- **Traceability**: `FR-014`, `FR-016`, `UC-003`

#### Acceptance Criteria (Given-When-Then)
```gherkin
SCENARIO: Unparseable reference
  GIVEN a source record whose verse reference cannot be parsed
  WHEN the conversion runs
  THEN the record is listed in the coverage report with its reason
  AND the same run repeated on the same pinned source yields identical output.
```

---

## 4. Technology Stack Selection & MCDM Matrix

### Multi-Criteria Decision-Making (MCDM) Evaluation

Evaluating the toolchain for conversion scripts and Turtle/SHACL validation. Scores are 1 (poor) to 5 (strong), proposed by the agent and accepted by the owner on 2026-12-21.

| Evaluation Criteria | Weight (1-5) | Option A: Python 3.12 + uv + rdflib + pySHACL | Option B: Apache Jena CLI (Java) + Python | Option C: Python + owlready2 + custom checks |
| :--- | :---: | :---: | :---: | :---: |
| **SHACL standard conformance** | 5 | 4 | 5 | 2 |
| **Turtle I/O at graph scale** | 4 | 3 | 5 | 3 |
| **Fit with the template tooling (Python, uv)** | 4 | 5 | 3 | 4 |
| **Reproducible on Windows and CI** | 4 | 5 | 3 | 4 |
| **AI Coding Proficiency (LLM Support)** | 3 | 5 | 4 | 3 |
| **Weighted Score Total** | -- | **87 / 100** | **81 / 100** | **63 / 100** |

**Decision**: Selected **Python 3.12 with uv, rdflib, and pySHACL**, with pytest and ruff. It fits the template tooling and runs the same on Windows and CI. Its weaker graph-scale performance is a recorded risk (`RSK-001`).

---

## 5. Architecture Decision Records (ADRs)

### `adr-001`: Use Python 3.12 with uv in a host-only environment

- **Context**: The repository needs conversion and validation scripts that run on the owner's Windows host and in GitHub Actions, and the template's own validators already need Python and `uv`.
- **Decision Drivers**:
  - **Business goal**: minimal setup for an open repository that others can clone and run
  - **Technical constraint**: the template validators require Python 3.10+ and `uv`
  - **Quality attribute**: reproducible environments from a lockfile
- **Considered Options**:
  1. Python 3.12 with `uv` and a lockfile, no container
  2. Python in a devcontainer
  3. Python with `pip` and `venv`
- **Decision**: Python 3.12 with `uv` and a committed lockfile, run directly on the host and in CI, with no container.
- **Consequences (Positive)**: One tool for runtime, dependencies, and commands; no Docker dependency on Windows.
- **Consequences (Trade-offs)**: Host differences are not isolated by a container.
- **Mitigation**: The lockfile pins dependencies and CI runs the same commands on Linux.
- **Rejected Options**: Devcontainer adds Docker as a prerequisite for a Python-only tool; `pip` and `venv` give no lockfile by default.
- **Traceability**: `FR-016`, `FR-019`, `UC-003`
- **External Docs**: https://docs.astral.sh/uv/

### `adr-002`: Use rdflib and pySHACL for Turtle I/O and validation

- **Context**: The ontology uses RDFS/OWL 2 and SHACL, and the graph content is large (tens of thousands of arcs).
- **Decision Drivers**:
  - **Business goal**: coherence enforced mechanically, not by review alone
  - **Technical constraint**: SHACL shapes must validate the committed Turtle
  - **Quality attribute**: standard-conformant validation
- **Considered Options**:
  1. `rdflib` with `pySHACL`
  2. Apache Jena CLI with Python
  3. `owlready2` with custom checks
- **Decision**: `rdflib` for Turtle I/O and `pySHACL` for validation, scored 87 of 100 against 81 and 63 in the matrix.
- **Consequences (Positive)**: Pure Python, standard SHACL, same toolchain as the scripts.
- **Consequences (Trade-offs)**: Slower than Jena at graph scale.
- **Mitigation**: Measure validation time on the largest slice early (`RSK-001`) and revisit this ADR if it exceeds the budget.
- **Rejected Options**: Jena has the strongest SHACL and scale but needs a Java runtime; `owlready2` lacks SHACL.
- **Traceability**: `FR-003`, `FR-004`, `FR-015`, `UC-002`
- **External Docs**: https://rdflib.readthedocs.io/ and https://github.com/RDFLib/pySHACL

### `adr-003`: The graph references passages only by book, chapter, and verse

- **Context**: The repository is open and must serve any Bible version, and the sources use English or KJV-aligned numbering while consumers may use others.
- **Decision Drivers**:
  - **Business goal**: version-agnostic open knowledge graph
  - **Technical constraint**: source datasets carry verse text only in some cases and under varied licences
  - **Quality attribute**: licensing safety and neutrality
- **Considered Options**:
  1. Passage references only, with TVTMS alignment as graph content
  2. Embed verse text of one version
  3. Normalise all references to one Spanish numbering
- **Decision**: Store only `b-c-v` segment references (ranges as from-to bounds) with TVTMS alignment arcs, and never Bible text.
- **Consequences (Positive)**: Version-agnostic, no Bible-text licence exposure, smaller files.
- **Consequences (Trade-offs)**: Consumers must supply passage text and apply the alignment.
- **Mitigation**: TVTMS alignment ships as graph content; testing against a consumer's Bible files stays the consumer's gate.
- **Rejected Options**: Embedding text adds licence and size problems; a Spanish normalisation is lossy and needs files this repository does not hold.
- **Traceability**: `FR-005`, `FR-013`, `UC-005`
- **External Docs**: `bible-ontology-design.md` section 4.2 and `docs/research/stepbible-data.md`

### `adr-004`: Conversion scripts live here and raw sources are fetched at pinned versions

- **Context**: Graph content must be reproducible from the accepted sources, TIPNR's header forbids reposting its raw file, and the owner expanded the repository scope to include Python processing scripts.
- **Decision Drivers**:
  - **Business goal**: auditable, reproducible content
  - **Technical constraint**: no raw third-party files in Git
  - **Quality attribute**: byte-identical rebuilds
- **Considered Options**:
  1. Scripts in this repository fetch pinned sources and emit derived Turtle, published per `adr-006`
  2. Scripts outside the repository, output committed
  3. Hand-authored content
- **Decision**: Scripts live in this repository, fetch pinned source versions, and emit derived Turtle with a coverage report; raw source files are never committed anywhere.
- **Consequences (Positive)**: Content is reproducible and reviewable in one place.
- **Consequences (Trade-offs)**: Rebuilds depend on the upstream pinned versions staying available.
- **Mitigation**: Pin commits or file hashes and fail without output when a pin is unavailable (`UC-003-EX2`).
- **Rejected Options**: External scripts split the evidence from the content; hand authoring cannot scale to tens of thousands of arcs.
- **Traceability**: `FR-006`, `FR-014`, `FR-016`, `UC-003`
- **External Docs**: `docs/research/README.md` section 4

### `adr-005`: Scripts under MIT, ontology and graph content under CC BY 4.0

- **Context**: The repository is public. The graph is derived from sources declared CC BY 4.0 or CC BY, and the owner accepted their declared licences (Decision 8 in `docs/research/README.md`).
- **Decision Drivers**:
  - **Business goal**: open and reusable knowledge
  - **Technical constraint**: attribution duties of the sources
  - **Quality attribute**: licence clarity per artifact type
- **Considered Options**:
  1. MIT for scripts, CC BY 4.0 for ontology and data
  2. MIT for everything
  3. CC BY 4.0 for everything
- **Decision**: MIT for scripts and CC BY 4.0 for the ontology and graph content, with required attributions in the release records (`FR-018`).
- **Consequences (Positive)**: Matches the sources' licences and keeps code reusable.
- **Consequences (Trade-offs)**: Two licences in one repository; some source licences are unverified accepted risks (TIPNR has no LICENSE file, Nave's 1896 text is believed public domain).
- **Mitigation**: Record the accepted risks in the `meta` records and revisit them before any commercial use.
- **Rejected Options**: MIT for data does not carry the attribution duties; CC BY for code is unusual for software.
- **Traceability**: `FR-018`, `UC-004`, `UC-005`
- **External Docs**: `docs/research/README.md` section 2, decision 8

### `adr-006`: Graph content lives in a Hugging Face dataset repository, published from CI

- **Context**: The graph content is large (tens of thousands of arcs across five sources) and the owner decided it should not live in the GitHub repository. The owner keeps a Hugging Face account and a token in an ignored local `.env` file, and chose to publish from continuous integration with a repository secret.
- **Decision Drivers**:
  - **Business goal**: an open graph that anyone can download without bloating the design repository
  - **Technical constraint**: the token must never reach Git, and a public repository's pull requests from forks never receive secrets
  - **Quality attribute**: reproducible, pinned releases
- **Considered Options**:
  1. A Hugging Face dataset repository for graph content, with the ontology, shapes, scripts, fixtures, reports, and manifests on GitHub
  2. All content in the GitHub repository
  3. Git LFS in the GitHub repository
- **Decision**: Graph content is published to a Hugging Face dataset repository (id to be defined by the owner when the release Work Item starts); the ontology, shapes, scripts, small invented fixtures, coverage reports, and release manifests stay on GitHub. CI publishes with a token from the repository secret store, only for a tagged release on the integration branch after the whole graph validates; the manifest pins the published dataset revision.
- **Consequences (Positive)**: A small design repository, a dataset home that fits large data, and a pinned revision per release.
- **Consequences (Trade-offs)**: Two homes to keep consistent, a dependency on Hugging Face availability, and a write token stored as a CI secret.
- **Mitigation**: Use a token limited to the one dataset repository and restricted to write for that repository, keep it out of the repository (`FR-021`), run `gitleaks` in hooks and CI, publish only from tagged releases, never expose the secret to pull requests from forks, and pin the dataset revision in the manifest.
- **Rejected Options**: Keeping all content on GitHub conflicts with the owner's decision on size; Git LFS keeps large data in the design repository and adds quota limits.
- **Traceability**: `FR-018`, `FR-020`, `FR-021`, `UC-004`, `UC-005`
- **External Docs**: https://huggingface.co/docs/hub/datasets

---

## 6. Development Environment Setup

- **Target platforms**: Windows 11 (owner's host) and Linux (GitHub Actions); macOS is not tested.
- **Source hosting**: GitHub, public repository `gamug/bible-ontology`; remote `origin` is configured and the owner has `gh` enabled.
- **Runtimes and version managers**: Python 3.12 managed by `uv`, with a committed `uv.lock` and the version pinned in `.python-version`.
- **Environment isolation**: host-only with `uv`; no container, per `adr-001`.
- **Local services**: none.
- **Editor configuration**: only the shared `.editorconfig`; no IDE-specific files.
- **Configuration variables**: `HF_TOKEN`, the Hugging Face write token. `.env.example` lists it with a placeholder; the real value lives only in the local `.env` file, which is ignored by Git and never committed, and in the CI secret store. Agents never read, print, or commit `.env`.
- **Code quality**: `ruff` for linting and formatting, run by the pre-commit hook and CI; no type checker.
- **Verification command**: `uv run pytest` (the project's tests and the template validator tests).

---

## 7. Risk Assessment & MVP Roadmap

### Risk Matrix

Impact and Probability use 1 (Low) to 3 (High); Score = Impact × Probability. A score of 6 or more requires a mitigation plan.

| Risk ID | Description | Impact | Probability | Score | Mitigation Plan |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `RSK-001` | pySHACL or rdflib is too slow or memory-hungry for the full graph (about 46,000 cross-references, about 41,000 Nave's references, all TIPNR occurrences). | High (3) | Medium (2) | **6** | Measure validation time and memory on the largest slice in its first Work Item; split Turtle files by source and validate per file; revisit `adr-002` (for example Jena) if the budget is exceeded. |
| `RSK-002` | Source licences are unverified (TIPNR has no LICENSE file; Nave's 1896 text and the cross-reference origin were not checked) and the derived data is public. | High (3) | Medium (2) | **6** | Record each as an accepted risk in the release metadata, keep attribution complete, never commit raw files, and ask the authors for written confirmation if the situation changes (`docs/research/README.md` section 7). The TIPNR header asks users not to post copies of the raw file; the owner accepted this risk on 2026-12-21 on the reading that CC BY 4.0 permits publishing the transformed graph with credit, a source link, the pinned commit and a change note (recorded in `adr.md`). |
| `RSK-003` | The design document contains errors or inconsistencies that propagate into the ontology. | High (3) | Medium (2) | **6** | The audit (`FR-002`) comes before any ontology work and every resolution is an ADR. |
| `RSK-004` | Name matching between TIPNR and Nave's creates wrong links. | Medium (2) | Medium (2) | **4** | Matches are labelled name-match arcs, never `owl:sameAs`, and ambiguous matches are listed for review (`FR-012`, `UC-004-EX1`). |
| `RSK-006` | The Hugging Face token leaks, through a commit, a log, or a pull request from a fork, and lets someone alter the published dataset. | High (3) | Medium (2) | **6** | `.env` is git-ignored and never read or printed by agents; `gitleaks` runs in hooks and CI; the token is scoped to the one dataset repository; CI publishes only from tagged releases on the integration branch and the secret is not exposed to pull requests from forks; rotate the token if any leak is suspected. |
| `RSK-007` | Hugging Face availability or policy changes break publishing or consumers' downloads. | Medium (2) | Low (1) | **2** | The release manifest pins the dataset revision and the scripts can rebuild the content from the pinned sources (`FR-016`). |
| `RSK-005` | Future commentary-derived sources (SDA Bible Commentary, Ellen G. White compilations) carry unverified rights. | Medium (2) | High (3) | **6** | They are outside this release; their rights are examined before their own requirement is written, and nothing from them is committed until then. |

### Phased Roadmap

- **MVP**: FR-002 audit, the ontology and shapes, all five source slices (TIPNR, Nave's, OpenBible cross-references, search topics, geocoding), bridges and TVTMS alignment, and a first tagged release published to the Hugging Face dataset repository, delivered vertically by source.
- **Next phases**: An Adventist selection lens as a labelled, switchable layer and further third-party commentary sources, after the owner supplies the bibliography and rights are checked; both are MVP Won't Have.

---

## 8. Governance & Workflow

- **Version control**: integration branch `master`; no direct commits to it, every change goes through a pull request. Unrelated work on an in-flight pull request goes to a new branch after asking the user.
- **Commits**: Conventional Commits with the `[FR][WI][TASK]` suffix, enforced by `commitizen` through the `pre-commit` framework; hooks and CI scan for secrets with `gitleaks`.
- **CI**: `.github/workflows/validators.yml` (inherited from the template) also runs `ruff check`, `ruff format --check`, `pytest -q`, SHACL validation of the ontology, shapes, and fixtures, and `gitleaks`, in that order; a separate publish job runs only for a tagged release on `master` and uploads to the Hugging Face dataset repository with the `HF_TOKEN` repository secret.
- **Tool configuration**: `pyproject.toml` is the single configuration for `ruff` and `pytest`; tests live under `tests/` and use only small invented fixtures, never raw source data or Bible text.
- **Coding agent**: Claude Code, instruction file `CLAUDE.md` (created with `/init`, tracked in Git), which must reference `.sdd/constitution.md` and `.sdd/SPEC.md`.
- **Agent limits**: changes to the ontology's namespace, classes, or shapes after acceptance, new sources or licences, new dependencies, any use of the Hugging Face token or any upload to Hugging Face, and scope expansion require approval; agents never read, print, or commit `.env` or any secret value; never rewrite history already pushed to `master`; agents leave the working tree on the pushed pull request branch.
- **Naming**: "Segment" for a book-chapter-verse passage reference; "Topic" for a Nave's heading and "SearchTopic" for an OpenBible search topic, which are never merged; "Claim" for a reified arc with provenance; "graph content" for the published nodes and arcs in the Hugging Face dataset repository, and "ontology" for the Turtle classes, properties, and shapes in this repository.
- **Governance**: constitution version `1.0.0`, ratified on approval; amendments are logged in `.sdd/CHANGELOG.md`.

---

## 9. Approval

- **Approved by**: gamug
- **First approved on**: 2026-12-21
- **Approved on**: 2026-12-23
- **Approved content**: sha256:523c6ca6c31a49a4ff2d6580ddbf4b3b5f9db3ff9ea30879c7dcdc9b23f8d2d8

## Configuration Decisions

Source is `PRODUCT.md § <section>` (an existing heading, or its number, with no subsections and whose text contains the value) or `user, YYYY-MM-DD` for values the user decided or confirmed. Lists and maps are recorded as compact JSON; escape `|` as `\|`.

| Key | Value | Source |
| :--- | :--- | :--- |
| `agent.destructive_history_boundary` | {"pushed_history":"never rewrite history already pushed to `master`"} | PRODUCT.md § 8 |
| `agent.init_command_if_missing` | /init | PRODUCT.md § 8 |
| `agent.instruction_file` | CLAUDE.md | PRODUCT.md § 8 |
| `agent.leave_on_pr_branch` | yes | user, 2026-12-21 |
| `agent.must_exist` | yes | user, 2026-12-21 |
| `agent.must_reference` | [".sdd/constitution.md",".sdd/SPEC.md"] | PRODUCT.md § 8 |
| `agent.scope_expansion_requires_approval` | ["changes to the ontology's namespace, classes, or shapes after acceptance","new sources or licences","new dependencies","any use of the Hugging Face token or any upload to Hugging Face","scope expansion"] | PRODUCT.md § 8 |
| `agent.tracked` | yes | user, 2026-12-21 |
| `code_git.direct_commits_to_integration_branch` | no | user, 2026-12-21 |
| `code_git.unrelated_work_on_inflight_pr` | goes to a new branch after asking the user | PRODUCT.md § 8 |
| `commands.ci_test` | uv run pytest -q -n auto | user, 2026-12-23 |
| `commands.dependency_install` | uv sync --locked | user, 2026-12-21 |
| `commands.format_check` | uv run ruff format --check . | user, 2026-12-21 |
| `commands.lint` | uv run ruff check . | user, 2026-12-21 |
| `commands.pre_commit` | uv run pre-commit run --all-files | user, 2026-12-21 |
| `commands.test` | uv run pytest | user, 2026-12-21 |
| `commands.type_check` | none (no type checker is configured) | user, 2026-12-21 |
| `domain_sections` | [{"title":"Ontology and graph model","rules":["The ontology is RDFS and OWL 2 in Turtle with SHACL shapes that constrain every class, edge, and provenance field; no ontology or graph content is accepted unless it passes the shapes.","Passages are referenced only as book-chapter-verse Segments, with ranges stored as from-to bounds; no Bible text of any version is stored in the repository or the graph content.","Identity is never inferred: no owl:sameAs, name matches are labelled arcs, and SearchTopic is never merged with Topic.","Every arc carries its source, pinned source version, licence, and attribution."]},{"title":"Source conversion","rules":["Conversion scripts fetch pinned source versions; raw third-party files are never committed anywhere.","Re-running a conversion on the same pinned source yields byte-identical Turtle.","A source record that cannot be converted is listed in the coverage report with its reason and is never dropped silently.","Test fixtures are small invented data only."]},{"title":"Publishing and secrets","rules":["Graph content lives only in the Hugging Face dataset repository, never in Git; the ontology, shapes, scripts, fixtures, coverage reports, and release manifests live in this repository.","Only CI publishes, from a tagged release on the integration branch after the whole graph validates, using the HF_TOKEN repository secret; the release manifest pins the published dataset revision.","The .env file is ignored by Git; agents never read, print, or commit it or any secret value, and any upload to Hugging Face needs the owner's explicit approval."]},{"title":"Licensing and attribution","rules":["Scripts are MIT; the ontology and graph content are CC BY 4.0.","Attribution for STEPBible and Tyndale House, Nave's via Brady Stephenson's BibleData, and OpenBible.info (with OpenStreetMap contributors where geocoding is used) is kept in the release manifest, and accepted licence risks are recorded there."]},{"title":"Agent workflow","rules":["Every task is its own branch and pull request, and every pull request gets at least two commented review-and-fix rounds; it merges only when CI is green and the last round reports no blockers. Another round is added whenever round 2 or a later round finds a blocker. The coordinator (the main session) merges once those conditions hold, unless the owner says they will merge.","Four agent roles, plus the main session as coordinator. The Reader is read-only and does all reading of requirements, ADRs and code. The Manager runs the Design step and uses agents as tools. Agents write files only through the Developer (the coordinator and planner edit the task and changelog text), works test first, leaves changes unstaged and is resumable. The Reviewer is read-only and runs mutation checks within the limits of the review-rounds rule. The coordinator commits, opens the pull request, posts the review comments and merges; hand-backs from agents are reports and carry no approval.","Agents are assigned by tier, never by provider: cheap (Reader, Reviewer round 1), medium (Developer by default, Reviewer round 2 and later) and strong (Manager and any critical design subtask). Tier mapping for this repository: cheap is Haiku 5.5, medium is Sonnet 5.5, strong is Opus 5.5. When two designs meet the requirements, the cheaper one wins; quality is not traded for cost.","The Manager splits the design of a Work Item into subtasks, picks a tier for each by complexity, and records the tier and a one-line reason on every task as `Tier:` (for a trivial task the planner records it). The Manager's design record is the task text in `.sdd/TASKS.md` plus the pull request description. The Manager reads the design record and the diff, not the sources, and does not write code. The main session makes the Manager's agent calls with the tiers it chose when the client does not let a subagent start agents.","A task the plan marks `Trivial: yes` (one file, a clear test, no new decision) skips the Manager and goes to a medium Developer, a cheap Reviewer in round 1 and a medium Reviewer in round 2. The Manager joins the last review round of every other task and checks the code against the design record. The user can overrule any mark or tier in the planning pull request.","Escalation: when the fix for the same finding or failing test fails twice, the next attempt runs one tier up and the pull request says so. Each pull request records one line per agent: role, tier, tokens, blockers and nits found.","Mandatory for any process that can run longer than a minute (this threshold adds to the rule of ADR 026 in `adr.md`, which already requires a progress bar in every conversion stage): it must be idempotent and resumable, not optionally. A rerun of the same command continues where it stopped, skips finished work and gives the same output. It never deletes a partial result unless that result is corrupt, and then it says so. It writes its state atomically per chunk, shows a progress bar and can be inspected through its state files and report. This applies now, including to WI-021 and WI-022. Existing converters and `run_all` resume per chunk and are believed compliant, which the Reviewer checks when it touches them. A long process without resume and idempotency is not accepted, and a pull request that adds one does not merge until it has both.","Decisions the documents do not state are asked of the owner in an interactive session with concrete options, and are never guessed. The agent may choose an implementation detail that the documents leave open and reports it; it must ask about scope, sources, licences, dependencies, secrets, ontology terms and anything hard to undo.","The pull request of the last task of a Work Item moves the Work Item from `.sdd/TASKS.md` to `.sdd/CHANGELOG.md` and updates the completed list in the `.sdd/TASKS.md` header.","The tier design (`Tier:` and `Trivial:` on tasks, the Manager) is tried from WI-023 planning; WI-021 and WI-022 keep the earlier single-agent pattern, and only that part is deferred.","Review rounds stay short. In each review round the Reviewer runs at most five mutation checks, aimed at the changed lines: it breaks the code on purpose, confirms that a test fails, and restores every file, confirming that the working tree is clean; a mutant that survives becomes a test. It mutates a copy of the code outside the repository, never the repository itself (the copy must import its own source, not the original through an editable install), and leaves no background process. For each mutant it runs only the tests that cover the changed code, and it runs the full suite at most once per round. It reads the pull request's diff, not the whole code base, aims to finish in a few minutes, runs no probe script beyond a one-line reproduction of a finding, and reports in about 200 words: blockers first, then nits, then what was checked. Each pull request gets a new Reviewer session with no context from earlier pull requests; later rounds of the same pull request may reuse it. The coordinator puts these limits in every review prompt and stops only the processes its own session started. The number of review rounds (first rule) and the tiers do not change."]}] | user, 2026-12-23 |
| `governance.amendment_log_source` | .sdd/CHANGELOG.md | PRODUCT.md § 8 |
| `governance.last_amended` | 2026-12-23 | user, 2026-12-23 |
| `governance.ratified` | 2026-12-21 | user, 2026-12-21 |
| `governance.version` | 1.1.2 | user, 2026-12-23 |
| `known_constraints` | ["ADRs for the RDF reification pattern, IRI scheme, Turtle file layout and size, TIPNR-to-Nave's matching rules, and the AI-description default must be Accepted before ontology Turtle or graph content is written.","bible-ontology-design.md is historical input, superseded by the SPEC, the Accepted ADRs, and the Turtle; where they differ the ADRs govern.","Labels are English only; there is no Spanish translation.","The Adventist lens and commentary-derived layers are out of scope until the owner supplies the bibliography and rights are checked, and they must be labelled and switchable.","The Hugging Face dataset is gamug/bible-ontology-graph (created private on 2026-12-21; the owner makes it public at the first release)."] | user, 2026-12-21 |
| `naming.mappings` | {"Segment":"a book-chapter-verse passage reference","Topic":"a Nave's heading","SearchTopic":"an OpenBible search topic","Claim":"a reified arc with provenance","graph content":"the published nodes and arcs in the Hugging Face dataset repository","ontology":"the Turtle classes, properties, and shapes in this repository"} | PRODUCT.md § 8 |
| `project.excluded_components` | ["graph database","vector store","SQLite build and index-builder","Android application","Bible text of any version","raw third-party source files","graph content in Git"] | user, 2026-12-21 |
| `project.integration_branch` | master | PRODUCT.md § 8 |
| `project.kind` | Ontology and graph-content tooling repository (Turtle ontology, SHACL shapes, Python conversion and publishing scripts) | user, 2026-12-21 |
| `project.name` | bible-ontology | PRODUCT.md § Application |
| `project.source_dir` | src | user, 2026-12-21 |
| `project.tests_dir` | tests | PRODUCT.md § 8 |
| `project_structure.config` | {"ruff":"pyproject.toml","pytest":"pyproject.toml"} | PRODUCT.md § 8 |
| `project_structure.tests` | {"layout":"tests","fixtures":"small invented fixtures, never raw source data or Bible text"} | PRODUCT.md § 8 |
| `quality.ci_file` | .github/workflows/validators.yml | PRODUCT.md § 8 |
| `quality.ci_gate_order` | ["ruff check","ruff format --check","pytest -q","SHACL validation of the ontology, shapes, and fixtures","gitleaks"] | PRODUCT.md § 8 |
| `quality.commit_hook` | `commitizen` through the `pre-commit` framework | PRODUCT.md § 8 |
| `quality.secret_scanner` | gitleaks | PRODUCT.md § 8 |
| `runtime.dependency_manifest` | pyproject.toml | PRODUCT.md § 8 |
| `runtime.language` | Python | PRODUCT.md § 6 |
| `runtime.lockfile` | uv.lock | PRODUCT.md § 6 |
| `runtime.package_manager` | uv | PRODUCT.md § 6 |
| `runtime.version` | 3.12 | PRODUCT.md § 6 |
