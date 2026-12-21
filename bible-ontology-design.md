# Bible Ontology and Knowledge Graph Design for Evangeliza

> **Audit status (2026-12-21, FR-002/WI-007).** This draft was audited against the research notes in `docs/research/`; see `docs/audit/design-audit.md`. It is historical input, superseded by the SPEC, `adr.md` and the Turtle. Identifiers such as `FR-050`, `WI-040`, `adr-009`, `adr-018`, `TASK-134` to `TASK-137`, `RSK-012`, `RSK-018`, `FR-022` and `AC-FR050-02` are Evangeliza identifiers, not this repository's. The `Segment` class is replaced by `Passage` (`adr-007`), sections 5 and 6 describe consumer concerns that this repository does not implement, and where this text and an Accepted ADR differ the ADR governs.

This document specifies the initial ontology, class and edge taxonomy, subgraph integration bridges, traversal guardrails, and relational storage design for the Evangeliza offline knowledge graph (FR-050, WI-040, `adr-018`). It synthesizes the architectural decisions and source evaluations recorded in the repository's `ontology/` directory (https://github.com/gamug/EvangEliza/tree/master/ontology) so that downstream implementation tasks (`TASK-134` through `TASK-137`) can proceed from a single, source-grounded specification.

The design separates the **vocabulary and governance model** from the **operational graph data**. While the [Bible Ontology](docs/research/bible-ontology.md) (`bibleontology.org` release 1.8.0) provides a formal ontology with 157 typed relations, four-step certainty, and voice attribution, its published graph was largely drafted by AI models and is therefore retained strictly as a **design reference**. The operational Release 4 graph integrates human-curated open datasets documented across the repository's five specification files.

| Repository File | Role in This Design | Primary Contribution |
| :--- | :--- | :--- |
| [`README.md`](docs/research/README.md) | Architectural conclusions and owner decisions | Source mix, AI-labelling policy, `adr-018` table proposal, and open gates |
| [`bible-ontology.md`](docs/research/bible-ontology.md) | Design reference only (v1.8.0) | Reified claims, certainty weighting, non-inference, and bounded recursion rules |
| [`stepbible-data.md`](stepbible-data.md) | Core entity and versification source | TIPNR (4,252 people, places, proper nouns, family links) and TVTMS verse mapping |
| [`naves-topical-bible.md`](naves-topical-bible.md) | Curated conceptual taxonomy | Nave's Topical Bible (5,319 headings, ~12,400 subtopics, 4,511 `See` links) |
| [`openbible-info.md`](openbible-info.md) | Supporting verse, topic, and geo layers | Cross-references (10+ votes), Topical Bible (separate table), Geocoding (1,342 places) |

---

## 1. Architectural Posture and Source Boundaries

Integrating five heterogeneous dataset slices (plus the TVTMS alignment) into an offline mobile asset database requires strict boundaries around what enters the graph and how provenance is preserved. As established in [`README.md`](docs/research/README.md), no single human-made dataset covers characters, places, concepts, and verse links together: STEPBible supplies individuals and family structure, Nave's supplies a curated topical hierarchy, and OpenBible.info supplies community-voted cross-references, search-driven topics, and place coordinates.

To maintain editorial trust and stay within device size budgets (RSK-018), the architecture explicitly excludes several layers from the Release 4 build:

* **Bible Ontology graph data (`bibleontology.org`)**: Excluded as data because its content is largely AI-drafted; only its structural rules (reified edges, weakest-link certainty, non-inference) are adopted.
* **Hebrew and Greek clause grammar (`structure.ttl`)**: Excluded as out of scope for a Spanish study application; word-level original-language lexicons (`TAHOT`, `TAGNT`, `TBESH`, `TBESG`) from [`stepbible-data.md`](stepbible-data.md) are likewise deferred.
* **STEPBible `TTESV`**: Permanently excluded because it carries a non-commercial `CC BY-NC` licence and copyrighted ESV text.
* **OpenBible Labs**: All ~25 experimental items on `/labs/` are excluded because many are AI-generated prototypes rather than curated datasets, as documented in [`openbible-info.md`](openbible-info.md).
* **AI-written TIPNR descriptions (`@Brief`, `@Short`, `@Article`)**: Retained per Decision 2 in [`README.md`](docs/research/README.md), but isolated in a separate field clearly labelled as AI-written (adapted from Claude 3 Opus, April 2024) so they can be toggled off without affecting any graph edge or reference.

With these boundaries in place, the ontology can focus cleanly on the classes and edges that the accepted datasets actually populate.

---

## 2. Class Selection (Unified Node Taxonomy)

The class model adapts the entity hierarchy of `meaning.ttl` and the segment model of `biblio.ttl` in [`bible-ontology.md`](docs/research/bible-ontology.md) to match the concrete record types of TIPNR, Nave's, and OpenBible. Rather than importing all 63 classes of `meaning.ttl`—many of which have no backing records in the chosen datasets—the ontology defines three functional tiers: textual anchors, domain entities, and reified claims. Per Decision 4 in [`README.md`](docs/research/README.md), Release 4 stores English entity/topic labels (`label_en`) paired with the Spanish verse text of the active Bible version, with no Spanish label-translation pipeline in this release.

| Tier | Class | Source Mapping | Key Attributes | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Textual Anchor** | `Segment` | `Passage` (`adr-007` of this repository; not `biblio:Segment`) | `b`, `c`, `v_from`, `v_to` | Canonical verse or verse range; bridges all five subgraphs |
| **Domain Entity** | `Person` | TIPNR `PERSON` (`Male`, `Female`, `Supernatural`) | `tag` (`UnifiedName=uStrong`), `label_en`, `tribe_nation` | ~3,130 records (plus 10 `PLACE+PERSON` hybrids); disambiguated per individual |
| **Domain Entity** | `Group` | TIPNR `Type = Group` / `Tribe/Nation` | `tag`, `label_en` | Peoples, tribes, and nations |
| **Domain Entity** | `Place` | TIPNR `PLACE` + OpenBible Geocoding | `tag`, `label_en`, `lat`, `lon`, `confidence`, `wikidata_id` | ~997 TIPNR places (plus 10 `PLACE+PERSON`); 1,342 Geocoding places with confidence |
| **Domain Entity** | `OtherProperNoun` | TIPNR `OTHER` (`Language`, `Time`, `Musical`, `Star`, `Title`, `Other`) | `tag`, `type`, `label_en` | ~103 records (11 `EXCLUDED OTHER` omitted or flagged) |
| **Domain Entity** | `Topic` | Nave's Topical Bible headings and subtopics | `id`, `label_en`, `section` | 5,319 curated headings; mixed untyped subjects unless joined to TIPNR |
| **Domain Entity** | `SearchTopic` | OpenBible Topical Bible | `topic` | 6,714 search-derived topics; strictly isolated from `Topic` |
| **Reified Link** | `Claim` / `Tie` | `claim:Claim` / `bom:Tie` pattern | `src`, `relation`, `dst`, `certainty_or_marker`, `source_label` | Reifies edges so every link carries provenance and backing verses |

Separating `Topic` from `SearchTopic` is a mandatory structural constraint. As noted in [`openbible-info.md`](openbible-info.md) and [`README.md`](docs/research/README.md), OpenBible's Topical Bible reflects web-search behaviour and contains noisy cultural items (such as film titles). Keeping it in a distinct class labelled *"what people search for"* prevents behavioural noise from contaminating Nave's 1896 scholarly index.

---

## 3. Edge Selection (Object Properties and Subgraph Relations)

The operational datasets do not supply the 157 theological verb relations defined in `relation.ttl` of [`bible-ontology.md`](docs/research/bible-ontology.md) (such as `accused`, `anointed`, or `fulfils`). Instead, the ontology selects only the edges that can be populated deterministically from the four chosen sources, while preserving `relation.ttl`'s conventions for directionality, symmetry, inverse labels, and source/target kind constraints.

| Subgraph | Source Class | Edge (`relation`) | Target Class | Symmetry & Cardinality | Edge Metadata |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TIPNR (Genealogy)** | `Person` | `parent_of` / `offspring_of` | `Person` | Directed inverse pair | Family marker: `?` (ambiguous), `d` (group descent), `a` (ancestor), `f` (founder) |
| **TIPNR (Genealogy)** | `Person` | `sibling_of`, `partner_of` | `Person` | Symmetric | Family marker (`?`, `d`, `a`, `f`) |
| **TIPNR (Occurrences)** | `Person`, `Group`, `Place`, `OtherProperNoun` | `occurs_in` (`name_ref`) | `Segment` | Directed (many-to-many) | Name `form` + disambiguated Strong's (`dStrong`) |
| **OpenBible Geocoding** | `Place` | `located_at` (`place_geo`) | Coordinates / `Wikidata` | Directed (1,342 places) | Identification `confidence` score; alternative locations |
| **Nave's (Hierarchy)** | `Topic` | `has_subtopic` (`sub`) | `Topic` | Directed (max 3 nesting levels) | Source = `Nave's` (~12,400 sub-levels) |
| **Nave's (Cross-links)** | `Topic` | `see_also` (`see`) | `Topic` | Directed (cyclic; 4,511 links) | Source = `Nave's` (3,184 exact-match resolvable) |
| **Nave's (Scripture Index)** | `Topic` | `indexed_at` (`topic_verse`) | `Segment` (range) | Directed (~41,000 refs) | Source = `Nave's`; supports `v_from`–`v_to` ranges |
| **OpenBible Cross-Refs** | `Segment` | `cross_references` (`xref`) | `Segment` (range) | Directed (~46,000 imported) | Community `votes` (>= 10); 26% target verse ranges |
| **OpenBible Topical** | `SearchTopic` | `relevant_to` | `Segment` | Directed (71,409 rows) | Relevance `score`; labelled *"what people search for"* |

Although `cross_references` is untyped in OpenBible.info, [`bible-ontology.md`](docs/research/bible-ontology.md) defines five typed verse-to-verse relations (`quotes`, `echoes`, `alludes_to`, `points_to`, `says_the_same_as`) that can serve as future sub-properties of `cross_references` if a human-curated layer is ever added.

---

## 4. Subgraph Integration and Bridge Architecture

Because TIPNR, Nave's, OpenBible Cross-References, OpenBible Topical Bible, and OpenBible Geocoding were authored independently with no shared global schema, integration relies on two explicit structural bridges and a dedicated versification normalization layer.

### 4.1 The `Segment` (`b-c-v`) Spine
Every subgraph terminates on biblical verse references: TIPNR `name_ref` occurrences, Nave's `topic_verse` entries, OpenBible `xref` pairs, and OpenBible `search_topic_verse` rows. Normalizing all references to Evangeliza's version-independent `b-c-v` scheme (`adr-009`) turns `Segment` into the universal join key across subgraphs. A traversal starting at a `Person` in TIPNR can follow `occurs_in` to a `Segment`, pivot across `xref` to related `Segment` ranges, and surface `Topic` headings indexed at those verses in Nave's.

To support the 26% of OpenBible cross-references and the Nave's entries that point to multi-verse or cross-chapter passages, `Segment` edges store explicit `v_from` and `v_to` bounds rather than exploding ranges into individual rows, per Decision 6 in [`README.md`](docs/research/README.md).

### 4.2 Versification Alignment (`TVTMS` Bridge)
All five operational data slices use English/KJV-aligned verse numbering, whereas Evangeliza ships three Spanish Reina Valera editions (RVG 2004, RV 1909, RV 1858) whose chapter and verse boundaries can differ from English (`RSK-012`). Following `biblio:alignedWith` in [`bible-ontology.md`](docs/research/bible-ontology.md) and the evaluation in [`stepbible-data.md`](stepbible-data.md), verse mapping is treated as an explicit alignment via STEPBible's **TVTMS** (5.8 MB) rather than an identity assumption. Testing TVTMS against the three Reina Valera files remains an open verification gate before importer code is finalized.

### 4.3 Entity and Place Bridges (`UnifiedName` and Name Matching)
Two entity-level bridges connect the non-verse layers:

1. **TIPNR to OpenBible Geocoding (Exact ID Join)**: OpenBible's `Bible-Geocoding-Data` explicitly stores a `tipnr` identifier alongside Wikidata, Pleiades, and DARE links, enabling a direct 1:1 join to TIPNR `Place` records (`place_geo` keyed by `tag`).
2. **TIPNR to Nave's (Name-Matching Bridge)**: Nave's headings mix people, places, objects, and abstract concepts without type metadata (`naves-topical-bible.md`). Person and place headings (such as `AARON`) can be linked to TIPNR `UnifiedName` records (such as `Aaron@Exo.4.14-Heb=H0175`) by normalized name matching during import, while abstract concepts remain untyped `Topic` nodes. Disambiguation is required where multiple TIPNR individuals share a single English name.

---

## 5. Traversal Guardrails and Grounding Rules

Although the Bible Ontology's graph data is not imported, its reasoning and grounding policies in [`bible-ontology.md`](docs/research/bible-ontology.md) directly govern how Evangeliza's SQLite `WITH RECURSIVE` queries and *Pensamiento profundo* (`TASK-137`) must operate:

1. **No `owl:sameAs` or Automated Inference**: Name-matched links between Nave's and TIPNR, as well as TIPNR's uncertain family markers (`?`, `d`, `a`, `f`), must never be collapsed into identity merges or used to infer unrecorded facts.
2. **Allow-Listed, Bounded Recursion**: Recursive traversal (`WITH RECURSIVE`) is permitted only along `family_edge`, Nave's `sub` and `see` edges, and `xref` links. Every recursive query must enforce a hard maximum depth and maintain a visited-set to prevent infinite loops in Nave's cyclic `see` links.
3. **Weakest-Link Path Certainty**: Following the Bible Ontology's ninth principle, any multi-hop path is only as certain as its weakest edge. The reference ontology weights certainty steps (`bom:navigatorTieStrength`) as `explicit` = 1, `implied` = 0.8, `disputed` = 0.6, and `conjectured` = 0.55; for TIPNR genealogy, edges carrying `?`, `d`, `a`, or `f` markers must similarly downgrade path certainty relative to unmarked direct parent/sibling edges.
4. **Mandatory Provenance and Verse Backing (`AC-FR050-02`)**: Every traversal result returned to the model or user must include the backing `b-c-v` verses (rendered from the **active Spanish Bible version**, never English source text) and the **source label** (e.g., *"indexed under ... by Nave"*, *"cross-referenced (OpenBible votes)"*, or *"what people search for"*).
5. **Strongest-First Context Budgeting**: Borrowing `bom:filterPolicy` (`default` vs. `onRequest`) and the navigator's 21-record initial cap from `meaning.ttl`, *Pensamiento profundo* should rank retrieved edges by certainty/vote strength and present a compact initial context, holding lower-ranked links available on request.

---

## 6. Proposed Relational Schema and Importer Pipeline (`adr-018`)

The target runtime store is a **read-only SQLite asset database** built offline by `index-builder` (`TASK-135`, `TASK-136`). Keeping third-party reference data in a pre-built asset database avoids polluting the user's Room v3 database and keeps RDF/CSV parsing dependencies out of the Android application binary.

### 6.1 Proposed Tables
The table layout below consolidates the schema proposed in [`README.md`](docs/research/README.md) and [`naves-topical-bible.md`](naves-topical-bible.md):

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `person_place` | TIPNR individuals, groups, places, and other proper nouns | `tag`, `category`, `type`, `label_en` |
| `person_place_ai` | AI-written TIPNR descriptions, isolated and labelled | `tag`, `brief`, `short`, `article`, `ai_model_label` |
| `family_edge` | TIPNR genealogy links | `from_tag`, `to_tag`, `kind` (`parent`, `sibling`, `partner`, `offspring`), `marker` (`?`, `d`, `a`, `f`) |
| `name_ref` | Exhaustive TIPNR name occurrences | `tag`, `form`, `dstrong`, `b`, `c`, `v` |
| `place_geo` | OpenBible Geocoding coordinates and confidence | `tag`, `lat`, `lon`, `confidence`, `wikidata_id` |
| `topic` | Nave's curated headings | `id`, `label_en`, `section` |
| `topic_edge` | Nave's hierarchy and cross-links | `parent`, `child`, `kind` (`sub` or `see`) |
| `topic_verse` | Nave's verse and range index | `topic`, `b`, `c`, `v_from`, `v_to` |
| `xref` | OpenBible cross-references (10+ votes) | `from_b`, `from_c`, `from_v`, `to_b`, `to_c`, `to_v_from`, `to_v_to`, `votes` |
| `search_topic` | OpenBible Topical Bible headings (isolated) | `id`, `topic`, `source_label` |
| `search_topic_verse` | OpenBible Topical Bible passage scores | `topic_id`, `b`, `c`, `v_from`, `v_to`, `score` |
| `meta` | Provenance, pinned commits/dates, licences, attribution | `source_name`, `version_or_commit`, `licence`, `attribution_text` |

### 6.2 Importer Cleaning and Licensing Rules
The `index-builder` pipeline must handle several documented data-quality and licensing constraints from [`stepbible-data.md`](stepbible-data.md) and [`naves-topical-bible.md`](naves-topical-bible.md):

* **TIPNR download and parsing**: Never commit raw TIPNR files into the Evangeliza repository; `index-builder` must fetch a pinned commit, strip the leading byte-order mark and stray control characters, parse the `$==========` multi-line record format, and extract `lat`/`lon` from map URLs.
* **Nave's CSV patching and cleaning**: Patch the `JESUS, THE CHRIST` entry (truncated at 32,767 characters in Brady Stephenson's CSV) from CCEL, apply cleaning rules for the 69 lines containing scan artefacts (such as `[2601]GOD` and `-0F MAN`), parse free-text references (including ~1,040 whole-chapter references and cross-chapter ranges), and resolve the 1,327 `See` targets that do not match a heading verbatim.
* **Mandatory attribution (`meta` + Ajustes > Acerca de)**: Credit STEP Bible (`www.STEPBible.org`) and Tyndale House, Cambridge; Orville J. Nave (1896) via Brady Stephenson's *BibleData* (CC BY 4.0); and OpenBible.info (with OpenStreetMap contributors where Geocoding data is used).

### 6.3 Open Gates Before Implementation
Before `TASK-135` and `TASK-136` can move to code, the repository documents leave several items open for measurement or decision: validating TVTMS against the three Reina Valera files (`RSK-012`), measuring the compiled SQLite database size against `RSK-018`, deciding whether AI-labelled TIPNR descriptions are enabled by default or opt-in, refining Nave's entity-typing beyond exact TIPNR name joins, and scoping the future **Adventist selection lens** (which must be a labelled, switchable lens under `FR-022` backed by owner-supplied bibliography in a subsequent graph release).
