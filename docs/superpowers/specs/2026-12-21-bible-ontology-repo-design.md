# Bible ontology repo: scope and SDD workflow (brainstorm design)

Date: 2026-12-21. Status: approved; amended during discovery (see Amendment 1). This is the input to `sdd-init` discovery (WI-001), not a replacement for `docs/PRODUCT.md`.

## Amendment 1 (discovery, 2026-12-21)

The graph content (all nodes and arcs) is large and is **not** committed to this GitHub repository. It is published to the owner's Hugging Face dataset repository (id to be defined) from CI with a repository secret; this repository holds the ontology, shapes, scripts, small fixtures, coverage reports, and release manifests. A local `.env` holds `HF_TOKEN` and is git-ignored; it must never be read, printed, or committed. This supersedes every statement below that places graph content in this repository. See `docs/PRODUCT.md` (`adr-006`).

## Intent

Evangeliza (a Spanish-language Bible study Android app) needs an offline knowledge graph (FR-050, WI-040, `adr-018` in that project). This repo is where that graph is **designed and stored**. Evangeliza consumes it elsewhere; nothing here runs inside the app.

## What lives in this repo

- The **ontology** in Turtle (`.ttl`): classes, properties, constraints.
- **SHACL shapes** that validate the content.
- The **graph content**: every node and arc, as Turtle instance data, derived from TIPNR, TVTMS, Nave's, and OpenBible (cross-references, topical Bible, geocoding).
- **Python processing scripts** that convert pinned source versions into that Turtle and validate it. Scripts are tooling only.
- SDD artifacts from `gamug/sdd-template` (copied; see below).

## What does not live here

- Any storage or query implementation: no graph database, no vector store, no SQLite build, no `index-builder`, no Android code.
- Raw source files (never committed; the scripts fetch pinned versions).
- The Bible Ontology (`bibleontology.org`) graph data. It stays a design reference only.

## Decisions taken in the brainstorm

| # | Decision | Source |
|---|---|---|
| 1 | Repo scope = ontology + graph content in Turtle, plus Python processing scripts. Scope expanded from "Turtle only" on the owner's instruction. | owner |
| 2 | Template: files from `gamug/sdd-template` copied except `README.md` (own README kept); includes `tests/`, validators CI, dependabot, CODEOWNERS. | owner |
| 3 | `bible-ontology-design.md` is a **strong draft to be audited**, not an approved baseline. | owner |
| 4 | Formalism: **RDFS/OWL 2 + SHACL shapes**. | owner |
| 5 | TIPNR-derived Turtle **is committed**, with attribution and pinned source versions in metadata (owner's Decision 8 in `docs/research/README.md` stands). | owner |
| 6 | Delivery: **vertical by source**: core ontology and shapes first, then one source at a time end to end (TIPNR, Nave's, OpenBible xref, search topics, geocoding), bridges after both sides exist. | owner |
| 7 | Versification: Segments use KJV-aligned `b-c-v`; **TVTMS mapping is modelled as graph content**. Testing against the Reina Valera files stays Evangeliza's gate. | owner |
| 8 | Order: **initialize with `sdd-init` first**, then audit the design doc as the first real FR. | owner |

Decisions 1 to 9 in `docs/research/README.md` (source mix, AI labelling, 10+ vote cross-references, ranges stored as from-to, English labels, and so on) are inherited and remain subject to the audit.

## Approaches considered

- **A. Initialize first, audit as FR-002 (chosen).** The audit is traceable (FR/WI/task ids, ADRs, approval hash). Audit questions that surface in discovery are logged as `UNRESOLVED:` and settled in the audit FR.
- **B. Audit first, outside SDD.** Rejected: the audit would have no traceability, against the template's "specifications precede implementation".

## Proposed FR order (a proposal for discovery, not a decision)

1. Initialize the project (template FR-001, WI-001 to WI-006).
2. Audit `bible-ontology-design.md` against the `docs/research/` notes.
3. Ontology core plus SHACL shapes (incl. reified claim/provenance model, certainty, `Segment`).
4. TIPNR slice. 5. Nave's slice. 6. OpenBible cross-references. 7. OpenBible search topics. 8. OpenBible geocoding.
9. Bridges (TIPNR to geocoding by id, TIPNR to Nave's by name, TVTMS alignment).
10. Release packaging (attribution, provenance, size/layout of Turtle files).

Final numbering belongs to `docs/PRODUCT.md`.

## Goals, non-goals, anti-goals

- Goals: a coherent, source-grounded, validated Turtle ontology and graph; every arc carries provenance and backing verses; mechanical validation (SHACL) of coherence.
- Non-goals: implementation in any framework; Spanish label translation (Release 4 uses English labels); typed theological claims (not supplied by the chosen sources); the Adventist lens (future, needs owner bibliography and an FR-022-compatible design).
- Anti-goals: AI-drafted Bible Ontology data in the graph; identity merges or inference from name matches (`owl:sameAs` forbidden); mixing OpenBible search topics with Nave's topics; committing raw source files; guessing missing decisions.

## Constraints

- The graph is large (about 46,000 cross-references, about 41,000 Nave's references, all TIPNR name occurrences). Turtle file layout and size are a discovery/packaging decision.
- Python tooling is allowed here; package manager and libraries (likely `uv`, `rdflib`, `pySHACL`) are decided in discovery (Phase 3) and recorded in an ADR, not assumed.
- The template's `sdd-init` skill drives discovery, approval hashing, and `.sdd/` creation. `config.yaml` and `.sdd/` are created by it, not by hand.

## Open questions (carried into discovery or the audit FR)

- Reification model in RDF (reified `Claim`, RDF-star, named graphs, or n-ary pattern).
- Namespace and IRI scheme; whether to reuse Bible Ontology vocabulary (it is CC BY 4.0).
- Turtle file layout and size budget.
- TIPNR to Nave's name-match disambiguation rules.
- Verse mapping content from TVTMS and its test method.
- AI-labelled TIPNR descriptions: on by default or opt-in (affects whether they enter the graph).
- Meaning of the owner's "release 2" for the Adventist selection.
- Whether to keep `tests/`, the validators CI, and CODEOWNERS as copied or specialize them.

## Left to the builder

Everything not listed above, within the constitution that discovery will produce.
