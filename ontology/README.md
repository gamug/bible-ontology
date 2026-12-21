# Knowledge graph for Evangeliza: conclusions

Written 2026-12-18 from the owner's answers to the open questions of the four research notes in this folder. This is the **summary of what was concluded**; the detail and the evidence are in the notes. Nothing here changes `.sdd/` or `adr.md`. Everything marked **Needs approval** must still pass the gates of TASK-134 and TASK-135 (user approval, adr-018) before any code.

| Note | Subject | Verdict in one line |
|---|---|---|
| [`stepbible-data.md`](stepbible-data.md) | STEPBible-Data (Tyndale House) | **Use TIPNR** (people, places, genealogy) and TVTMS (verse numbering) |
| [`naves-topical-bible.md`](naves-topical-bible.md) | Nave's Topical Bible (via `BradyStephenson/bible-data`) | **Use** for concepts; fix one truncated entry |
| [`openbible-info.md`](openbible-info.md) | OpenBible.info (three separate datasets) | **Use** cross references, topical Bible and geocoding, labelled |
| [`bible-ontology.md`](bible-ontology.md) | Bible Ontology (bibleontology.org) | **Design reference only**; not used as data (largely AI-drafted) |

---

## 1. What was found

- **There is no ready-made ontology that is both human-made and complete.** The Bible Ontology is a real ontology (typed relations, certainty, voice) but most of its graph was drafted by AI, which the owner does not want as the base.
- **STEPBible-Data, Nave's and OpenBible.info are data, not ontologies.** STEPBible is tab-separated datasets, Nave's is a topical index, and OpenBible.info is a site that hosts three unrelated datasets plus experiments. None has typed relations beyond family links.
- Combined, they cover what FR-050 asks for ("concepts, characters, and theological relationships"), but the "relationships" are **links and groupings**, not typed theological claims. The Bible Ontology's typed layer is what would be missing, and it is deliberately left out.
- The three data sources are mostly human-made and open. The exceptions (AI-written parts) are named in section 4.

---

## 2. Decisions (the owner's answers)

| # | Question | Decision |
|---|---|---|
| 1 | Source mix for the Release 4 graph | **TIPNR + Nave's + OpenBible cross references.** The Bible Ontology stays a design reference only. |
| 2 | AI-written content | **Show TIPNR descriptions with an AI label** (kept in a separate field, clearly marked as AI-written). The Bible Ontology data and the OpenBible Labs items are not used. |
| 3 | Source of the Nave's text | **Brady CSV, with the cut entry patched.** Get the complete `JESUS, THE CHRIST` entry once by hand from CCEL in a browser and store it as a small patch. |
| 4 | Spanish labels | **English label plus the Spanish verse text of the active version.** No translation task in Release 4. |
| 5 | Which cross references to import | **The most voted: 10 votes or more** (about 46,000 links). An Adventist selection comes later (section 5). |
| 6 | Cross references with a verse range as target (26%) | **Store ranges as from-to**; the query returns every verse in the range. |
| 7 | OpenBible Topical Bible and Geocoding | **Include both, labelled.** Topics go in a separate table marked "what people search for", never merged with Nave's. Geocoding adds place confidence and joins to TIPNR by ID. |
| 8 | Licences | **Accept the declared licences** (CC BY 4.0 statements and file headers) and record attribution. No extra verification step. |
| 9 | Verse mapping to Reina Valera | **Not decided.** TVTMS (STEPBible) is the candidate; it must be tested on the real files under RSK-012. |

Consequences worth keeping in view:

- Decision 2 keeps AI-written text in the app (only the TIPNR person descriptions, in a separate, labelled field). The field can still be switched off without losing any link or reference.
- Decision 8 accepts risks the notes flagged and that were **not** verified: Nave's 1896 text is only said to be public domain by secondary sources; the Brady CSV contains some edited wording; the cross-reference file's public-domain Treasury of Scripture Knowledge origin was not checked; TIPNR has no `LICENSE` file; OpenBible.info has no terms page. These stay recorded as **accepted risks**, to be revisited if the app is ever sold.
- Decision 7 brings in two noisy sources. The topic list reflects web searches (it contains items such as a film title), so the labelling and the separate table are not optional.

---

## 3. The planned graph

### Sources and what each supplies

| Source | Supplies | Rows (counted in the notes) | AI content | Licence as declared |
|---|---|---|---|---|
| **TIPNR** (STEPBible) | People, places, other proper nouns; parents, siblings, partners, offspring; all references; place map links | about 4,250 records | `@Brief`, `@Short`, `@Article` descriptions (Claude 3 Opus, 2024): **kept, labelled** | CC BY 4.0, credit STEP Bible and Tyndale House |
| **TVTMS** (STEPBible) | Verse-numbering rules between traditions | 5.8 MB file | None | CC BY 4.0 |
| **Nave's** (Brady CSV) | Concepts: 5,319 headings, nested subtopics, 4,511 "See" links, about 41,000 verse references | 5,319 headings | None | CC BY 4.0 on the CSV; underlying 1896 work believed public domain |
| **OpenBible cross references** | Verse → verse links with votes | 344,799 pairs, **about 46,000 imported** (10+ votes) | None | CC BY (file header) |
| **OpenBible Topical Bible** | Topic → passage with a score | 6,714 topics, 71,409 rows | None (vote and search based) | CC BY |
| **OpenBible Geocoding** | Place coordinates, confidence, links to Wikidata and TIPNR | 1,342 places | None | CC BY 4.0 (OpenStreetMap parts ODbL, images vary) |
| Bible Ontology | Nothing imported; design ideas only (certainty, voice, claim with verse) | | Mostly AI-drafted | CC BY 4.0 |

### Tables (a proposal for adr-018, not a decision)

The default of the plan stands: a **read-only asset database built by `index-builder`**, queried with SQLite `WITH RECURSIVE`.

| Table | Purpose | Key columns |
|---|---|---|
| `person_place` | TIPNR individuals | tag, category, type, label_en, brief/short/article (AI) in a separate table |
| `family_edge` | TIPNR family links | from_tag, to_tag, kind (parent, sibling, partner, offspring), marker (`?`, `d`, `a`, `f`) |
| `name_ref` | TIPNR references | tag, form, b, c, v (adr-009 `b-c-v`) |
| `place_geo` | Geocoding | tag, lat, lon, confidence, wikidata_id |
| `topic` | Nave's headings | id, label_en, section |
| `topic_edge` | Nave's structure | parent, child, kind (`sub` or `see`) |
| `topic_verse` | Nave's references | topic, b, c, v_from, v_to |
| `xref` | Cross references (10+ votes) | from verse, to verse range, votes |
| `search_topic`, `search_topic_verse` | OpenBible topical Bible, **separate and labelled** | topic, passage, score |
| `meta` | Provenance | source name, pinned commit or file date, licence, attribution text |

Query rules proposed: recursion only along family edges, `sub` and `see` edges and cross references; a maximum depth; a visited-set against "See" loops; every result returns the verses of the edges used and the **source label** (so the model and the user can tell Nave's from "what people search for"). A path is treated as no stronger than its weakest link (the Bible Ontology's rule, kept as a design idea).

### What the graph can and cannot answer

- **Can:** who a person is and their family; where a place is; which verses name them; which topics a verse is filed under; related verses by cross reference; related topics by "See" links.
- **Cannot:** typed claims ("X fulfils Y", "A accuses B"), certainty per link, who said what. Pensamiento profundo must describe results as "indexed under ... by Nave", "cross-referenced (TSK / OpenBible votes)", never as a theological conclusion.

---

## 4. Known problems to fix in the importer

| Problem | Source | Plan |
|---|---|---|
| `JESUS, THE CHRIST` is cut off at 32,767 characters, mid-reference | Brady CSV | Apply the hand-made CCEL patch |
| 69 lines with scan artefacts (`[2601]GOD`, `-0F MAN`) | Brady CSV | Cleaning rules, with tests |
| References are free text, about 1,040 to whole chapters, some cross-chapter ranges | Nave's | A reference parser with tests; keep ranges as ranges |
| Only 3,184 of 4,511 "See" targets match a heading exactly | Nave's | Resolution rules and a review pass for the rest |
| Headings mix people, places, objects and ideas with no type | Nave's | Join to TIPNR by name where possible; leave the rest untyped |
| English versification | TIPNR, Nave's, cross references | Verse mapping (decision 9, open) |
| Odd record format, byte-order mark, mixed lines | TIPNR | A tested parser in `index-builder`, pinned commit |
| The raw TIPNR file must not be reposted | TIPNR header | The importer downloads a pinned commit; the repository keeps no raw copy |
| `TTESV` is CC BY-NC and carries ESV text | STEPBible repository | Never imported |
| Geocoding data frozen since 2021 | OpenBible | Accept; pin the commit |
| Topical Bible mixes news and culture items | OpenBible | Separate labelled table; do not mix with Nave's |

---

## 5. The Adventist selection (future design)

The owner asked for an Adventist-related selection, and clarified it in two parts:

1. **Release 4 imports the most voted** cross references (10 votes or more), as in decision 5.
2. **The Adventist "depuration" comes in a later release.** The owner wrote "release 2". The project's Releases 1 to 4 are fixed in `.sdd/PLAN.md`, and the graph itself is Release 4, so this must be confirmed: it probably means *the second release of the graph*, not Release 2 of the app.
3. **How it will be built is future design.** The idea is to **provide Adventist bibliography** and use it to set up the selection. The sources, the selection rule and who defines it are **not decided**.

Points to settle before that design starts:

- **FR-022** says AI answers must never present a denominational position as the only one, and the product aims at no denominational bias. An Adventist selection must therefore be a **labelled, switchable lens** or an amendment of the product documents; it cannot be a silent filter of the neutral graph. **Needs approval**, with a new FR.
- The sources chosen for Release 4 are **not** Adventist-specific, so the lens needs its own input (the bibliography the owner will provide) and a rule that is reviewable by a person, not guessed by AI.
- Nothing about it should be written into `.sdd/` documents until this is confirmed.

---

## 6. Steps ahead

Each follows the Evangeliza workflow (Read, Design, Code, Verify). None has started.

| Step | Task | What happens | Gate |
|---|---|---|---|
| 1 | **TASK-134** | Record in WI-040 of `.sdd/PLAN.md`: the source mix (decision 1), AI labelling (2), the Nave's source and patch (3), Spanish labels (4), the vote threshold and ranges (5, 6), the OpenBible parts (7), accepted licences (8). Add the Bible Ontology as a rejected-as-data candidate with the reason. Add the owner's Adventist note as a future item. | **User approval** |
| 2 | Measurement | Outside the repository, import the sources into a scratch database; count rows, resolvable "See" targets, unparseable references and verses that fail the mapping; measure the file size against RSK-018. | None |
| 3 | **RSK-012 / verse mapping** | Test TVTMS on the three Reina Valera files with invented fixtures; decide the method (decision 9). | Decision |
| 4 | **TASK-135** | Propose adr-018 with the tables above, the maximum depth, the "See" loop guard, the size budget and the migration plan. | **User approval** (adr-018 stays Proposed until then) |
| 5 | **TASK-136** | Importer in `index-builder` and traversal queries, with tests on invented data only (never the raw files or licensed Bible text). A new dependency (for example a CSV reader) needs approval. | Gate |
| 6 | **TASK-137** | Pensamiento profundo: traverse the graph, fetch the verses of the **active version**, label each result with its source, show TIPNR descriptions with the AI label, add attribution in Ajustes > Acerca de. | Gate |
| 7 | Later | The Adventist lens (section 5) as its own work item after the owner provides the bibliography and approves the product change. | **User approval** |

### Attribution lines the app will need

STEP Bible (www.STEPBible.org) and Tyndale House, Cambridge; Orville J. Nave (1896) as transcribed in Brady Stephenson's *BibleData* (CC BY 4.0); OpenBible.info (cross references, topical Bible, geocoding), with OpenStreetMap contributors where its data is used.

---

## 7. Still open

1. **Verse mapping** from English to the three Reina Valera files (decision 9).
2. **What "release 2" means** for the Adventist selection, and whether it is a new FR (section 5).
3. **Who supplies the Adventist bibliography**, and the rule that turns it into a selection.
4. Whether to **ask STEPBible and the other authors for written confirmation** of the licences later (the owner chose not to verify now).
5. The **size** of the final database (not measured).
6. **Typing the Nave's headings** (person, place, concept) beyond the join to TIPNR.
7. Whether the AI-labelled TIPNR descriptions should be **on by default or opt-in** in the app.
