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

### `adr-007`: One Passage class with ordinal bounds replaces Segment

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
- **Context**: The design's `Segment` (`b`, `c`, `v_from`, `v_to`) cannot express cross-chapter ranges such as TIPNR's `Job.1.3--2.4`, Nave's whole-chapter references (about 1,040), or OpenBible ranges, and a range node and a verse node inside it do not meet by identity (audit entries DA-006, DA-007, DA-008, DA-010). adr-003 already fixes that passages are only book-chapter-verse and that ranges are stored as bounds.
- **Decision Drivers**:
  - **Business goal**: every source's references land on one join structure so a person, a topic, and a cross-reference to the same verse can be found together
  - **Technical constraint**: ranges are stored as from-to bounds (adr-003), and no versification table is available to the graph beyond the TVTMS alignment
  - **Quality attribute**: containment and overlap must be answerable from the data, not by consumer convention
- **Considered Options**:
  1. One `Passage` class whose `from` and `to` are verse endpoints, each with book, chapter, verse and a numeric ordinal; a single verse is a passage with equal bounds, and a whole chapter is a passage whose upper verse is the sentinel 999
  2. Keep `Segment` and add an end-chapter field
  3. Explode every range into verse nodes joined by identity
- **Decision**: Adopt option 1. The ordinal is `book * 1000000 + chapter * 1000 + verse` over the 66-book Protestant canon in the order of the book vocabulary of adr-008, so containment and overlap are comparisons of ordinals and need no chapter-length table. A whole-chapter reference is a passage from verse 1 to verse 999 with a `wholeChapter` flag, so it never depends on a versification. The spine numbering is the English, KJV-style numbering the sources use; each source's verified numbering is recorded in its release metadata, other traditions are linked by TVTMS alignment arcs (adr-003), and the TVTMS version is pinned. This `Passage` is a canonical, version-neutral reference, not a `biblio:Segment`, and the design is amended to say so. The ontology states overlap and containment as a documented comparison on ordinals, not as an OWL axiom.
- **Consequences (Positive)**: Cross-chapter ranges, whole chapters, single verses and OpenBible ranges share one shape; overlap queries work without exploding ranges; no Bible text is stored.
- **Consequences (Trade-offs)**: A consumer must compare ordinals to join a verse with a range that covers it; the sentinel 999 is a convention that must be documented and validated by a shape.
- **Mitigation**: Ship the ordinal rule as a SHACL constraint and as a documented query pattern; record unmapped references at import in the coverage report (`FR-014`) and measure how many fail to map under TVTMS.
- **Rejected Options**: Adding an end-chapter field to `Segment` still leaves whole-chapter references and containment unsolved; exploding ranges contradicts adr-003 and multiplies nodes and arcs.
- **Traceability**: `FR-005`, `FR-009`, `FR-013`, `FR-014`, `UC-002`, `UC-003`, `UC-004`; audit entries DA-006, DA-007, DA-008, DA-010
- **External Docs**: `docs/audit/design-audit.md` section B; `docs/research/stepbible-data.md` section 2; `docs/research/naves-topical-bible.md` section 3

### `adr-008`: IRI scheme, namespace, and book vocabulary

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
- **Context**: The constitution requires an Accepted IRI-scheme ADR before Turtle is written. The sources use three book-code conventions (TIPNR `Exo`, Nave's `EXO`, OpenBible `Exod`) and Evangeliza's book numbers are not defined here (audit entry DA-009). No namespace base has been chosen.
- **Decision Drivers**:
  - **Business goal**: stable, readable identifiers that outside people can link to
  - **Technical constraint**: identifiers must be deterministic so that re-running a conversion yields byte-identical Turtle (`FR-016`)
  - **Quality attribute**: no identifier depends on a Bible version or on a database row number
- **Considered Options**:
  1. A project-hosted base on GitHub Pages (`https://gamug.github.io/bible-ontology/`) with `ns#` for ontology terms and `id/<kind>/<key>` for data, and the 66 books keyed by three-letter USFM codes
  2. A `w3id.org` redirect base
  3. A `urn:` scheme with no resolution
- **Decision**: Adopt option 1; the owner confirmed the GitHub Pages base IRI on 2026-12-21 when accepting this record. Ontology terms live under `<base>ns#`. Data identifiers are `<base>id/<kind>/<key>`: passages use the canonical key `GEN.1.1` for a verse, `GEN.1.1-GEN.1.3` for a range and `GEN.1` for a chapter; people, groups, places and other names use the source's own stable tag percent-encoded (TIPNR `Abraham@Gen.11.26`); Nave's topics use the normalised heading path; arcs use a hash of source, kind, subject, object and pinned version. The book vocabulary is the 66 USFM codes in canonical order, defined in the ontology with one crosswalk table per source (TIPNR, Nave's, OpenBible); an unmapped code is a reported error, never a guess.
- **Consequences (Positive)**: Readable, deterministic identifiers and one place where book codes are defined; crosswalks are testable from small invented fixtures.
- **Consequences (Trade-offs)**: GitHub Pages ties the base to the owner's account name and cannot content-negotiate; changing the base later changes every identifier.
- **Mitigation**: Keep the base in one configuration value, consider a `w3id.org` redirect later without changing keys, and test the crosswalk for all 66 books against each source.
- **Rejected Options**: A `w3id.org` base needs a registration the owner has not requested; a `urn:` base is not dereferenceable and does not help people who study the data.
- **Traceability**: `FR-003`, `FR-006`, `FR-016`, `UC-002`, `UC-003`; audit entry DA-009
- **External Docs**: `docs/research/README.md` section 4; https://www.w3.org/TR/cooluris/

### `adr-009`: Turtle file layout and size limits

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
- **Context**: The constitution requires an Accepted file-layout ADR. The research notes give no size guidance (audit summary: no entry found). The ontology and shapes are small and live in the repository; the graph content is large and lives in a Hugging Face dataset (adr-006).
- **Decision Drivers**:
  - **Business goal**: files a person can open, diff and review
  - **Technical constraint**: byte-identical output on re-run (`FR-016`), `rdflib` serialises in memory, and Hugging Face datasets favour sharded files
  - **Quality attribute**: a pull request shows readable diffs for the ontology and shapes
- **Considered Options**:
  1. Ontology and shapes as a few modular files under `ontology/` and `ontology/shapes/`, one per concern; graph content as sorted Turtle shards per source and per kind in the dataset, each at most 50 MB uncompressed
  2. One Turtle file for everything
  3. N-Triples or N-Quads for graph content
- **Decision**: Adopt option 1. Ontology files: `core.ttl`, `passage.ttl`, `entities.ttl`, `edges.ttl`, `provenance.ttl` and one shapes file per ontology file, each well under 100 KB. Graph shards are named `<source>/<kind>-<NNNN>.ttl`, written in sorted subject order with one fixed prefix block, so a re-run is byte-identical. The 50 MB shard cap is a starting value that is to be confirmed against the first real conversion in WI-009 and amended by a new record if it is wrong. Fixtures are small invented files under `tests/fixtures/`.
- **Consequences (Positive)**: Reviewable ontology diffs, bounded memory for conversion and validation, and a layout that matches the dataset repository.
- **Consequences (Trade-offs)**: Sharding adds a manifest to keep consistent and a join across shards when validating the whole graph.
- **Mitigation**: The release manifest lists every shard with its hash (`FR-018`), and validation reads the shards as one graph before upload (`FR-020`).
- **Rejected Options**: One file cannot be reviewed or loaded comfortably at this size; N-Triples is less readable for the small ontology files and gives no benefit that sharded Turtle lacks.
- **Traceability**: `FR-003`, `FR-004`, `FR-015`, `FR-016`, `FR-018`, `FR-020`, `UC-002`, `UC-004`
- **External Docs**: https://huggingface.co/docs/hub/datasets-adding

### `adr-010`: Edge representation: claim nodes with provenance, markers, and backing passages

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
- **Context**: The design uses one `Claim` or `Tie` class but does not say whether an arc is a direct triple, a reified resource, or both, and the constitution requires an Accepted reification ADR. Several design claims also fail against the sources: markers `?`, `d`, `a`, `f` change the relation (an `a` marker means an ancestor, not a parent), most family, subtopic, see-also and geocoding arcs have no backing verse, and the sources hold no certainty scale (audit entries DA-002, DA-021 to DA-025, DA-027).
- **Decision Drivers**:
  - **Business goal**: every arc carries its source, pinned version, licence and attribution (`FR-006`) and is traceable to a passage where the source gives one
  - **Technical constraint**: `rdflib` and pySHACL (adr-002) validate plain RDF and SHACL; RDF-star is not part of OWL 2
  - **Quality attribute**: the graph states what each source says and never more; no inference and no `owl:sameAs`
- **Considered Options**:
  1. A `Claim` node per arc (subject, predicate, object, source, pinned version, licence, attribution, signal, backing passages), plus a direct shortcut triple for the relations a consumer traverses, with a shape that every shortcut has a claim
  2. `rdf:Statement` reification
  3. RDF-star or named graphs per arc
  4. Direct triples only, provenance at file level
- **Decision**: Adopt option 1. A `Claim` node is the record of an arc; the shortcut triple is a convenience generated from it and is validated against it. Markers and signals are stored as separate typed properties and never converted into one another: the family marker (`?`, `d`, `a`, `f`), the OpenBible vote count, and the topical score stay as the source gives them. Marker `a` maps to a distinct `ancestorOf` relation rather than `parentOf`, and `d` and `f` are claim qualifiers (`descentKind`); markers attach only where the source attests them. Backing: a claim lists `backedBy` passages (adr-007) where the source gives them and carries `noVerseInSource true` otherwise; verses are never synthesised. `Tie` is dropped. OWL axioms (inverse, symmetric) are descriptive, no reasoner runs, and checks are closed-world SHACL; reciprocity of parent and offspring lists is measured and unreciprocated pairs are reported, not repaired. The recursion allow-list of the design is recorded as an annotation on each property (`chainable`, `suggestedMaxDepth`); enforcement belongs to the consumer, and the relational schema and Spanish verse rendering are removed from the design as consumer concerns.
- **Consequences (Positive)**: Uniform provenance, honest handling of markers and missing verses, and plain RDF that the chosen tools validate.
- **Consequences (Trade-offs)**: More triples (a claim and a shortcut per arc) and a rule that keeps them consistent.
- **Mitigation**: A shape enforces shortcut-claim consistency, the conversion writes both from one record, and the shortcut can be dropped from the published shards if size becomes a problem (a new record then).
- **Rejected Options**: `rdf:Statement` costs the same triples with weaker typing; RDF-star is not supported by the chosen validation stack; direct triples alone cannot carry per-arc provenance, and file-level provenance fails `FR-006`.
- **Traceability**: `FR-006`, `FR-007`, `FR-008`, `FR-009`, `FR-011`, `FR-012`, `FR-014`, `UC-003`; audit entries DA-002, DA-021 to DA-025, DA-027
- **External Docs**: `docs/audit/design-audit.md` section D; `docs/research/stepbible-data.md` section 3; https://www.w3.org/TR/rdf11-mt/

### `adr-011`: Entity and topic model: classes, name forms, topics, and places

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
- **Context**: The design's classes and counts do not match the sources: `Group` is a value of TIPNR `Type`, ten `PLACE+PERSON` hybrids and eleven `EXCLUDED OTHER` records have no rule, Nave's has 29,006 lines (not 5,319 headings) with verses attached to lines, 1,327 `see` targets do not resolve, and TIPNR places and geocoding places do not join one to one (audit entries DA-012 to DA-020).
- **Decision Drivers**:
  - **Business goal**: every source record is represented or reported (`FR-014`)
  - **Technical constraint**: counts in the notes disagree and are not normative; the real files are measured at import
  - **Quality attribute**: the model fits the sources instead of forcing them into the design's classes
- **Considered Options**:
  1. Classes `Person`, `Group`, `Place` and `OtherName` with no disjointness between `Person` and `Place`; each Nave's line is a `Topic` node with a `parentTopic` arc; a `NameForm` node per original-language form; a `Location` node per place coordinate
  2. The design's classes as written
  3. One generic `Entity` class with a type property
- **Decision**: Adopt option 1. TIPNR categories map to classes from the real file, with `Group` defined by the measured `Type` value and tribe or nation kept as a relation of a person. `PLACE+PERSON` hybrids are typed as both classes, which is why no disjointness axiom is declared. `EXCLUDED OTHER` records are imported with an `excluded` flag and are never dropped silently. Every Nave's line is a `Topic` node with its depth measured and recorded, verses attach to the line that carries them, and `see` arcs target topic nodes with an explicit `unresolved` state for the targets that match nothing (rule in adr-012). OpenBible search topics are a separate `SearchTopic` class labelled "what people search for", with `score` only on the arc, and all topics are imported with no filter (owner decision, 2026-12-21). A name form is a node holding its original-language text, translated name and dStrong, and its occurrences hang from it. The TIPNR AI-written fields (`@Brief`, `@Short`, `@Article`, and `@Briefest` where present) are imported under adr-013, the template `#` summary sentence is not imported because it is derived from structured fields. A `Location` is its own node with a confidence, a place may have several, and no precedence between geocoding and TIPNR coordinates is asserted: both are kept with their source. The TIPNR-to-geocoding join is a lookup on the TIPNR tag with an unmatched state on both sides and a join-coverage figure in the report.
- **Consequences (Positive)**: Nothing in the sources is dropped for not fitting a class; the model can be checked against measured counts.
- **Consequences (Trade-offs)**: More nodes than the design (topics per line, name forms, locations) and a consumer that wants one coordinate must choose a precedence.
- **Mitigation**: The coverage report lists measured counts per class and every excluded, unresolved and unmatched record, and the measured counts replace the design's figures.
- **Rejected Options**: The design's classes fail on hybrids, topic lines and the join; a single generic class loses the shapes that constrain each kind (`FR-004`).
- **Traceability**: `FR-004`, `FR-007`, `FR-008`, `FR-010`, `FR-011`, `FR-014`, `UC-003`; audit entries DA-012 to DA-020
- **External Docs**: `docs/audit/design-audit.md` section C; `docs/research/stepbible-data.md`; `docs/research/naves-topical-bible.md`; `docs/research/openbible-info.md`

### `adr-012`: TIPNR-to-Nave's matching rules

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
- **Context**: The design links Nave's headings to TIPNR by normalised name matching without an edge for it. Several TIPNR individuals share one English name, Nave's uses aliases ("Also called ABRAM"), and the Bible Ontology forbids treating a match as identity. The constitution requires an Accepted matching ADR (audit entries DA-016, DA-026).
- **Decision Drivers**:
  - **Business goal**: a student can move from a topic to the people it names without false identity claims
  - **Technical constraint**: `FR-012` forbids `owl:sameAs` and requires a labelled name-match arc
  - **Quality attribute**: matching is deterministic and every non-match is reported
- **Considered Options**:
  1. Deterministic normalised exact match on the English label (case-folded, diacritics removed, leading article removed), plus Nave's aliases, with one `NameMatch` claim per candidate and an `ambiguous` state
  2. Fuzzy or phonetic matching
  3. Manual curation of every match
- **Decision**: Adopt option 1. A match is a `NameMatch` claim (adr-010) between a Nave's `Topic` and a TIPNR `Person`, `Group`, `Place` or `OtherName`, with `method` (`exact-normalised` or `alias`) and `candidateCount`. One candidate gives a claim with `ambiguous false`; several give one claim per candidate, each with `ambiguous true`; none gives no arc and a line in the report. Only topics at the first level of Nave's are matched. Verse overlap between a topic and a candidate may be recorded as supporting evidence but is never used to choose. The same normalisation resolves `see` targets (adr-011). No `owl:sameAs`, `skos:exactMatch` or any identity property is ever written.
- **Consequences (Positive)**: Predictable, auditable matching and no false identity; ambiguity is visible instead of hidden.
- **Consequences (Trade-offs)**: Lower recall than fuzzy matching and some real identities stay unlinked.
- **Mitigation**: The report lists unmatched and ambiguous names with counts; a later record can add a reviewed override table without changing this rule.
- **Rejected Options**: Fuzzy matching creates unreviewable false links; manual curation of thousands of names is outside the repository's scope.
- **Traceability**: `FR-008`, `FR-012`, `FR-014`, `UC-004`; audit entries DA-016, DA-026
- **External Docs**: `docs/research/README.md` section 5; `docs/research/bible-ontology.md` section 8

### `adr-013`: AI-written descriptions are separate, labelled, and carry no display default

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
- **Context**: TIPNR's `@Brief`, `@Short` and `@Article` descriptions are AI-written text that the owner keeps, labelled (Decision 2 in `docs/research/README.md`). The design leaves "enabled by default or opt-in" open, and the constitution requires an Accepted AI-description ADR. A default display is a presentation choice of the consumer (audit entry DA-028).
- **Decision Drivers**:
  - **Business goal**: readers and consumers can tell AI text from curated data and can remove it
  - **Technical constraint**: removing the descriptions must not change any arc (`FR-017`)
  - **Quality attribute**: provenance names the model and the date
- **Considered Options**:
  1. A separate `AiDescription` node per description in its own shard, marked `aiGenerated true` with model and date, linked to the entity by one property that no other arc depends on; no display default in the ontology
  2. Keep descriptions as a plain property of the entity
  3. Do not import descriptions
- **Decision**: Adopt option 1. The AI descriptions are published in their own shard so they can be removed without touching any arc, and every description records its model and generation date (the TIPNR header states Claude 3 Opus, April 2024, for `@Brief`, `@Short` and `@Article`; any field without a stated model or date is marked `unknown`). The ontology sets no default for displaying them: the release metadata recommends that a consumer show them only when labelled, and the choice belongs to the consumer.
- **Consequences (Positive)**: Clean separation, clear labelling and one-step removal.
- **Consequences (Trade-offs)**: One more class and shard, and a consumer that ignores the label can still present the text as curated.
- **Mitigation**: A shape requires `aiGenerated`, model and date on every description, and the release manifest lists the shard as AI-written.
- **Rejected Options**: A plain property mixes AI text with curated data; dropping the descriptions discards content the owner decided to keep.
- **Traceability**: `FR-017`, `UC-003`; audit entry DA-028
- **External Docs**: `docs/research/README.md` section 3 (Decision 2); `docs/research/stepbible-data.md` section 5

### `adr-014`: Publication conditions for source data: geocoding, TIPNR, Nave's patch, and topical Bible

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
- **Context**: Four owner decisions of 2026-12-21 (audit entries DA-029 to DA-032) change how data is imported and published. They follow evidence from the STEPBible README and the TIPNR header (CC BY 4.0, credit and change record, a request not to post copies of the raw file) and from the geocoding readme (CC BY 4.0 data with OpenStreetMap-derived parts under ODbL 1.0). This record is not legal advice.
- **Decision Drivers**:
  - **Business goal**: publish a public dataset that respects each source's terms
  - **Technical constraint**: adr-005 licenses the ontology and graph content under CC BY 4.0, which cannot absorb share-alike data
  - **Quality attribute**: every arc is attributable and every accepted risk is recorded
- **Considered Options**:
  1. Import only licence-compatible fields, attribute every arc, keep raw files out, keep a references-only Nave's patch, and import the topical Bible unfiltered and labelled
  2. Amend adr-005 to ODbL for the geocoding part
  3. Exclude geocoding, the patch and the topical Bible
- **Decision**: Adopt option 1 as the owner decided. (1) Geocoding: import only place coordinates, confidence, Wikidata and TIPNR identifiers, no geometry or images; the importer inspects each value's source and refuses any value marked OpenStreetMap, so adr-005 stands. (2) TIPNR: published as transformed graph content with every arc carrying credit to STEP Bible (www.STEPBible.org), a link to the source repository, the pinned commit and a change note; the raw file is never posted; the header's request is recorded as an accepted risk under `RSK-002`. (3) The Nave's patch holds references only, no prose, is committed as a small data file, and is treated as a correction to the source rather than a raw source file. (4) The topical Bible is imported in full, labelled "what people search for", with no filter; the public dataset therefore carries the source's unmoderated topics.
- **Consequences (Positive)**: A public graph that follows each source's published terms, a stable licence, and decisions recorded in one place.
- **Consequences (Trade-offs)**: Less geographic detail than the source holds; a public dataset that contains unmoderated search topics; a reading of the terms that the sources' authors have not confirmed.
- **Mitigation**: Record each accepted risk in the release manifest (`FR-018`), keep the importer's OSM check under test with invented fixtures, and ask the authors for written confirmation if the situation changes (`RSK-002`).
- **Rejected Options**: Amending adr-005 would make the whole dataset share-alike for one slice; excluding the slices discards content the owner wants.
- **Traceability**: `FR-006`, `FR-008`, `FR-010`, `FR-011`, `FR-018`, `FR-020`, `UC-003`, `UC-004`, `RSK-002`; audit entries DA-029 to DA-032
- **External Docs**: https://github.com/STEPBible/STEPBible-Data; https://github.com/openbibleinfo/Bible-Geocoding-Data; `docs/audit/design-audit.md` section E


### `adr-015`: Ontology file layout amendment: add `topics.ttl`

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
- **Context**: `adr-009` lists the ontology files `core.ttl`, `passage.ttl`, `entities.ttl`, `edges.ttl` and `provenance.ttl`, each with one shapes file. When the owner approved the class and property list on 2026-12-21 (`docs/design/ontology-terms.md`, section 1), that list added `topics.ttl` for `Topic`, `SearchTopic` and their arcs, and WI-008 wrote it. The Accepted `adr-009` was not edited, so it and the repository now disagree. Found while closing WI-008 (TASK-028).
- **Decision Drivers**:
  - **Business goal**: one place that states the file layout, so a reader can trust it
  - **Technical constraint**: an Accepted record is not edited in place; a change is a new record
  - **Quality attribute**: shapes mirror the ontology files, so a new ontology file needs its own shapes file
- **Considered Options**:
  1. A new record that amends `adr-009` by adding `topics.ttl`, leaving `adr-009` untouched
  2. Edit `adr-009` in place
  3. Fold `Topic` and `SearchTopic` into `entities.ttl` and drop `topics.ttl`
- **Decision**: Adopt option 1. The ontology files are `core.ttl`, `passage.ttl`, `entities.ttl`, `topics.ttl`, `edges.ttl` and `provenance.ttl` under `ontology/`, with one shapes file per ontology file under `ontology/shapes/`, so there is a `topics` shapes file too. Everything else in `adr-009` stands: the shard naming, sorted output, the 50 MB cap to be confirmed, and the fixtures. Where `adr-009` and this record differ on the file list, this record governs.
- **Consequences (Positive)**: The layout is stated once and matches the repository; the test of the file set in `tests/test_ontology_terms.py` follows an Accepted record.
- **Consequences (Trade-offs)**: A reader must read two records to see the whole layout.
- **Mitigation**: `adr-009` is not rewritten, but the design audit register and the changelog point to this record.
- **Rejected Options**: Editing an Accepted record in place hides the change; folding the topic classes into `entities.ttl` would undo a layout the owner approved.
- **Traceability**: `FR-003`, `FR-004`, `UC-002`; amends `adr-009`
- **External Docs**: `docs/design/ontology-terms.md`

### `adr-016`: Build `bible_ontology` as a package with `uv_build`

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
- **Context**: `bible_ontology` could be imported only under `pytest`, which put `src/` on its path, so no conversion script could be run. `adr-001` fixes Python 3.12 with `uv` on the host.
- **Decision Drivers**:
  - **Business goal**: a maintainer can run a conversion with one command
  - **Technical constraint**: `uv` manages the project and its lockfile (`adr-001`)
  - **Quality attribute**: every entry point imports the code the same way
- **Considered Options**:
  1. Make the project an installable package built by `uv_build`, run with `uv run`
  2. A launcher script that adds `src/` to the path
- **Decision**: Adopt option 1, as the owner chose on 2026-12-21. `uv sync` installs the package in editable mode.
- **Consequences (Positive)**: Scripts and tests import the same installed package, with no path setting.
- **Consequences (Trade-offs)**: A new build dependency. The code reads `ontology/` from the checkout, so it runs from an editable install and not from a built wheel; no wheel is published.
- **Mitigation**: Bound the `uv_build` version in `pyproject.toml`, and keep a test that imports the package in a fresh interpreter.
- **Rejected Options**: A launcher script avoids the dependency but every entry point would have to go through it.
- **Traceability**: `FR-006`, `UC-003`; TASK-041
- **External Docs**: https://docs.astral.sh/uv/concepts/build-backend/

### `adr-017`: Groups in family relations, name forms without original text, and tribe group nodes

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
- **Context**: Measuring the pinned TIPNR file for WI-012 found family links where one end is a group, name entries with verses but no original-language text, and a tribe or nation column that is free text with no record behind it. The ontology allowed `parentOf`, `childOf`, `siblingOf` and `partnerOf` between persons only, required original text on every name form, and `adr-008` keys groups by the source's own tag.
- **Decision Drivers**:
  - **Business goal**: the graph holds what the source states (`FR-007`)
  - **Technical constraint**: checks are closed-world SHACL and no reasoner runs (`adr-010`)
  - **Quality attribute**: no record or verse is dropped for not fitting a shape
- **Considered Options**:
  1. Widen the four family relations to person or group, make original text optional, and create one group node for each distinct tribe or nation value
  2. A new class above `Person` and `Group` for family relations to point to
  3. Keep the shapes and do not import what does not fit
- **Decision**: Adopt option 1, as the owner chose on 2026-12-21. `parentOf`, `childOf`, `siblingOf` and `partnerOf` take a `Person` or a `Group` at either end, as `ancestorOf` and `descendantOf` already do, and the source's marker stays on the claim. `originalText` is optional on a `NameForm`; its absence is a warning. Each distinct tribe or nation value, after removing a `(?)` mark and a stray `>`, becomes a `Group` whose tag and label are that value, and persons point to it with `memberOfTribe`; the value "Early Patriarch" names an era and is not imported.
- **Consequences (Positive)**: Nothing in the family lists, occurrences or tribe column is lost for want of a matching class.
- **Consequences (Trade-offs)**: A query for a person's children may return a group, which the consumer filters by type. Some groups have a tag made from a column value and not from a TIPNR record.
- **Mitigation**: Record tags contain `@`, so a tribe tag cannot equal one; skipped values are listed in the conversion report.
- **Rejected Options**: A new class carries no data and needs its type written on every node; keeping the shapes drops recorded links and verses.
- **Traceability**: `FR-004`, `FR-007`, `UC-003`; amends `adr-008` and `adr-011`; TASK-048, TASK-050
- **External Docs**: none

### `adr-018`: Keep the source's type word on an entity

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
- **Context**: Every TIPNR record has a Type (`Male` 2,854, `Female` 199, `Group`, `Place`, and for other names `Supernatural`, `Time`, `Musical`, `Language`, `Title`, `Star`, `Other`). The design's node table lists it, but the ontology of `adr-011` has no property for it, so a month could not be told from a deity, nor a man from a woman.
- **Decision Drivers**:
  - **Business goal**: the graph holds what the source states (`FR-007`)
  - **Technical constraint**: other sources may give no type, so it cannot be required
  - **Quality attribute**: the source's words are kept as written and not turned into classes
- **Considered Options**:
  1. One optional text property `sourceType` on persons, groups, places and other names, holding the source's word as written
  2. A class for each type word
  3. Leave the type out and report the column as not imported
- **Decision**: Adopt option 1, as the owner chose on 2026-12-21, keeping it optional because other sources may not give a type. `sourceType` is functional, has no required presence, and is added to the entity shape and to the approved text properties.
- **Consequences (Positive)**: A month, a deity, a man and a woman can be told apart without new classes.
- **Consequences (Trade-offs)**: The values are the source's words, so another source may use others; a consumer filters on text.
- **Mitigation**: `adr-011` still defines `Group` by the TIPNR `Type` value, so the class follows the value and the property keeps it.
- **Rejected Options**: A class for each word grows the ontology with source vocabulary; leaving it out discards a stated fact.
- **Traceability**: `FR-004`, `FR-007`, `UC-003`; amends `adr-011`; TASK-048
- **External Docs**: `docs/research/stepbible-data.md`

### `adr-019`: Convert in resumable, parallel chunks with visible progress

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
- **Context**: `RSK-001` came true. Conversion builds the whole graph in memory and checks it in one pySHACL call before writing anything. On the real TIPNR file the conversion itself takes seconds, but the check alone ran for 48 minutes without finishing, with no sign of progress, one process, and nothing kept if it stops. Partial runs measured 65 to 100 ms per claim, and the whole TIPNR graph has about 48,000 claims; Nave's and the cross-references will add more. The owner stopped the run on 2026-12-21 and required three things: the run must be idempotent and resumable, it must show its progress, and it must run in parallel, because it will be re-run late and cannot cost the full time each time.
- **Decision Drivers**:
  - **Business goal**: a re-run after a late change costs only what changed, and the owner can see how far a run is
  - **Technical constraint**: the shapes must not change meaning, and `adr-009` shard bytes must stay a function of the triples
  - **Quality attribute**: the same input gives the same bytes and the same verdict however many workers run or how often the run was interrupted
- **Considered Options**:
  1. Split the graph into chunks, check the chunks in worker processes, keep each verdict on disk, and print progress as chunks finish
  2. Keep one check and only add a progress line and a checkpoint of the finished graph
  3. Replace pySHACL for the slow shapes with Python checks, or move to another engine (`RSK-001` names Jena)
- **Decision**: Adopt option 1, which is the mitigation `RSK-001` already names (validate per part), after measuring which shapes cost the time on a slice of the real graph. Rules:
  - **Chunks**: `check` sorts the claims by IRI and cuts them into chunks of a fixed claim count. A chunk holds its claims plus every triple a shape may read from them: the claim's subject, object, source and passages, the relation shortcuts on its subject and object, and the ontology. The cut depends only on the content, never on the worker count.
  - **Same verdict**: the union of the chunk verdicts must equal the verdict of one whole-graph check. A test compares both on the fixtures and on a slice of the real graph. A shape that needs the whole graph (a count across claims, for example) runs in one final pass instead of in the chunks.
  - **Parallel**: chunks run in a process pool, `--jobs N`, defaulting to the processor count minus one. Results are merged in chunk order, so the output does not depend on the order in which workers finish.
  - **Resumable**: a work folder `<out>/<source>.work/` holds a manifest and one small result file per finished chunk. The manifest carries a key made from the pin, the shapes, the ontology and the converter code; a different key discards the folder, the same key skips the finished chunks. Files are written to a temporary name and renamed, so a stop never leaves a half result. The folder is removed after the shards are written.
  - **Progress**: one line on stderr after each chunk: chunks and claims done, warnings and violations so far, elapsed time and a time left estimate. Nothing else changes in the output.
  - **Idempotent**: shards and the report are still written only after every chunk passes, through the existing replace step, so a second run on the same input gives byte-identical files whether it resumed or not.
  - **As built (same day, same rules)**: a chunk is a set of focus nodes checked against the whole graph, which is simpler and exactly equal to a whole check, instead of a graph cut around its claims; each worker therefore loads the whole graph (about 0.75 GB), so the default is the processor count minus one with a ceiling of 8 workers, and `--jobs` raises it. The manifest key is a hash of the data, shapes, chunk size and pySHACL version, which also covers a change of converter code that changes the output. A dead worker stops the run with a message and keeps the finished chunks.
- **Consequences (Positive)**: The check time falls roughly by the number of processors, a re-run after an interruption costs only the chunks left, and the owner sees the progress.
- **Consequences (Trade-offs)**: More code between the converter and the shapes; each chunk repeats the ontology and shape parsing; memory grows with the number of workers; a shape that reads further than one hop would give a wrong verdict in a chunk, so the equivalence test is the gate.
- **Mitigation**: The equivalence test runs in CI on the fixtures; the measured time, memory and chunk size are recorded in the changelog; if a shape cannot be chunked it moves to the final whole-graph pass.
- **Rejected Options**: One check with a progress line leaves the cost and the loss on interruption; replacing pySHACL changes `adr-002` and every shape's semantics, so it is a fallback only if chunking still exceeds the budget.
- **Traceability**: `FR-007`, `UC-003`, `RSK-001`; amends `adr-002`; TASK-051
- **External Docs**: none

### `adr-020`: A name form without a verse is a warning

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
- **Context**: The first full TIPNR run found 13 name forms (Miktam, Gittith, Shiggaion, Al-taschith, Mahalath, Muth-labben and others) whose only verse references are psalm titles. The owner decided that verse 0 is skipped and reported, so these forms have no `occursIn`, but the `NameForm` shape required at least one.
- **Decision Drivers**:
  - **Business goal**: the graph holds what the source states (`FR-007`)
  - **Quality attribute**: no record is dropped for not fitting a shape, as in `adr-017`
- **Considered Options**:
  1. Make a missing `occursIn` a warning, as `originalText` is
  2. Do not import forms that have no verse
- **Decision**: Adopt option 1, as the owner chose on 2026-12-21. The `NameForm` shape keeps its class check on `occursIn` as a violation and reports a form with no `occursIn` as a warning. The skipped verse-0 references stay in the conversion report.
- **Consequences (Positive)**: Every name form in the source is kept, and the report lists what was left out.
- **Consequences (Trade-offs)**: A form can exist with no passage, so a consumer that joins forms to verses must allow for it.
- **Mitigation**: The warning is counted in the run summary and the report names the skipped references.
- **Rejected Options**: Dropping the forms loses names the source states and any family or place link that points to them.
- **Traceability**: `FR-007`, `UC-003`; amends `adr-017`; TASK-051
- **External Docs**: none

### `adr-021`: Source of the patch for Nave's truncated entry, and fixes for scan artefacts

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
- **Context**: The pinned Nave's file has one entry, `JESUS, THE CHRIST`, cut off at the spreadsheet cell limit (32,767 characters, ending at `1CO 1`). `adr-014` says a references-only patch corrects it but not where the references come from. The CCEL site, the closest to the 1896 text, refuses automated access. The only copy found is a re-typeset edition on Bible Study Tools, whose headings differ from the CSV's and which has visible slips (a temptation passage given as `Matthew 1:11`). The file also has 68 lines with scan artefacts (`[2601]GOD, LOVE OF`, a zero for the letter O, lower-case book codes).
- **Decision Drivers**:
  - **Business goal**: the graph holds the whole of the most important heading
  - **Quality attribute**: the graph never shows a reference nobody can trace
- **Considered Options**:
  1. Take the references of the whole entry from the Bible Study Tools page, as the owner chose on 2026-12-21
  2. Import the entry as cut and add the patch later
  3. The owner copies the missing tail from CCEL in a browser
- **Decision**: Adopt option 1. The patch is a small data file with the page address and the fetch date; it holds the headings as labels and their references, no prose, and replaces the CSV's lines for that entry, which are not used. Its references pass the same reference reader as the CSV, and a reference that does not parse is reported, not guessed. Scan artefacts are fixed by a fixed list of rules (strip a bracketed number, read a zero before a letter as O, upper-case a book code) and each fix goes in the conversion report; any other line that does not read is reported and left alone.
- **Consequences (Positive)**: The entry is complete and every reference is traceable to a recorded address.
- **Consequences (Trade-offs)**: One entry comes from a different edition, with its own structure and possible slips; the graph's account of it is not purely Nave's 1896 order.
- **Mitigation**: The patched entry is named in the report and in the source's change note; the file can be replaced with a CCEL-based one without changing code.
- **Rejected Options**: Option 2 leaves the entry short; option 3 waits on the owner.
- **Traceability**: `FR-008`, `UC-003`; amends `adr-014`; TASK-056
- **External Docs**: https://www.biblestudytools.com/concordances/naves-topical-bible/jesus-the-christ.html

### `adr-022`: Confidence, refused coordinates and joins of the OpenBible geocoding

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `adr-011` and `adr-014` say that a `Location` has a confidence kept as the source states it, that no value from OpenStreetMap enters the graph, and that the join with TIPNR is a lookup on the tag, but not which number is the confidence. The pinned geocoding data gives each identification of an ancient place a `time_total` (the readme: the confidence of current scholarship, 1000 being very high, and the basis for sorting) and a `vote_total` (the sum of scholars' votes). 479 of the 4,662 candidate coordinates have a negative `time_total`, where scholars reject the identification, and the shape of `Location` allows no value under 0. 51 modern places take their coordinates from OpenStreetMap (`coordinates_source` of type `osm`), which makes 144 resolutions.
- **Decision Drivers**:
  - **Business goal**: a consumer sees how sure the source is of each coordinate
  - **Quality attribute**: nothing share-alike enters the graph, and nothing is dropped silently
- **Considered Options**:
  1. `confidence` is the `time_total` of the identification; a negative value is kept as stated; a coordinate whose modern place is sourced from OpenStreetMap is refused and reported while its place and other locations stay
  2. `confidence` is the `vote_total`
  3. Both numbers as two properties
  4. Skip a whole ancient place when any of its coordinates comes from OpenStreetMap
- **Decision**: Adopt option 1, as the owner decided on 2026-12-22. Each resolution of an identification that has a `lonlat` is one `Location` with that longitude and latitude, the identification's `time_total` as `confidence`, the Wikidata identifier and the TIPNR tag of the ancient place where the data gives them, and the Source. The shape of `confidence` loses its minimum of 0, because a rejected identification is information the source gives. A resolution without a `lonlat` is reported. The importer refuses a coordinate when its modern place's `coordinates_source` type is `osm`, and reports it with the place and the reason. The join with TIPNR stays a lookup on `tipnrTag`: no arc is written, and the report gives the join coverage, the geocoded places with a tag that TIPNR has, and the geocoded places and TIPNR places that have no partner.
- **Consequences (Positive)**: One documented meaning for `confidence`; the licence rule is kept; the join states what is unmatched on both sides.
- **Consequences (Trade-offs)**: A consumer must read negative values as "rejected"; 144 coordinates are missing from the graph; the vote sum is not stored.
- **Mitigation**: Each refusal is in the report; the vote sum can be added later by a new ADR.
- **Rejected Options**: Option 2 does not follow the readme's own basis for sorting; option 3 adds a property before anyone needs it; option 4 discards places that have other open coordinates.
- **Traceability**: `FR-011`, `UC-003`; amends `adr-011` and `adr-014`; TASK-064
- **External Docs**: https://github.com/openbibleinfo/Bible-Geocoding-Data (readme at the pinned commit, "Score" and "coordinates_source")

### `adr-023`: Source, candidates and aliases of the name-match bridge

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `adr-012` fixes the matching rule but not which Source a name-match claim names, which TIPNR records are candidates, how Nave's aliases are read, or how a bridge shard is checked on its own. A claim derived from two sources belongs to neither of them, and `UC-004-EX1` says an ambiguous name writes no arc while `adr-012` says it writes one claim per candidate. Measured on the pinned files (2026-12-22): 5,319 Nave's headings; 4,248 TIPNR records, 11 of them excluded; 179 headings with a readable alias; with the rule below, 1,609 headings have one candidate, 599 have several and 3,111 have none.
- **Decision Drivers**:
  - **Business goal**: a student can move from a topic to the people it names without a false identity claim
  - **Technical constraint**: `FR-012`, `FR-018` (every source has a pinned version, licence and attribution) and `adr-004` (raw files are pinned and never committed)
  - **Quality attribute**: matching is deterministic, every match says how it was found, and every non-match is reported
- **Considered Options**:
  1. A derived source `name-match` in `sources.toml` that lists the same two pinned input files as `tipnr` and `nave`, so the claims name their own Source
  2. Claims named as the `nave` source, with TIPNR read from its pin as a second input
  3. Follow `UC-004-EX1` and write no arc for an ambiguous name
- **Decision**: Adopt option 1, as the owner decided on 2026-12-22, and keep `adr-012`'s ambiguity rule (the owner chose it over option 3 on the same day; `UC-004-EX1` is amended to say so). The `name-match` source has the licence CC BY 4.0, both attributions and the URL of this repository, and its two files repeat the URL and SHA-256 of the files of `tipnr` and `nave`; a test fails if they differ. A candidate is a TIPNR record whose section is not `EXCLUDED OTHER`, named by the text before the `@` of its tag with `_` read as a space (the `labelEn` of its node). Only a Nave's heading is matched. Its aliases are the names in the lines `Also called ...` that sit directly under the heading, split on commas, ` and ` and ` or `; a piece is an alias only when it is written in capitals, and every other piece, and every alias line under a numbered sense, is reported and not used. The candidates of a heading are the TIPNR records that match its name (method `exact-normalised`) or one of its aliases (method `alias`, only when the name did not match that record); `candidateCount` is their number. Each claim has no verse and says `noVerseInSource true`. The shards repeat the type, `sourceTag` and `labelEn` (and `depth` for a topic) of both ends, the same triples their own sources write, so that a bridge shard is checked alone. The report lists each ambiguous heading with its candidates and each heading with no candidate, with counts.
- **Consequences (Positive)**: The claims have an honest Source and licence record; no identity is asserted; ambiguity is visible and filterable.
- **Consequences (Trade-offs)**: A third source entry repeats two pins; a name that Nave's spells differently from TIPNR stays unlinked; a candidate found through an alias counts toward ambiguity, so a person known by two names may be marked ambiguous.
- **Mitigation**: A test keeps the pins equal; the report lists every ambiguous and unmatched heading; a reviewed override table can be added later by a new ADR, as `adr-012` allows.
- **Rejected Options**: Option 2 would state that Nave's makes the match, which is false; option 3 loses 599 headings the ADR chose to keep.
- **Traceability**: `FR-012`, `FR-018`, `UC-004`; amends `adr-012` and `UC-004-EX1`; WI-017
- **External Docs**: `docs/research/README.md` section 5; `docs/research/bible-ontology.md` section 8

### `adr-024`: Scope and form of the TVTMS alignment arcs

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `adr-007` says other numbering traditions are linked to the English spine by TVTMS alignment arcs, and the ontology has `AlignmentClaim` and the shortcut `alignsTo`, but a `Passage` is version neutral, so an arc cannot yet say which tradition each end is in: Hebrew Genesis 32:2 and English Genesis 32:2 are the same passage node. The TVTMS file also holds columns beyond the four traditions, books outside the 66-book canon, and per-row tests. Measured on the pinned file (2026-12-22): 429 sections in the condensed part, 332 of them in canonical books and 97 in other books; about 2,100 cells equal the English cell and about 2,500 differ.
- **Decision Drivers**:
  - **Business goal**: a consumer whose Bible is numbered in the Hebrew, Latin or Greek way can find the English verse a link points to
  - **Technical constraint**: `FR-013`, `adr-003` (references only), `adr-007` (one version-neutral `Passage`, 66-book canon) and `adr-010` (a claim records each arc)
  - **Quality attribute**: nothing is guessed; every cell that is not written is counted or listed with its reason
- **Considered Options**:
  1. The tradition is a property of the claim (`subjectNumbering` and `objectNumbering`), and passages stay shared
  2. One passage node per tradition, with the tradition in its IRI
- **Decision**: Adopt option 1, as the owner decided on 2026-12-22, with these rules, which the owner also chose the same day for traditions, other books and conditions. The traditions are the columns `English KJV` (the spine), `Hebrew`, `Latin` and `Greek`; the other columns (`Greek2`, `Bulgarian`, undivided variants and so on) are not read and are counted. Rows of books outside the 66-book canon are not written and are reported. The test lines (`TEST: If...`) are not stored: a row is per tradition, so the condition is implied by the column. Details stated here for approval: only the condensed part between `#DataStart(Condensed)` and `#DataEnd(Condensed)` is read; a row is a line whose first field is a row type, and a line starting `#` or `TEST` is not a row; the column `Greek*` (the mark for a changed verse order) is read as Greek. A cell writes an arc only when it is a plain reference (`Book.c:v` or `Book.c:v-v`) different from the English cell of the same row; an equal cell is counted, and `Absent`, `NoVerse`, a bracket `[=...]`, a subverse (`.n` or `!a`) and a comma list are reported, each with its reason. An alignment claim has the English passage as subject and the other as object, the predicate `alignsTo`, `subjectNumbering "english"`, `objectNumbering` one of `hebrew`, `latin` or `greek`, and both passages as `backedBy`; the shortcut `alignsTo` is written as for every other arc. The claim IRI includes the numbering, so the same two passages in two traditions are two claims. The Source is the existing `tvtms`.
- **Consequences (Positive)**: Passage nodes stay shared with every other source; a consumer reads the tradition from the claim; nothing about verse text is stored.
- **Consequences (Trade-offs)**: The shortcut `alignsTo` does not show the tradition, so a consumer who needs it reads the claim; subverse and `Absent` rows are not in the graph, so the 1 Kings, Exodus and Esther long-verse cases are only reported; the row kind (`OneToOne`, `SubdividedVerse`, ...) and the conditions are not kept.
- **Mitigation**: The report lists every cell not written with its reason, and a later ADR can add subverses or the row kind if the owner wants them.
- **Rejected Options**: Option 2 breaks `adr-007` and splits every source's links to the same verse.
- **Traceability**: `FR-013`, `FR-018`, `UC-004`; amends the claim vocabulary of `adr-010`; WI-018
- **External Docs**: `docs/research/stepbible-data.md` section 4

### `adr-025`: Committed coverage reports and a read-written-listed check

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: Every converter already returns what it left out and `convert.py` writes it to `<out>/<source>.report.tsv`, but `UC-003` says the report is committed through a pull request, `build/` is git-ignored, and nothing proves that a record is never lost: a converter could drop a record and report nothing. Measured on the seven real reports (2026-12-22): 0.6 MB in total, the largest 240 KB (`name-match`).
- **Decision Drivers**:
  - **Business goal**: the maintainer reviews, in a pull request, exactly what each conversion left out and why
  - **Technical constraint**: `FR-014`, `FR-016` (the reports must be byte-identical for the same pinned source) and `adr-004` (no raw source file is committed)
  - **Quality attribute**: a record is never lost without a line in the report
- **Considered Options**:
  1. Commit the full reports in `reports/`, and give every converter count lines that a test reconciles
  2. Commit one summary per source and keep the records only on the maintainer's machine
  3. Commit both
- **Decision**: Adopt option 1, as the owner decided on 2026-12-22 (full reports in `reports/`; a counts line per source). Each converter states, as count lines with no line number, the unit it reads (for example a TIPNR record or a TVTMS cell), how many it read, how many it wrote and how many it left out, and the unit left out is the difference. A unit left out is either listed on its own line or counted in a named line, as `cross-references` counts the rows under ten votes. A test per converter on invented data fails when read is not written plus left out, or when a unit left out has no line and no count. `reports/<source>.report.tsv` is the converter's report as written, refreshed by one command, and a test fails when two runs give different bytes. The reports hold references, tags and reasons only, never source text beyond a name or tag the source gives.
- **Consequences (Positive)**: A reviewer reads every omission in a pull request; a converter that drops a record fails its test.
- **Consequences (Trade-offs)**: The reports add about 0.6 MB to the repository and change whenever a source pin changes; each converter needs a unit and a count that its author has to define.
- **Mitigation**: The reports are reproduced from the pins by one command, and a pin change already goes through a pull request.
- **Rejected Options**: Option 2 hides the records the owner wants to review; option 3 keeps the same size as option 1 and adds a second file to maintain.
- **Traceability**: `FR-014`, `FR-016`, `UC-003`; WI-019
- **External Docs**: `docs/research/README.md` section 5

### `adr-026`: Progress bars for every conversion stage and one command for all sources

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: A conversion has four stages: read and convert the pinned input, load the graph, check it in chunks, and write the shards and the report. Only the check prints progress (a line every 5 seconds, `adr-019`). The other stages run silent for minutes, the owner could not tell a running conversion from a stuck one, and refreshing the seven reports takes seven commands typed by hand. The owner asked on 2026-12-22 for a tqdm bar in every stage and one script that runs everything.
- **Decision Drivers**:
  - **Business goal**: the maintainer watches every stage of a long run and starts all seven sources with one command
  - **Technical constraint**: the output of a conversion stays byte-identical (`FR-016`) and a bar writes to stderr only; the constitution requires an ADR for a new library
  - **Quality attribute**: a run that is stopped resumes with the same command (`adr-019`)
- **Considered Options**:
  1. Add `tqdm` as a runtime dependency, show a bar per stage on stderr, and add `bible_ontology.run_all` that converts the seven sources in order
  2. Keep the hand-written progress line and add more lines of the same kind
  3. Add only the script that loops over the sources
- **Decision**: Adopt option 1, as the owner asked on 2026-12-22. `tqdm` is added to the runtime dependencies and `uv.lock`. A small module `progress.py` wraps an iterable in a bar when bars are on and returns it untouched when they are off; the conversion command turns them on and tests leave them off. Every stage has a bar on stderr that counts what it processes (lines parsed, records written to the graph, chunks checked, shards written). `uv run python -m bible_ontology.run_all` converts the seven sources in a fixed order with one bar for the sources, writes the reports to `reports/`, stops at the first failure and resumes with the same command. Nothing is uploaded.
- **Consequences (Positive)**: Every stage shows how far it is and how long is left; one command refreshes all reports.
- **Consequences (Trade-offs)**: One more runtime dependency; the converters call `track` in their main loops; a bar needs a terminal to look good and falls back to plain lines in a log file.
- **Mitigation**: `track` does nothing when bars are off, so the tests and the output files do not change; a test proves the output is the same with bars on and off.
- **Rejected Options**: Option 2 keeps the long silent stages the owner objected to; option 3 does not show progress.
- **Traceability**: `FR-014`, `FR-016`; WI-019
- **External Docs**: https://tqdm.github.io/

### `adr-027`: A CI gate that validates the changed Turtle files

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `FR-015` asks continuous integration to validate every changed ontology, shape and fixture file against the SHACL shapes. Today the shape tests run inside pytest and no step names the changed files. The fixtures are fragments joined with `base.ttl`, and what each one must report lives in a `CASES` table inside each `tests/test_shapes_*.py` module, not in the file name. The owner answered on 2026-12-22 how the gate should judge each kind of file.
- **Decision Drivers**:
  - **Business goal**: a pull request that breaks a Turtle file is stopped by a named CI step that lists the file and the rule
  - **Technical constraint**: the gate runs on the files the pull request changes, as `FR-015` states; one source of truth for what a fixture must report
  - **Quality attribute**: the gate and pytest can never disagree about a fixture
- **Considered Options**:
  1. Add `bible_ontology.validate_ttl`, run by a CI step: it takes the changed `.ttl` files from `git diff` against the pull request base, parses each, checks ontology files against all shapes files, checks shape files as well-formed SHACL, and judges each fixture against a shared table of expected results; move the `CASES` tables into one data module that the gate and the tests import
  2. Always validate every `.ttl` file, ignoring the diff
  3. Leave the checks to pytest and add a step that only parses the changed files
- **Decision**: Adopt option 1. A fixture is run with its folder's `base.ttl` on the shapes file of that folder and its result is compared with the shared table; a changed fixture with no entry in the table fails the gate, and so does a fixture whose result differs. The tests import the same table so the two cannot drift. `--all` checks every file by hand. The step is added to the workflow after pytest, in the order fixed by `config.yaml` (`quality.ci_gate_order`). Nothing is uploaded.
- **Consequences (Positive)**: The CI log names each changed file and the rule it broke; one table decides what a fixture must report.
- **Consequences (Trade-offs)**: The `CASES` tables move out of the test modules; a new fixture needs its table entry in the same pull request.
- **Mitigation**: the existing shape tests keep running against the moved tables, so no case is lost; a test counts the cases before and after the move.
- **Rejected Options**: Option 2 is slower and goes beyond `FR-015`; option 3 would not check what each fixture must report.
- **Traceability**: `FR-015`; WI-020
- **External Docs**: https://www.w3.org/TR/shacl/

### `adr-028`: DeepSeek suggestions for ambiguous name matches, kept separate and labelled

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: 599 of the 2,208 matched Nave's headings have several TIPNR candidates (`adr-012`, `adr-023`; the real run of WI-019). The deterministic rule keeps every candidate marked ambiguous and may not use verse overlap. The owner decided on 2026-12-22 to use DeepSeek to disambiguate, with the key in the local `.env` as `LLM_API_KEY`, to send each heading with the first lines of its Nave's entry and the TIPNR description of each candidate, and to keep the answers as labelled suggestion claims. The owner also allowed reading `.env` for this and asked for the `CLAUDE.md` rule to say so.
- **Decision Drivers**:
  - **Business goal**: fewer headings left with several candidates, without losing the audit trail
  - **Technical constraint**: no identity is asserted (`adr-012`); AI output stays separate, labelled and removable (`adr-013`); no secret value is printed, logged, cached or committed
  - **Quality attribute**: a run that is stopped resumes, and every answer is saved so nothing is paid for twice
- **Considered Options**:
  1. `python -m bible_ontology.disambiguate` asks DeepSeek once per ambiguous heading, validates that every pick is one of the heading's candidates, saves each answer, and writes each pick as a separate `NameMatch` claim marked AI-suggested with model, date and reason, in its own shard; the deterministic claims stay unchanged
  2. Write the answers to a worksheet only, for the owner to review before anything enters the graph
  3. Replace the ambiguous claims with the model's pick
- **Decision**: Adopt option 1, as the owner chose on 2026-12-22. What is sent per heading is the heading, the first lines of its Nave's entry without verse references, and for each candidate its kind, section and TIPNR short descriptions, with the candidate named c1, c2, ... instead of its tag (a TIPNR tag holds the verse of its first occurrence); nothing about the owner or the repository. The call is `https://api.deepseek.com/chat/completions` with the model `deepseek-flash` (an option), temperature 0 and a JSON answer `{"picks": [candidate ids], "reason": text}`; an empty list means none of them. A pick outside the candidates is rejected and listed. The script loads `LLM_API_KEY` itself, from the environment or the local `.env`, and never prints it. Answers are saved one per heading under `build/` so a stopped run resumes and a rerun costs nothing; a bar shows progress; `--limit` runs a trial and `--dry-run` sends nothing. The claims use the AI properties of `adr-013` and a new `method` value `ai-suggested`, with a shape that requires model, date and reason. Nothing is uploaded to Hugging Face.
- **Consequences (Positive)**: Ambiguous headings get a reviewable suggestion; the graph can drop every suggestion without touching another arc; each answer is cached.
- **Consequences (Trade-offs)**: An outside service sees Nave's and TIPNR text (Nave's is public domain, TIPNR is CC BY 4.0); the answers can be wrong and a rerun on another model date can differ; the repository holds a new use of a secret.
- **Mitigation**: A suggestion is never identity and is marked AI-suggested with its reason; a pick outside the candidates is rejected; the cache and the reports hold tags and reasons, never the key; the release manifest lists the shard as AI-written.
- **Rejected Options**: Option 2 delays the use of the answers the owner asked for (the claims can still be reviewed afterwards); option 3 hides the candidates and the audit trail that `adr-012` relies on.
- **Traceability**: `FR-012`, `FR-017`, `FR-021`, `FR-022`; WI-027
- **External Docs**: https://api-docs.deepseek.com/

### `adr-029`: Psalm titles and subverses stay out of the graph

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Context**: TIPNR has 166 references to verse 0 (Psalm titles, in 101 psalms) and TVTMS has 63 rows on verse 0, 48 subverse cells and 39 subverse rows (for example 1 Kings 18:33a). A passage is a book, chapter and verse between 1 and 999 (`adr-007`), so none of them is a passage today, and the conversion reports already list each with its reason (`adr-025`). The owner chose on 2026-12-22, from the options in chat, to keep them out.
- **Decision Drivers**:
  - **Business goal**: no claim that says more or less than the source says
  - **Technical constraint**: the passage model and its ordinals stay as they are; nothing is dropped silently (FR-014)
  - **Quality attribute**: the graph stays small and checkable
- **Considered Options**:
  1. Keep them out and state it; the reports stay the record
  2. Add verse 0 as a title passage
  3. Map a title and a subverse to the whole verse that holds it
  4. Model both a title passage and a subverse part
- **Decision**: Adopt option 1. A reference to verse 0 or to a subverse is not written as a passage, an occurrence or an alignment; the converters list it in the report with its reason, and no claim points at a wider passage in its place. The 13 TIPNR name forms found only in titles stay as warnings (`adr-020`).
- **Consequences (Positive)**: No ontology, shape or converter change; no claim with false precision.
- **Consequences (Trade-offs)**: Some names and alignments are missing from the graph: 166 TIPNR references and the TVTMS rows on titles and subverses.
- **Mitigation**: The reports list every one, so a later decision to model them can start from the list; a new ADR would be needed.
- **Rejected Options**: Option 2 and option 4 change the passage model, its shapes and both converters for about 400 references; option 3 makes a claim point at more text than its source gives.
- **Traceability**: `FR-014`; WI-028

### `adr-030`: Matching geocoded places to TIPNR places by name and by DeepSeek with Wikidata aliases

- **Status**: Accepted
- **Proposed on**: 2026-12-22
- **Approved by**: gamug
- **Approved on**: 2026-12-22
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `adr-022` joins a geocoded place to a TIPNR place by exact tag, and the real run joins 387 of 1,342 geocoded places. A tag holds the verse of the first occurrence, so the same place can carry another tag in each source. The report lists 955 geocoded places and 619 TIPNR places with no partner. Of the 955, 665 have exactly one unjoined TIPNR place with the same name before the `@`, 71 have two or more, and 219 have none (many of those have no tag at all). The owner decided on 2026-12-22, in chat, to use DeepSeek for the geocoding matches too, to ask it only about the ambiguous and unmatched places, to send the place name, its types, its verse references and the TIPNR candidates, and to add a web search for the places with no same-name candidate, limited to a free source that needs no key.
- **Decision Drivers**:
  - **Business goal**: more geocoded places reach their TIPNR place, without asserting identity
  - **Technical constraint**: `adr-012` (a name match is never identity), `adr-013` and `adr-028` (AI output is labelled and separate), `adr-014` (no OpenStreetMap-derived value enters the graph), and no secret printed
  - **Quality attribute**: every step resumes, every answer and every web reply is saved, and a rerun costs nothing
- **Considered Options**:
  1. Same-name pairs become deterministic place-match claims; DeepSeek picks among the candidates for the ambiguous places; for the places with no same-name place, Wikidata aliases supply candidates and DeepSeek picks among them
  2. Ask DeepSeek about all 955 places
  3. Use a paid search API for the places with no same-name place
- **Decision**: Adopt option 1, as the owner chose. (1) A new claim `PlaceMatch` links a geocoded place (its OpenBible place id) to a TIPNR place, with method `name-match` for a single same-name candidate and `ai-suggested` for a model pick, in the same shape rules as `NameMatch`; the geocoded side is a node `<base>id/geocoded-place/<id>` that is the claim's subject, with the id kept as `geocodedPlaceId`, and the TIPNR side is `placeMatchTarget`; each carries its Source, and a model pick carries `aiGenerated true`, the model, the date and the reason. No identity is asserted. A TIPNR place matched by several geocoded places is reported, not prevented, because OpenBible splits one place into several ids. (2) What is sent to DeepSeek per geocoded place is its name, its type list, at most 10 of its verse references as book-chapter-verse, and for each candidate the TIPNR name, short description and verse references, the candidate named c1, c2, ... ; no coordinate, no Wikidata identifier, no modern-place text, no image. The call, the JSON answer and the key handling are those of `adr-028`. (3) For a place with no same-name candidate, the script asks the Wikidata API (`https://www.wikidata.org/w/api.php`, no key) for the labels and aliases of the place's Wikidata identifier when the geocoding data gives one, and otherwise for a search by the place name; it sends only that identifier or name and a client name that holds no personal detail. A TIPNR place whose name equals an alias is a candidate, and DeepSeek then also sees the Wikidata label and description. A place with no candidate stays unmatched and is reported. Wikidata replies are saved under `build/` so a rerun does not ask again. Coordinates that come from OpenStreetMap stay refused (`adr-014`). Nothing is uploaded to Hugging Face.
- **Consequences (Positive)**: Up to 955 places can reach a TIPNR place with an audit trail; the AI picks can be dropped without touching the deterministic claims.
- **Consequences (Trade-offs)**: Two outside services see place names (Wikidata) and TIPNR and geocoding text (DeepSeek); the aliases can lead to a wrong candidate; a place whose Wikidata entry lacks the TIPNR name stays unmatched.
- **Mitigation**: Picks are labelled, never identity, and limited to the candidates; the reports list every unmatched place with its reason; a new source or search service needs a new ADR.
- **Rejected Options**: Option 2 pays for 665 pairs that the name already settles; option 3 needs a new key and a new third party that the owner has not approved.
- **Traceability**: `FR-023`; WI-029, WI-030
- **External Docs**: https://www.wikidata.org/w/api.php; https://api-docs.deepseek.com/

### `adr-031`: Tiered agents under a Manager, at least two review rounds, and resumable long processes

- **Status**: Accepted
- **Proposed on**: 2026-12-23
- **Approved by**: gamug
- **Approved on**: 2026-12-23
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: Every task here has run as one pull request with two commented review rounds and helper agents, but all agents ran on the session model, the same agent that wrote the code also designed it, and nothing in the constitution states the pattern. Long conversions have needed progress bars and resumable state. The owner wants cheaper models for work that needs little thinking and stronger ones for critical decisions, with cost reduction first and code quality second.
- **Decision Drivers**:
  - **Business goal**: lower cost per task without lowering code quality
  - **Technical constraint**: the constitution's rules on approval, ADRs and `CLAUDE.md`; provider-agnostic wording; some clients do not let a subagent start agents
  - **Quality attribute**: every long process resumes and shows progress; every decision the documents leave open is asked, not guessed
- **Considered Options**:
  1. Keep one session model for all agents and the Designer role as it is
  2. A Manager on the strong tier runs the design of each Work Item and uses agents as tools, choosing a tier per subtask, with cheap and medium agents for the rest
  3. Fixed tiers per role with no Manager
- **Decision**: Adopt option 2, as the owner chose in the interactive session of 2026-12-23. (1) Every task is its own branch and pull request with at least two commented review-and-fix rounds; it merges when CI is green and the last round has no blockers. (2) Roles: Reader, Manager, Developer, Reviewer, and the main session as coordinator. (3) Tiers `cheap`, `medium` and `strong`; for this repository cheap is Haiku 5.5, medium is Sonnet 5.5 and strong is Opus 5.5. (4) The Manager runs the design of each Work Item and joins the last review round of each non-trivial task; the plan marks trivial tasks, which skip the Manager. (5) The main session makes the Manager's agent calls when the client lacks nested agents. (6) When two designs meet the requirements the cheaper wins, and quality is not traded for cost. Escalate one tier after a second failed fix, and log role, tier, tokens, blockers and nits per agent in each pull request. (7) Idempotency and resume are mandatory, not desirable, for every process that can run longer than a minute (the processes that need a progress bar): a rerun continues from atomic per-chunk state, skips finished work and gives the same output; such a process is not accepted without both. (8) Open decisions are asked in an interactive session. (9) A finished Work Item moves from `.sdd/TASKS.md` to `.sdd/CHANGELOG.md` in its last pull request. The rules are recorded in the constitution section "Agent workflow", rendered from `config.yaml`. Idempotency and resume apply now, including to WI-021 and WI-022, and add to `adr-026`'s progress bar rule. Tier assignment and the Manager are tried from WI-023 planning; WI-021 and WI-022 keep the earlier single-agent pattern. The role-to-tier table lives in the constitution section.
- **Consequences (Positive)**: Cheaper reading and first-round reviews; strong thinking only where a decision is critical; the pattern is written down and checkable; the cost log lets the owner compare pull requests before and after the trial.
- **Consequences (Trade-offs)**: More agent runs per Work Item; a weak cheap agent can miss a defect; a wrong Manager breakdown is inherited by every task of the Work Item.
- **Mitigation**: Reviewers run mutation checks; the later review rounds run on the medium tier; the Manager checks the code against the design in the final round; a stuck agent escalates after two failed fixes; the tier mapping lives in one place and the trial can be reversed with a new ADR.
- **Rejected Options**: Option 1 keeps the cost; option 3 cannot match the tier to the difficulty of each subtask.
- **Traceability**: `FR-001`; constitution section "Agent workflow"
- **External Docs**: N/A

### `adr-032`: Faster CI: cancel superseded runs, skip the full suite for document-only changes, run pytest in parallel

- **Status**: Accepted
- **Proposed on**: 2026-12-23
- **Approved by**: gamug
- **Approved on**: 2026-12-23
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: The CI job of `adr-027` runs the whole suite (726 tests) on one core, about 6.5 minutes per run, and every push to a pull request starts a new run while the older one keeps going. Each task has at least two review-and-fix rounds, so a pull request pays for the suite several times, and a merge pays once more on `master`. The owner asked on 2026-12-23 for three changes and said the parallel one needs an amendment of the CI gate: cancel runs that a newer push has made pointless, skip the full suite when a change touches only documents, and run the tests in parallel. A trial run of the suite with `pytest-xdist` on 4 workers passed (726 tests) in 3 minutes 54 seconds, against about 7.5 minutes on one core.
- **Decision Drivers**:
  - **Business goal**: shorter waits for each review round without lowering the gate
  - **Technical constraint**: the gate order of `adr-027` and `config.yaml` (`quality.ci_gate_order`) does not change; a new development dependency needs the owner's approval; the tests must stay independent of each other
  - **Quality attribute**: a doubt always runs the full suite; `master` is always fully checked
- **Considered Options**:
  1. Add a `concurrency` group that cancels the older run of a pull request, a scope step (`bible_ontology.ci_scope`) that lets a documents-only pull request run only the tests that read documents, and `pytest-xdist` with `-n auto` for the full suite
  2. Only the `concurrency` group and the scope step, with no new dependency
  3. Split the suite with markers so slow real-data tests run only before merge
- **Decision**: Adopt option 1, as the owner decided on 2026-12-23. (1) `validators.yml` gets `concurrency` with the group `validators-<ref>` and `cancel-in-progress` true only for `pull_request` events, so runs on `master` are never cancelled. (2) A step `Scope of the change` runs `python -m bible_ontology.ci_scope --base origin/<base>` and writes `docs_only=true` only when every file the pull request touches is a Markdown file or `config.yaml`; with no changes, no base, an unknown base or any other file it writes `docs_only=false`, and a push to `master` never passes a base. A documents-only pull request runs `ruff check`, `ruff format --check`, the SHACL step and gitleaks as before, and in place of the full suite only `tests/test_markdown_format.py`, `tests/test_validate_config.py`, `tests/test_validate_discovery.py`, `tests/test_workflow_order.py` and `tests/test_ontology_*.py`, the tests that read those documents. (3) `pytest-xdist` is added as a development dependency and the full suite runs as `uv run pytest -q -n auto`; `commands.ci_test` in `config.yaml` says so, and `commands.test` (the local command) stays `uv run pytest`. The gate order of `adr-027` and `quality.ci_gate_order` is unchanged. Nothing is uploaded.
- **Consequences (Positive)**: A fix pushed after a review no longer waits behind the run it replaces; a documents-only pull request runs its 124 document tests in about 13 seconds on the owner's machine; the full suite takes about 4 minutes instead of 7.
- **Consequences (Trade-offs)**: One more development dependency; a test that depends on another test's files would fail under parallel runs; a documents-only pull request that changes a document read by a test outside the list above would pass until the merge to `master` runs the full suite.
- **Mitigation**: The trial run passed on 4 workers; the full suite always runs on `master` and on every pull request that changes any other file; a test of the workflow pins the three changes, and a test of `ci_scope` pins what counts as a document; a test that comes to read a new kind of document is added to the documents-only list of the workflow in the same pull request.
- **Rejected Options**: Option 2 leaves the single-core run; option 3 needs markers on every test and a second place to run them.
- **Traceability**: `FR-015`; amends `adr-027`
- **External Docs**: https://pytest-xdist.readthedocs.io/en/stable/

### `adr-033`: Short review rounds: a bounded number of mutation checks, a fresh Reviewer per pull request

- **Status**: Accepted
- **Proposed on**: 2026-12-23
- **Approved by**: gamug
- **Approved on**: 2026-12-23
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `adr-031` requires at least two commented review rounds per pull request and says the Reviewer runs mutation checks, with no limit. Review rounds took 8 to 13 minutes each, a task needed 20 minutes or more to be approved, and a Reviewer reused across pull requests grew its context to about 190,000 tokens, which slowed every step. The owner asked on 2026-12-23 to apply the change written in `agent-change.md` so the review step is more fluid. The change does not alter how many rounds a pull request needs.
- **Decision Drivers**:
  - **Business goal**: shorter review rounds without losing the checks that find real defects
  - **Technical constraint**: `adr-031` (rounds, roles and tiers stay as they are); a governance change needs an ADR and the owner's approval
  - **Quality attribute**: every review has a bounded time and a bounded report
- **Considered Options**:
  1. Add a rule to the Agent workflow section that bounds the mutation checks and the Reviewer's reading, and starts a new Reviewer session for each pull request
  2. Leave the rounds open-ended and rely on the coordinator to stop slow reviewers
- **Decision**: Adopt option 1, as the owner decided on 2026-12-23. The Agent workflow section of the constitution gets a rule: in each review round the Reviewer runs at most five mutation checks aimed at the changed lines (on a copy of the code outside the repository that imports its own source: break the code, confirm a test fails, restore the copy; a surviving mutant becomes a test), with no background process left and the repository's working tree clean. For each mutant it runs only the tests that cover the changed code and runs the full suite at most once per round. It reads the pull request's diff, aims to finish in a few minutes, runs no probe script beyond a one-line reproduction, and reports in about 200 words (blockers, nits, what was checked). Each pull request gets a new Reviewer session; later rounds of the same pull request may reuse it. The coordinator puts these limits in every review prompt and stops only the processes its own session started. The number of rounds, the tiers and the roles of `adr-031` are unchanged. Constitution version 1.1.2.
- **Consequences (Positive)**: Shorter and more predictable rounds; a small context for each Reviewer; a report that fits in one screen.
- **Consequences (Trade-offs)**: At most five mutants can miss a weak test that a longer run would find; a new session per pull request re-reads what the diff does not show.
- **Mitigation**: The five mutants aim at the changed lines, a surviving mutant becomes a test, the full suite runs once per round, and round 2 and later run on the medium tier.
- **Rejected Options**: Option 2 keeps the 8 to 13 minute rounds.
- **Traceability**: `FR-001`; amends `adr-031`
- **External Docs**: N/A

### `adr-034`: The release manifest is a JSON file with an unset dataset revision until the upload

- **Status**: Accepted
- **Proposed on**: 2026-12-23
- **Approved by**: gamug
- **Approved on**: 2026-12-23
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `FR-018` requires a manifest with attribution and licence records for every source, the pinned source versions and the published dataset revision. `adr-009` says the manifest lists every shard with its hash, `adr-013`, `adr-028` and `adr-030` say it lists the AI-written shards, and `adr-014` says it records the accepted risks. No document states the manifest's file format, and the dataset revision exists only after the upload that `FR-020` (WI-025) performs.
- **Decision Drivers**:
  - **Business goal**: a consumer can read which sources, licences and shards a release holds
  - **Technical constraint**: the output must be byte-identical on a rerun (`FR-016`); the upload belongs to WI-025
  - **Quality attribute**: nothing in the manifest is guessed
- **Considered Options**:
  1. JSON, written with sorted keys, with the dataset revision present and explicitly unset until WI-025 decides how CI records it
  2. TOML or YAML, with the same content
  3. A manifest written only by CI after the upload, attached to the release
- **Decision**: Adopt option 1, as the owner decided on 2026-12-23 (format: JSON; revision: field left unset until the upload). The manifest is `releases/<tag>.json`, built by `bible_ontology.manifest` from `sources.toml`, the finished shards of a build folder and a hand-kept `releases/metadata.toml` (the dataset id and the accepted risks, taken only from `adr-014` and `RSK-002`). It holds one record per source (name, version, licence, attribution, source URL, change note, input file hashes, triple count), one record per shard (path, bytes, SHA-256, AI-written or not, triple count), a total triple count (`triples` on each shard and source, `totalTriples` on the manifest), the accepted risks and the dataset revision, which is `null` until WI-025 records it. A check refuses a manifest with a missing source, a missing licence or attribution, a shard hash that does not match the file, or a source or total triple count that is not the sum of its shards. Amended on 2026-12-23 on the owner's chat instruction (approved by gamug): the manifest records the exact number of triples per source and in total, counted by parsing each shard with rdflib, never estimated from lines; the count is kept per shard in a sidecar file `<source>.triples.json` beside `<source>.done` (not in the `<source>.work/` folder, which `adr-019` removes) and is resumable, so a rerun skips a shard whose SHA-256 and rdflib version are unchanged. Amended on 2026-12-23 on the owner's answer in an interactive session (approved by gamug): when `--retrieval <folder>` is given, the manifest also holds a `retrieval` record for the dataset of `adr-035`: the repository `gamug/bible-ontology-retrieval`, the model name and revision, the vector dimension, the ranges file (JSON, the int8 ranges), the rows per class (only classes with rows, because an empty class has no file and no record) and the files (one Parquet file per non-empty class, the SQLite index and the ranges file) with their bytes and SHA-256. A manifest without `--retrieval` keeps its shape. `check` refuses an incomplete record (no model name or revision, dimension, rows, files, ranges file or index file entry), a file record whose row count differs from its class, a missing file, a hash or bytes mismatch, a wrong repository, a ranges file whose dimension differs from the record's, a class with no rows or with a name that is not letters only, and, when pyarrow is installed, a Parquet row count, vector dimension or vector type (int8) that does not match the record; without pyarrow it skips those last checks and says so in a note, never silently. The check returns its notes as a list and `write_manifest` prints them to stderr. The record fields were a proposal in `adr-035`; the owner approves them here.
- **Consequences (Positive)**: A format that machines and people can read, a byte-identical rerun, and no assumption about the upload.
- **Consequences (Trade-offs)**: A manifest committed before the upload has no revision; WI-025 must decide how the revision is recorded. Counting triples parses every shard, which is expected to take minutes on the real build instead of seconds (not yet measured).
- **Mitigation**: The field is explicit and the check says it is unset, so no consumer reads a missing revision as a published one; WI-025 amends this ADR if it changes the file after the upload.
- **Rejected Options**: TOML and YAML give a machine no benefit over JSON and need a writer that is not in the standard library; option 3 changes how `FR-018` says the repository includes the manifest.
- **Traceability**: `FR-018`, `FR-016`; WI-023
- **External Docs**: N/A

### `adr-035`: The retrieval dataset: selective dense vectors in Parquet and name and passage indexes in SQLite, published beside the graph dataset

- **Status**: Accepted
- **Proposed on**: 2026-12-23
- **Approved by**: gamug
- **Approved on**: 2026-12-23
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `FR-025` asks for a retrieval dataset so a consumer can run the hybrid GraphRAG pipeline without vectorising anything. The owner's design file `adr-015-hybrid-grag-retrieval.md` (untracked; its own header says Accepted; its number clashes with the existing `adr-015`) decides what is vectorised (AI-written descriptions `bo:descriptionText`, `bo:Topic` and `bo:SearchTopic` labels `bo:labelEn`, and the TBox terms: labels and comments of the `bo:` classes and properties), what is looked up without vectors (named entities and name forms through full-text search over `bo:labelEn`, `bo:translatedName`, `bo:originalText` and `bo:dStrong`; books and passages through `bo:usfmCode` and integer ranges on `bo:fromOrdinal` and `bo:toOrdinal`), and that `bo:Claim` and `bo:Source` are never vectorised. The constitution lists "vector store" and "SQLite build and index-builder" as excluded components; this ADR gives them a narrow meaning (see Decision).
- **Decision Drivers**:
  - **Business goal**: a consumer gets vectors and indexes ready to query, from the same release as the graph
  - **Technical constraint**: the repository holds no Bible text, no graph content and no server (`FR-005`, the constitution); the model runs on the owner's machine (6 GB GPU)
  - **Quality attribute**: nothing is guessed; every figure is measured or marked `not decided`
- **Considered Options**:
  1. Files only: Parquet for the vectors and one SQLite file for the indexes, built by scripts and published as files to a second dataset repository
  2. Parquet only, the consumer builds the full-text index
  3. One SQLite file with vectors as blobs
  4. Run a vector database or server in the repository
- **Decision**: Adopt option 1. Decided by the owner on 2026-12-23 in an interactive session: the repository `gamug/bible-ontology-retrieval`, private like `gamug/bible-ontology-graph`; Parquet for the vectors and SQLite for the indexes; the model `multilingual-e5-base`, 768 dimensions, int8 for the model parameters and for the output; the int8 model file downloaded from `Xenova/multilingual-e5-base` (already quantised, an ONNX file) and pinned by revision and SHA-256, never committed; the runtime is ONNX Runtime with its GPU build on the owner's 6 GB GPU, with a configurable batch size (this replaces the owner's first choice of `sentence-transformers` and PyTorch, which cannot load the ONNX file); the int8 output is calibrated from the corpus itself (per-dimension ranges computed over all rows of the dataset and stored in the dataset's manifest record, because a consumer needs them to scale its query vectors); each stored text is embedded with the prefix `passage: `; the constitution's two exclusions "vector store" and "SQLite build and index-builder" are removed (a separate constitution amendment: `config.yaml`, the rendered constitution and the hash-guarded `docs/PRODUCT.md`). The retrieval dataset holds (a) Parquet files with the row id, the IRI of the entity or term, the embedded text and its vector, for the three vectorised classes (AI-written descriptions, `bo:Topic` and `bo:SearchTopic` labels, TBox terms), (b) one SQLite file with the FTS5 name index and the book and passage ordinal index, and (c) a record in the release manifest of `adr-034` (files, bytes, SHA-256, rows, vector dimension, model and its revision, the int8 ranges). The Manager proposes, for the owner to change, these details: the manifest record fields, the FTS5 field list of the design file, and `query: ` as the prefix a consumer puts before its question (the usual convention of the e5 models, to be confirmed from the model card by TASK-123). The embedding packages are an optional dependency group, so CI and every test that does not embed never install them; the tests use a fake encoder. The vector step is idempotent and resumable per batch with a progress bar (constitution, "Agent workflow"). WI-032 builds the files and records them in the manifest; WI-025 uploads both datasets, so WI-025 depends on WI-032. Decided by the owner on 2026-12-23 in a second interactive session: layers of the int8 file that cannot run on CUDA fall back to the CPU and the step reports which ones and how many, never silently; the SQLite file is checked on a rerun by comparing the rows read back, not the bytes; the Parquet files are one per class (the Manager's proposal is now the decision); the AI-description class has no built shards yet, so WI-032 builds the classes that have rows, skips an empty class and reports it. Decided by the owner on 2026-12-23 for TASK-123: mean pooling over the non-padding tokens, then L2 normalisation of the float vector before the int8 scaling (the E5 convention, to be checked against the model card of the pinned file; the task stops and reports if the card says otherwise), and the optional packages `onnxruntime-gpu`, `tokenizers`, `huggingface_hub`, `numpy` and `pyarrow` in `pyproject.toml` and `uv.lock`. Amended on 2026-12-23 after the first run on the owner's machine (the owner asked the Manager to install what was missing): the driver there supports CUDA 12.8, so the group pins the CUDA 12 build `onnxruntime-gpu>=1.20,<1.23` and adds the `nvidia-*-cu12` wheels it loads (CUDA runtime, cuBLAS, cuDNN, cuFFT, cuRAND, NVRTC, nvJitLink), with no system-wide CUDA install; the probe measured 127 layers on the CPU (`MatMulInteger`, `DynamicQuantizeLinear`) and 634 on CUDA. Still not decided: (1) the measured CUDA fallback of the int8 file on the owner's machine, which the task reports before the real run, and (2) the byte size per vector with its Parquet overhead, which WI-031 measures and marks `not decided` until then.
- **Consequences (Positive)**: A consumer reads the vectors and indexes without a model or a server; the vectors are only for text with meaning, so the files stay small (`adr-015` design file).
- **Consequences (Trade-offs)**: A GPU, ONNX Runtime and a model download are needed on the machine that builds the dataset, not in CI; a second dataset repository to keep in step with the first; the retrieval layer (depth caps, ambiguity) stays the consumer's job.
- **Mitigation**: The embedding dependency is optional; the dataset records the model revision and the int8 ranges so a consumer can encode its query vectors the same way; WI-031 measures sizes before WI-032 builds.
- **Rejected Options**: Option 2 and option 3 make the consumer do work or read less easily; option 4 breaks the constitution's no-server rule.
- **Traceability**: `FR-025`, `FR-024`, `FR-020`, `FR-018`; WI-031, WI-032, WI-025
- **External Docs**: N/A

### `adr-036`: Release publishing: the owner stages the built files on a branch, a tag makes CI verify and promote them

- **Status**: Accepted
- **Proposed on**: 2026-12-23
- **Approved by**: gamug
- **Approved on**: 2026-12-23
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: `FR-020` asks for CI to upload the graph content and the retrieval dataset when a release is tagged, with a token held only in the CI secret store. CI cannot build the graph (hours of conversion and DeepSeek calls) or run the GPU, and the repository never holds graph content (`FR-005`), so CI needs another way to get the real built files.
- **Decision Drivers**:
  - **Business goal**: a tagged release publishes both datasets without the owner's laptop being part of CI
  - **Technical constraint**: the token is only in the CI secret store and the local `.env`; any upload needs the owner's explicit approval (`CLAUDE.md`)
  - **Quality attribute**: what is published is exactly what the committed manifest describes; nothing is guessed
- **Considered Options**:
  1. A `staging` branch in each Hugging Face dataset repository: the owner pushes the built files there, a tag makes CI verify them against the committed manifest and promote them to `main`
  2. A `staging/` folder on `main` that CI checks and moves
  3. Two extra staging repositories that CI copies from
- **Decision**: Adopt option 1, as the owner decided on 2026-12-23 in an interactive session. The owner pushes the built files to the `staging` branch of `gamug/bible-ontology-graph` and of `gamug/bible-ontology-retrieval` (a manual upload, each one with the owner's approval and their own token). The manifest `releases/<tag>.json` is committed to this repository by a pull request before the tag. CI runs only when the owner pushes a release tag (the tag is the approval), never on a pull request. It downloads the staging branches, refuses any file whose bytes or SHA-256 differ from the manifest or that the manifest does not list, runs the manifest `check` (including the retrieval record), validates the whole graph against the SHACL shapes, and only then merges `staging` into `main` of each repository. The commit id of each `main` right after the merge is the real dataset revision (the filled copy is uploaded after it as a later commit, so the revision names the data, not the copy): CI writes a copy of the manifest with `datasetRevision` filled in (the graph repository's commit id; the retrieval repository's commit id is recorded in its `retrieval` record) next to the data in each dataset repository and attaches it to the GitHub release; the committed manifest keeps `null` as the record before the upload. The release check refuses a `null` revision in the copy that CI publishes. Tests use a small invented sample dataset and a fake Hub client, never the real service. The Manager's choices, for the owner to change: the Hub client is one small module over `huggingface_hub` behind an interface so tests can inject a fake; CI installs `huggingface_hub` from a new small dependency group `publish` (the package is already approved in the group `retrieval`; the GPU packages are never installed in CI); the tag pattern is `v*`.
- **Consequences (Positive)**: The data never passes through GitHub; the token is used only by the tag workflow; the verification is the same code the owner can run locally; the owner approves each upload by pushing the files and then the tag.
- **Consequences (Trade-offs)**: The owner stages by hand before every release; an unverified staging branch can sit on the Hub (private repositories); a failed promotion of the first repository must not leave the second one promoted alone, so the task orders verify-all before promote-any.
- **Mitigation**: Verify both repositories before promoting either; a rerun after a failure promotes only what is not yet promoted (idempotent and resumable); the publish command without `--promote` only verifies and promotes nothing, which is the dry run.
- **Rejected Options**: Option 2 leaves unreleased content on `main` for a time; option 3 adds two repositories to keep.
- **Traceability**: `FR-020`, `FR-021`, `FR-025`; WI-025
- **External Docs**: N/A

### `adr-037`: A question-answering GRAG agent over the built graph and a local Bible file

- **Status**: Accepted
- **Proposed on**: 2026-12-24
- **Approved by**: gamug
- **Approved on**: 2026-12-24
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: The console chat of `FR-026` (`bible_ontology.chat`, `retrieval_search.Retriever`) finds the closest descriptions, topics, terms and names, but it only prints rows. The owner asked on 2026-12-24 for an agent that extracts features from a question, searches the knowledge graph and builds an answer as deep as possible. The design file `adr-015-hybrid-grag-retrieval.md` (untracked; its own header says Accepted; its number clashes with the existing `adr-015`) defines the four stages: parallel entry-point resolution, bounded traversal of the shortcut triples that carry `bo:chainable true`, explicit `bo:NameMatch` bridging that flags `bo:ambiguous true`, and post-retrieval evidence hydration of `bo:Claim` records (`bo:claimSubject`, `bo:claimPredicate`, `bo:claimObject`, `bo:backedBy`, `bo:marker`, `bo:descentKind`, `bo:votes`, `bo:score`, `bo:source`). The retrieval dataset of `adr-035` holds only the entry points (vectors and the names index), so stages 2 to 4 need the shortcut triples and claims, which exist today only in the built shards (`build/<source>/<kind>-NNNN.ttl`, with `<source>.done` and `<source>.triples.json` beside them). The graph holds no Bible text (`FR-005`), so a deep answer needs verse text from outside the graph; the owner put a local file `bible/rvg_2004.csv` (Reina Valera Gómez 2004, Spanish; columns `Verse ID`, `Book Name`, `Book Number`, `Chapter`, `Verse`, `Text`; a title and a copyright notice precede the header and forbid reproducing it for profit). Its `Book Number` 1 to 66 equals `bo:bookOrder` of the 66 books in `ontology/passage.ttl` (Génesis 1, Cantar de cantares 22, Apocalipsis 66), so a verse maps to the ordinal `bookOrder x 1000000 + chapter x 1000 + verse` of `bo:fromOrdinal`. `adr-028` and `adr-030` allow DeepSeek to receive only the source data they list; a user question, graph facts and verse text are new kinds of data, so this ADR extends them.
- **Decision Drivers**:
  - **Business goal**: an answer that is deep, grounded in graph facts and cited by book, chapter and verse, and honest about what is uncertain
  - **Technical constraint**: the repository stores no Bible text and no graph content (`FR-005`, the constitution); the key is never shown, logged or cached (`CLAUDE.md`); tests use invented data, no network and no real model
  - **Quality attribute**: nothing is guessed; an ambiguous name match is flagged, never merged (`adr-012`); a stage that finds nothing says so
- **Considered Options**:
  1. This design: DeepSeek for feature extraction and for the answer, a read-only graph loader over the built shards for stages 2 to 4, the existing `Retriever` for entry points, the owner's local Bible file for verse text
  2. A retrieval-only agent: no LLM, rules extract the features and the answer lists the facts and references (no verse text, no prose)
  3. No agent: keep the `FR-026` chat as it is
  4. The same agent but the graph facts are read from the Hugging Face dataset instead of the local shards
- **Decision**: Adopt option 1, as the owner decided on 2026-12-24 in an interactive session (approved by gamug). (1) The LLM is DeepSeek through `LLM_API_KEY`, with the client pattern of `disambiguate.py` (`load_key`, `deepseek`): the key is loaded from the environment or the local `.env` and never shown, logged, cached or committed. (2) Graph access is a new read-only loader over the built shards in `build/` (the shortcut triples, `bo:Claim`, `bo:NameMatch`, `bo:backedBy`, `bo:Source`); entry points still come from the existing `Retriever` (vectors) and its SQLite names index. The loader writes nothing under `build/` and uploads nothing. (3) Verse text comes from the owner's local file `bible/rvg_2004.csv`, read at run time; the folder `bible/` is added to `.gitignore` and is never committed, because the ontology stays version agnostic and the repository stores no Bible text; the agent maps `Book Number` to `bo:bookOrder` and cites book-chapter-verse. (4) The agent may send to DeepSeek the user's question, the graph facts (descriptions, claims, references, sources) and the verse text of the passages found; it never sends the key, `.env` or anything else. This extends `adr-028` and `adr-030`, whose lists apply to the conversion scripts and stay unchanged. (5) Depth follows `adr-015-hybrid-grag-retrieval.md`: parallel entry-point resolution (vector search over the descriptions, topics, search topics and TBox terms, the names index, and parsing of passage references in the question); a bounded breadth-first traversal of the shortcut triples restricted to the properties annotated `bo:chainable true`, with a visited set and a depth cap chosen by the consumer; explicit `bo:NameMatch` bridging between Nave's topics and TIPNR entities (`bo:claimSubject` and `bo:nameMatchTarget`), where a match with `bo:ambiguous true` is flagged and kept apart; hydration of the `bo:Claim` records of the collected triples with `bo:backedBy`, the qualifiers and the `bo:Source`. Then one LLM call writes the answer from the evidence bundle: grounded, cited by reference with the verse text, and it says what is uncertain (ambiguous matches, a stage that found nothing). Choices made by the Manager, not by the owner, listed so the owner can change them: (a) `bo:suggestedMaxDepth` has no value in the ontology, so the default traversal depth is 2 and the option `--depth` sets it (the ontology comment says a consumer enforces its own bound); (b) a cap on the evidence bundle (at most 60 facts and 40 verses, and about 24,000 characters) so a question does not send an unbounded text; (c) the loader builds a SQLite index under `.cache/graph` (git-ignored like `.cache/retrieval`) from the shards, one shard at a time so memory stays bounded, and records the SHA-256 and the `rdflib` version of each shard (the values `<source>.triples.json` already holds) so a rerun skips an unchanged shard (idempotent and resumable, with a progress bar); (d) the DeepSeek model is the option default of `disambiguate.py`, temperature 0 for the feature extraction and 0.3 for the answer; (e) the answer is in the language of the question; (f) the requirement has the priority `Could Have`; (g) the console command prints the answer and, with `--show-evidence`, the evidence bundle and the references, and writes nothing to disk except the SQLite index; (h) a single verse range read from the file is cut at 30 verses and the cut is told to the model, while the evidence bundle holds at most 40 verses in all (a range cap protects against one huge range, the bundle cap against many ranges); (i) three rows per class and five names from the `Retriever`, and at most 200 graph nodes in the traversal.
- **Consequences (Positive)**: A question gets a prose answer whose facts come from the graph, whose claims show their source and uncertainty, and whose verses are the owner's own text; the repository still holds no Bible text and no graph content; the traversal rules of `adr-010` and `adr-012` are respected.
- **Consequences (Trade-offs)**: The user's question, graph facts and verse text leave the machine for DeepSeek, so the question must not hold anything private; the first run builds an index from about 235 MB of Turtle shards (the size of `build/` on the owner's machine on 2026-12-24; the time and the index size are not measured yet); the file's notice forbids reproducing it for profit and its verses go to DeepSeek, a risk the owner approved on 2026-12-24; the answer quality depends on the model; the local file is Spanish, so a question in another language gets Spanish verse text.
- **Mitigation**: The command warns once on the console that the question, facts and verses are sent to DeepSeek; `--show-evidence` shows exactly what is sent; the LLM call is an injected function so every test runs offline with fakes; the loader refuses a missing folder or a shard that does not match its `<source>.triples.json` hash with a message that names the command that builds it; the folder `bible/` is git-ignored and a test checks it.
- **Rejected Options**: Option 2 gives no deep prose and no verse text; option 3 leaves the stages 2 to 4 of `adr-015-hybrid-grag-retrieval.md` unused; option 4 needs a network and an upload the owner has not approved.
- **Amendment (Proposed 2026-12-25, pending the owner's explicit acceptance)**: the owner decided on 2026-12-25 (decision 20 of `docs/design/grag-church.md` section 17) that extending the local index needs a line in this ADR first; this text is the Designer's proposal and is not Accepted. The local SQLite index of `graph_store` also keeps, from the same parse of the same shards, the `bo:latitude`, `bo:longitude`, `bo:confidence` and `bo:tipnrTag` of the `bo:Location` nodes and the `bo:describes` link of the `bo:AiDescription` nodes, never `bo:descriptionText`, so that the agent can give the coordinates of a place and tie a description hit of the retriever to the node it describes (WI-040, TASK-172). The index version changes, and the local cache is rebuilt shard by shard, resumable, with its progress bar (`adr-031`). The shards in `build/`, the conversion, the shapes and the published dataset do not change; the loader stays read-only over the same shards and writes nothing under `build/`; nothing new is sent to DeepSeek by this line (the coordinates are graph facts, and the description text stays out, decision 18 of that design). Until the owner accepts this line, TASK-172 and the tasks that depend on it (TASK-175 and TASK-177) do not start.
- **Traceability**: `FR-027`, `FR-026`, `FR-025`; WI-034, WI-033, WI-040 (the proposed amendment); extends `adr-015` (the design file), `adr-028` and `adr-030` for the data sent
- **External Docs**: N/A

### `adr-038`: A graph-navigating question-answering agent with Strands Agents

- **Status**: Accepted
- **Proposed on**: 2026-12-24
- **Approved by**: gamug
- **Approved on**: 2026-12-24
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: The `adr-037` agent answered 2 of the 13 owner validation questions (`validation/queries.txt`) well. Its fixed pipeline reads the verses the routing picks, not the ones the model needs: in the 144.000 question it found the right topic and still filled its 40 verse slots with GEN 8 and NUM 4. Numbers exist only as Spanish words in the local Bible file, and graph labels are English. The owner asked on 2026-12-24 for an agent that navigates the graph, pivoting on names, numbers and facts, built with Strands Agents and DeepSeek. The evidence and the checked facts are in `docs/design/grag-navigator.md`.
- **Decision Drivers**:
  - **Business goal**: answers that reach the passages the question is about, with citations of verses actually read and a plain list of what was not found
  - **Technical constraint**: no Bible text stored by the repository or written to disk by the agent; only the question, graph facts and verse text go to DeepSeek; tests are offline with invented data
  - **Quality attribute**: bounded steps and data per question; a traceable chain of tool calls
- **Considered Options**:
  1. A Strands agent loop over read-only graph and text tools, DeepSeek through the OpenAI-compatible model
  2. Improve the fixed pipeline: add text search and reverse topics as extra stages, keep two LLM calls
  3. A hand-written tool loop on `urllib` with no new dependency
- **Decision**: Adopt option 1, as the owner decided on 2026-12-24 in an interactive session (approved by gamug). The agent is a Strands Agents loop whose tools are the eight in `docs/design/grag-navigator.md` (`lookup_name`, `describe_node`, `node_passages`, `topics_for_passage`, `cross_references`, `read_verses`, `search_text`, `semantic_search`), all read-only over the built graph index and the owner's local Bible file; the LLM is DeepSeek through `LLM_API_KEY` as in `adr-037`; the loop is wrapped by our own session object that enforces the budget and a duplicate-call guard. The owner's decisions, numbered as in `docs/design/grag-navigator.md` section 10 (eleven, of which the ninth is still open): (1) the requirement is `FR-027`, extended with new acceptance criteria, and `AC-FR027-01` stays intact; (2) Strands Agents is an optional dependency group named `agent`, imported only by one module, not a base dependency; (3) one CI job installs the group `agent` for the scripted-model test; (4) the old pipeline stays the default of `ask` until the 13-question run passes at least 10, then the default switches and a later Work Item removes the old one, and the navigator is `--agent navigator`; (5) the budget starts at 14 tool calls, 120 verses and 60,000 input tokens per question, and the actual use per question is recorded in the run files; (6) the DeepSeek model id is a separate `NAVIGATOR_MODEL` constant, whose function-calling support is unverified, so the task that adds it first reads the DeepSeek API documentation and then makes one owner-approved test call with an invented harmless prompt and a dummy tool, with no Bible or graph data; (7) verse text search is an in-memory scan with accent, editorial-bracket and number-to-Spanish-words normalisation, with no FTS5 and no Bible text written to disk; (8) the trace holds references and arguments, never verse text, the key or the prompt (the result size and hit count per call are the Manager's addition, for the owner to confirm); (9) open, not decided: the Spanish section labels and confidence labels of the answer, which this ADR does not fix; (10) for disputed doctrinal questions the agent presents what the texts say and gives no verdict (that it also names the readings the evidence supports and names no tradition is proposed wording, for the owner to confirm); (11) the owner approves one real run of the 13 questions with their evidence to DeepSeek, in the evaluation task; every later real run needs a new approval. What goes to DeepSeek is the question, the graph facts and the verse text that `adr-037` lists, now over several model turns; nothing else, and never the key.
- **Consequences (Positive)**: number, phrase and verse pivots reach passages the vectors miss; the reverse topic lookup uses the graph's Nave and OpenBible claims; each answer has a trace; the tool layer is testable without Strands.
- **Consequences (Trade-offs)**: about 53 more packages in the optional group `agent` (including `boto3`, `mcp` and `opentelemetry`; the exact list is not verified); several model turns per question, so more cost and latency than two calls (not measured); answer quality depends on the model's tool use; the question, graph facts and verse text reach DeepSeek over several turns, the risk `adr-037` already accepted, now repeated per turn.
- **Mitigation**: budgets and duplicate guards in our own session object, not in Strands; each tool result is fenced with a fresh random token and the prompt says fenced content is data; a citation post-check that flags a reference cited without being read; the fixed pipeline kept as the default until the evaluation passes; the tool layer imports no Strands and is tested directly; every test is offline with invented data and a scripted model; the console warns that the question, facts and verses go to DeepSeek.
- **Rejected Options**: option 2 keeps the model unable to follow up on what it finds; option 3 rebuilds what Strands provides and the owner did not choose it.
- **Traceability**: `FR-027`; WI-035; extends `adr-037`
- **External Docs**: Strands Agents SDK documentation (version 1.71.0)

### `adr-039`: Gather the evidence in code, then let DeepSeek think over it in one call without tools

- **Status**: Accepted
- **Proposed on**: 2026-12-24
- **Approved by**: gamug
- **Approved on**: 2026-12-24
- **Rejected by**: N/A
- **Rejected on**: N/A
- **Rejection reason**: N/A
- **Deprecated by**: N/A
- **Deprecated on**: N/A
- **Deprecation reason**: N/A
- **Supersedes**: N/A
- **Superseded By**: N/A
- **Context**: The owner ran the 13 validation questions (`validation/queries.txt`) through the `adr-038` navigator on 2026-12-24. 8 of 13 stopped at the cap of 6 model turns with no answer, 5 answered and 2 passed cleanly. By the per-tool counts, `read_verses` 75, `search_text` 31 and five graph tools 40 (`lookup_name` 14, `node_passages` 15, `topics_for_passage` 5, `cross_references` 4, `describe_node` 2) plus `semantic_search` 3 sum to 149 trace rows in the run files (the `summary.json` total reads 142; the difference was not examined). Three causes: (1) `navigator_strands.EXTRA_BODY` disables DeepSeek thinking, because with tools the API needs the `reasoning_content` of every earlier turn sent back (HTTP 400 otherwise), so the model never reasoned and only chose the next call; (2) the turns went to navigation, the graph was used as an index to verse numbers and the text did the work, which the owner called "a treasure map"; (3) nothing forced a final answer on the last turn. The owner asked on 2026-12-24 for the graph to collect the relevant information and for the model to think over those chunks. The DeepSeek documentation read on 2026-12-24 (`guides/thinking_mode`, `api/create-chat-completion`, `quick_start/pricing`) says thinking is on by default, is set with `thinking: {"type": "enabled"}`, returns `reasoning_content` beside `content`, and without tools `reasoning_content` need not be sent back (it is ignored if sent). The design and the checked graph facts are in `docs/design/grag-thinking.md`.
- **Decision Drivers**:
  - **Business goal**: an answer that reasons over the passages and graph facts the question is about: what the texts say, what they do not say, the readings that exist, a corrected premise, and text kept apart from interpretation
  - **Technical constraint**: no Bible text stored by the repository or written to disk; only the question, graph facts, verse text and the fixed prompt go to DeepSeek; tests are offline with invented data and fakes; the key is never shown
  - **Quality attribute**: a bounded, deterministic and traceable gather; a fixed number of model calls per question, so cost and latency are known in advance; no stop without an answer
- **Considered Options**:
  1. Gather then think: code collects the evidence chunks (graph facts and the verse text they point to, plus text and semantic hits) with the eight `adr-038` queries called as plain functions in a fixed order and budget, then one DeepSeek call with thinking enabled and no tools writes the answer, then code checks the citations
  2. Keep the Strands loop of `adr-038` and enable thinking (sending `reasoning_content` back each turn), force an answer on the last turn and raise the turn cap
  3. An iterative gather and think loop: several thinking calls, each one may ask code for more evidence
- **Decision**: Proposed, for the owner to decide: adopt option 1 as a new path of the agent, `ask --agent thinking`, evaluated in place of the navigation loop of `adr-038`; the pipeline stays the default of `ask` under `adr-038` decision 4. This ADR extends `adr-038` and does not supersede it; `adr-038` is not edited, and a later supersession, when a Work Item removes the navigator, is the owner's call (`docs/design/grag-thinking.md` open decision 8). Stage 1, gather (code, no model call): the question is turned into pivots (references, numbers, quoted phrases, capitalised names, content words and their short n-grams); the pivots reach the graph through `lookup_name`, `search_text`, `semantic_search` and a name bridge through the text (a Spanish name is searched in the verse text and the persons that `bo:occursIn` the hit verses are counted, which turns the Spanish form of Moses into the English node without a translation table); the graph then collects the related facts and passages with `topics_for_passage`, `node_passages`, `describe_node` and `cross_references`; the passages are ranked by how many routes reach them and read with `read_verses`. Stage 2, think: one DeepSeek call with `thinking` enabled, `reasoning_effort` `high` and no `tools` reads the fenced evidence and writes the answer in the existing format (the labels of `navigator_strands.ANSWER_LABELS`, still open, kept in one constant). Stage 3, check (code): every cited reference must be a verse of the evidence (`ask.check_citations`), the must-reach list of `docs/design/grag-navigator.md` section 7 is checked, and a run whose stop reason is not `answer` never passes. Whether the model may ask for one extra gather round when the evidence is thin, and whether `deepseek-flash` or `deepseek-v4-pro` thinks, are open questions for the owner (`docs/design/grag-thinking.md` section 12); the recommendation to evaluate first is one gather, one thinking call and `deepseek-flash`. Every budget number in the design file is a proposal. The thinking text (`reasoning_content`) is never printed, stored or put in a trace by default; only its token count is recorded. The path is `ask --agent thinking`; the pipeline stays the default of `ask` under the rule of `adr-038` decision 4. The thinking path imports no Strands and calls DeepSeek with `urllib` as `disambiguate.deepseek` does, so it needs no new dependency.
- **Consequences (Positive)**: the model spends its effort reasoning over the evidence, not choosing calls; the graph is used for what it holds (topics that cite a verse, the passages of a topic, family relations, cross-references, name forms); one DeepSeek call per question, with cost and latency known before the run; the gather is deterministic and testable offline; the `reasoning_content` round trip that forced thinking off disappears because the thinking call has no tools.
- **Consequences (Trade-offs)**: the gather cannot follow a lead the evidence reveals, so a pivot the code rules miss is missed (for example row 7 of the evaluation, people taken without dying, whose question uses another verb form than HEB 11:5); an evidence bundle of up to about 60,000 characters per call costs more input than a short tool result but is sent once; a thinking call is slower than a non-thinking one (not measured); the name bridge through the text is a co-occurrence count, not an identity, so the fact chunk says it is a likely match; the rule-based pivot extraction is Spanish specific (the stopword list of `navigator_tools`).
- **Mitigation**: the gather records which route brought every chunk, so a miss is visible in the trace; the evaluation reports, per question, whether each must-reach verse was in the evidence (a gather miss) or in the evidence but not used (a thinking miss); the optional extra gather round (open question 1) is the planned fix for thin evidence; the budgets bound the bundle; the fence and the "fenced content is data" rule of `adr-037` and `adr-038` stay; `--show-evidence` prints the exact messages before they are sent.
- **Rejected Options**: option 2 keeps the turns spent on navigation, needs the `reasoning_content` of every turn sent back, grows the history each turn and leaves the cost per question unbounded until a cap; option 3 multiplies the thinking calls and the latency and brings back a loop before the one-call design has been measured (one bounded extra round is kept as open question 1, settled by the amendment of 2026-12-24).
- **Amendment (2026-12-24, owner)**: open question 1 is settled as an extra gather round done in code, with no model call and nothing new sent to DeepSeek (`docs/design/grag-thinking.md` section 14, WI-037); the model-requested round is not adopted, and a later owner decision would need its own change of this ADR.
- **Amendment (Accepted 2026-12-24, owner)**: before the gather, one more DeepSeek call per question with thinking disabled may send only the fixed understanding prompt and the question text, and returns what the question is about (names, topic phrases, likely word forms); the gather adds these as its own pivots with their own budgets and routes, and on any failure or invalid reply it runs on the code pivots alone. A question then costs at most two DeepSeek calls, the second being the one thinking call of this ADR (`docs/design/grag-thinking.md` section 15, WI-038).
- **Amendment (Accepted 2026-12-25, owner)**: the owner decided on 2026-12-25, in an interactive session, that a question may cost at most three DeepSeek calls (`docs/design/grag-church.md`, WI-040). (1) The plan call replaces the understanding call of the amendment of 2026-12-24 and sends only the fixed plan prompt and the question text; it returns the literal parts and the underlying themes of the question (layer, kind, reason, names, topic phrases and likely word forms) and never a Bible reference; its thinking field and model are the open decision 2 of that design; on any failure or invalid reply the gather runs on the code pivots alone. (2) The one thinking call of this ADR sends the fixed thinking prompt, the question, the texts, layers and kinds of the validated parts, the answer-language name, the fence token and the fenced evidence (graph facts and verse text, as `adr-037` lists them); it is not made when the evidence is empty. (3) A clarification call with thinking disabled is made only when the evidence is empty or the answer marks a literal part as not found; it sends only the fixed clarification prompt, the question, the part texts with their layer, kind and coverage, the answer-language name and at most 12 graph topic labels with their kinds, and no verse text; on any failure code builds the list from the same labels. No call sends tool schemas, anything else from the repository or the key. The part texts are model output derived from the question and the topic labels are graph facts, so no call sends a new kind of data beyond `adr-037`. The `CLAUDE.md` sentence on what goes to DeepSeek must be updated by the owner to name this ADR and its amendments.
- **Traceability**: `FR-027`; WI-036, WI-037, WI-038 and WI-040 (the amendments); extends `adr-037` and `adr-038` (the eight queries, the fence, the citation check, the data sent to DeepSeek)
- **External Docs**: https://api-docs.deepseek.com/guides/thinking_mode, https://api-docs.deepseek.com/api/create-chat-completion, https://api-docs.deepseek.com/quick_start/pricing (read on 2026-12-24)
