# Architecture Decision Records (ADRs)

Live ADR log. Rules: the constitution's Architecture decisions section. Discovery snapshot: `docs/PRODUCT.md` § 5.

### `adr-001`: Use Python 3.12 with uv in a host-only environment

- **Status**: Accepted
- **Proposed on**: 2026-12-21
- **Approved by**: gamug
- **Approved on**: 2026-12-21
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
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

- **Status**: Accepted
- **Proposed on**: 2026-12-21
- **Approved by**: gamug
- **Approved on**: 2026-12-21
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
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

- **Status**: Accepted
- **Proposed on**: 2026-12-21
- **Approved by**: gamug
- **Approved on**: 2026-12-21
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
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

- **Status**: Accepted
- **Proposed on**: 2026-12-21
- **Approved by**: gamug
- **Approved on**: 2026-12-21
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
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

- **Status**: Accepted
- **Proposed on**: 2026-12-21
- **Approved by**: gamug
- **Approved on**: 2026-12-21
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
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

- **Status**: Accepted
- **Proposed on**: 2026-12-21
- **Approved by**: gamug
- **Approved on**: 2026-12-21
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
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
