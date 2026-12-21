# Bible Ontology: knowledge graph documentation for Evangeliza

This document describes the **Bible Ontology** (Doug Egge, bibleontology.org), release **1.8.0**, modified 2026-11-27. It was written from the five Turtle files of that release (`structure.ttl`, `meaning.ttl`, `relation.ttl`, `claims.ttl`, `biblio.ttl`, 247 KB), which were removed from this folder on 2026-12-18 once their content was documented here; they can be downloaded again from the namespace addresses listed in the references. The document explains what the ontology is, how its five modules fit together, what the Evangeliza knowledge graph (FR-050, WI-040) can take from it, and the steps ahead.

> **Decisions:** the owner's answers to the questions in this note are recorded in [`README.md`](README.md). The questions below are kept as the record of what was asked.

> **Concern raised on 2026-12-18:** the owner prefers not to depend on a graph built mainly by AI (see section 8, last paragraph). The alternative under study is in `stepbible-data.md`. This file is kept as a reference and for its design ideas.
>
> **Status of this document.** It is research material written on 2026-12-18. It decides nothing. Every choice marked **Decision needed** belongs to the user and to the approval gates of TASK-134 and TASK-135 (see section 9). Numbers in sections 2 to 6 were counted by parsing the five files in this folder with `rdflib` 7.6.0. Numbers about the published graph (records, links) come from the site and are marked as such.

---

## 1. What this is, in one page

- The Bible Ontology publishes **two things**: an **ontology** (the vocabulary: kinds of things and kinds of links) and a **knowledge graph** (the content written in that vocabulary). The site's FAQ puts it as "the ontology is the shape; the graph is what fills it".
- **The five Turtle files are only the vocabulary** (the shape), 247 KB in total. It does **not** contain the 11,589 records or the 22,849 connections of the graph. The data is published separately (the FAQ says "in a public repository"; no URL for it is given in the files or in the pages read, so TASK-134 must find and verify it).
- The English text behind the graph is the **Berean Standard Bible** (public domain), built over the Hebrew, Aramaic and Greek (MACULA datasets). It is **not Spanish**, and it is **not** the Reina Valera Gómez 2004 that Evangeliza ships (see section 7).
- Everything is licensed **CC BY 4.0**: sharing and adapting is allowed with credit to "Bible Ontology by Doug Egge (bibleontology.org)". The site's code is Apache-2.0. The works it draws on keep their own terms (the repository's `NOTICE` and `SOURCES` files, which TASK-134 must read).
- Its design is unusually careful about **who says what**: every relation is a *claim* with the verse it rests on, a certainty step and a voice (the narrator, a speaker in the text, or a reader). That is exactly what a Pensamiento profundo feature needs in order to keep every reference backed by a sent verse (AC-FR050-02).
- It also **forbids automated inference** over the graph. Traversal is fine; reasoning is not (section 8). This shapes adr-018.

---

## 2. The five files

| File | Namespace (prefix) | Role | Terms |
|---|---|---|---|
| `structure.ttl` | `https://bibleontology.org/ns/structure#` (`bos`) | How the text is built: clauses, their force, and how they group into turns, scenes, writings | 38 classes, 117 object properties, 2 datatype properties, 3 annotation properties |
| `meaning.ttl` | `https://bibleontology.org/ns/meaning#` (`bom`), and the word layer `bow` | What a node is about: word, sense, referent, figure, reading | 63 classes, 38 object properties, 22 datatype properties, plus named values |
| `relation.ttl` | `https://bibleontology.org/ns/relation#` (`bor`) | The kinds of link between records | 157 relation types in 29 categories, 15 of them symmetric |
| `claims.ttl` | `https://bibleontology.org/ns/claim#` (`claim`) | How each relation is published: verses, certainty, voice, modality | 5 classes, 25 properties, 4 certainty steps, 9 modalities, 15 verb families |
| `biblio.ttl` | `https://bibleontology.org/ns/biblio#` (`biblio`) | The text and its witnesses: works, translations, editions, verse numbering | 4 classes, 10 object properties, 5 datatype properties |

Sizes: `structure.ttl` 84,980 bytes, `relation.ttl` 85,804, `meaning.ttl` 44,484, `claims.ttl` 20,759, `biblio.ttl` 10,633.

Common facts:

- All five are `owl:Ontology`, version `1.8.0`, `dcterms:license` CC BY 4.0, creator Doug Egge, with a dated `owl:versionIRI` (for example `https://bibleontology.org/ns/biblio/2026-11-27`) and an `owl:priorVersion`.
- Standards used: RDF, RDFS, OWL (only to declare classes and properties), SKOS (definitions), Dublin Core Terms (authorship, dates), **OntoLex-Lemon** (the word layer), **SHACL** (consistency, in a separate shapes file), **LRMoo 1.1.1** (works and editions, in `biblio`), and PROV and DQV in places. The structure layer's clause links are also mapped to Rhetorical Structure Theory.
- `meaning.ttl` is the same content the site serves at `/ns/word` (the word layer `bow:` terms are defined in it and also answer at that address). The file header says it is "published from `ontology/meaning/meaning.ttl` by `tools/ns_meaning.py`", which tells us the source repository's layout.
- **The SHACL shapes were never in the five files.** They live at `https://bibleontology.org/ns/shapes` (version 1.8.0; 221 node shapes, 10 of them with SPARQL checks, read from the page). Add `shapes.ttl` to this folder if the project ever validates graph data locally.

### How the layers relate

```
                 biblio   (the text and its witnesses: Work, Expression, Segment = a numbered verse)
                    |
 structure  <--shared ids-->  meaning      (clauses and units)  vs  (words, senses, referents, figures)
    |                            |          the two graphs share ids and never merge
    +------------+---------------+
                 |
              relation   (157 kinds of link between records)
                 |
              claims     (each link published as a Claim: verse, certainty, voice, modality, evidence)
```

The `meaning` header states it directly: five layers (word, sense, referent, figure, reading) "share ids with the structure and never merge with it". It also admits that "the joins between the two graphs are not yet built". Treat the structure-to-meaning joins as incomplete in release 1.8.0.

---

## 3. `claims.ttl`: the part that matters most for AI grounding

Every relation in the graph is a **Claim**: what it relates, the verses it rests on, how certain it is, and whose claim it is.

### Classes

| Class | Meaning |
|---|---|
| `claim:Claim` | One relation the graph records. |
| `claim:Voice` | Whose claims a set is: the narrator, one speaker in the text, or one reader. In the RDF 1.1 export a voice is also the **named graph** that holds the triples it states. |
| `claim:Certainty` | A step on the certainty scale. |
| `claim:Modality` | The force a statement is made with. |
| `claim:VerbFamily` | The broad kind of act a verb names (WordNet's fifteen verb classes). |

### The certainty scale (four steps)

| Step | Meaning |
|---|---|
| `claim:explicit` | The verse states the relationship in so many words. |
| `claim:implied` | The verse entails it without stating it (two men called sons of the same father are brothers), or it follows from an adjacent verse. |
| `claim:disputed` | Reasonable readings differ, or parallel passages disagree. |
| `claim:conjectured` | Neither stated nor entailed, but the most reasonable reading, with what makes it likely and what would overturn it. |

The site draws these as solid (explicit), dashed (implied) and dotted (inferred, conjectured or disputed) lines. The Knowledge Graph Navigator in `meaning.ttl` weights a tie by a **certainty factor**: explicit 1, implied 0.8, disputed 0.6, conjectured 0.55 (`bom:navigatorTieStrength`). The FAQ's ninth principle says "a connection reached through several steps is shown as no more certain than its weakest step". Evangeliza should keep this rule for multi-hop traversal.

### Modality (nine values) and voice

- Modalities: `modality_stated` (plain statement), `modality_asked` (question), `modality_commanded`, `modality_commanded_or_wished` (Hebrew jussive), `modality_promised` (first-person resolve), `modality_urged` ("let us"), `modality_wished` (optative), `modality_foretold` (prediction, not the speaker's own undertaking), `modality_nonfinite` (infinitive or participle).
- **A promise, command, question or negated clause is never stated as a plain triple.** Only a statement made outright and stated or entailed is.
- Voice: `claim:narrator` is the text itself, "outside any character's speech; never a conjecture". Anything the graph groups itself (themes, patterns, story links, a passage's divisions) belongs to the **editors' voice** and is described, never stated. A character's claim (Eliphaz on Job, the serpent on God) is never read as the narrator's.
- In the RDF 1.1 export a claim's plain triple is stated only inside the named graph of its voice. In the RDF 1.2 export only the narrator's triples are stated, in the default graph, and every other claim exists only as the triple term it reifies.

### Properties

`claim:subject`, `claim:relation`, `claim:object` (the triple), `claim:verse`, `claim:certainty`, `claim:voice`, `claim:claimedBy` (a speaker, when not the narrator), `claim:reader` / `claim:readBy` (a reading), `claim:modality` / `claim:modalityFrom`, `claim:negated`, `claim:family` / `claim:familyFrom`, `claim:verb` (a `bom:Lexeme`), `claim:verbLabel`, `claim:stem`, `claim:mood`, `claim:grammaticalVoice`, `claim:person`, `claim:clause` (the clause in the structure layer, addressed like `https://bibleontology.org/structure/John.3.16#cl0`), `claim:evidencedBy` (a clause, phrase or speech turn), `claim:says` and the inverse side from a voice (`claim:voiceOf`, `claim:reportedBy`).

**Why it matters for Evangeliza.** A Pensamiento profundo request that sends a relation to the model must also send, or be able to check, its verse (FR-050, AC-FR050-02: "every biblical reference in the request is backed by a retrieved `[v:b-c-v]` verse"). The `claim:verse` and `claim:certainty` fields give that for free. The voice field also lets the prompt avoid presenting a character's accusation as the Bible's own statement.

---

## 4. `relation.ttl`: the 157 kinds of link

Each relation is an `owl:ObjectProperty` with a `skos:definition`, a `bor:category`, a `bor:inverseLabel`, and `bor:sourceKind` / `bor:targetKind` lists (record kinds allowed at each end). Fifteen are `owl:SymmetricProperty`: `ally_of`, `betrothed_to`, `co_regent_with`, `companion_of`, `contrary_to`, `cousin_of`, `distinguished_from`, `enemy_of`, `friend_of`, `half_sibling_of`, `named_with`, `possibly_same_as`, `says_the_same_as`, `sibling_of`, `spouse_of`.

**Record kinds** (the vocabulary of `sourceKind` and `targetKind`, 17 in all): person, group, being, place, concept, object, creature, text, event, image, title, covenant, observance, assessment, passage, verse, pattern.

### Categories (29), by size

| Category | # | Relation types |
|---|---|---|
| Encounters & speech | 25 | appeared_to, asked, assumed_form_of, ate, besought, explained, forgives, gave, glorifies, heard, hides, honors, incited, knows, loves, quoted, rebuked, revealed_to, reveals, rewards, sees, sent, told, took, warned |
| Places | 15 | based_at, born_at, bought, built, buried_at, camped_at, died_at, dwelt_at, founded, located_in, repaired, ruled_from, stationed_at, took_place_at, traveled_to |
| Language | 13 | answered, ascribed_to, asserted_by, composed_of, conditional_on, grounds, instance_of, named, part_of, recounts, spoke_to, spoken_in, testifies_about |
| Conflict | 12 | accused, attacked, betrayed, cast_into, conspired_against, deceived, destroyed, enemy_of, imprisoned, judged, killed, persecuted |
| Prophetic & priestly | 12 | anointed, baptized, blessed, came_upon, cursed, healed, mentor_of, ministered_to, offered, prophet_to, served, worshiped |
| Things | 9 | carried, commanded_the_making_of, kept_at, kind_of, made, removed, set_on, signifies, wore |
| Kinship | 7 | adoptive_parent_of, cousin_of, father_of, half_sibling_of, mother_of, sibling_of, uncle_of |
| Peoples & groups | 7 | conquered, descended_from_person, fought, led, member_of, present_with, wrote_to |
| Rule & succession | 6 | appointed, co_regent_with, deposed, predecessor_of, reigned_over, ruler_of |
| Father, Son & Spirit | 6 | deity_of, distinguished_from, dwells_in, named_with, self_designated_as, spoken_of_as |
| Verse to verse | 5 | alludes_to, echoes, points_to, quotes, says_the_same_as |
| Images & figures | 5 | answered_in, drawn_from, draws_on, likened_to, titled |
| Association | 4 | ally_of, companion_of, friend_of, wrote_letter_to |
| Marriage & union | 4 | betrothed_to, concubine_of, put_away, spouse_of |
| Service & authority | 4 | charged, commander_of, counselor_of, servant_of |
| Concepts | 3 | aspect_of, in_theme, speaks_of |
| Covenants | 3 | party_to, supersedes, token_of |
| Story echoes | 3 | re_enacts, same_steps_as, takes_up |
| Who took part | 2 | acted_in, happens_to |
| Verdicts | 2 | assessed_as, described_as |
| Observances | 2 | instituted, observed |
| Descent (non-parent) | 1 | ancestor_of |
| What the text sets against it | 1 | contrary_to |
| Source and derivation | 1 | issues_from |
| Significant numbers | 1 | occasion_of |
| Who else this may be | 1 | possibly_same_as |
| Restorations | 1 | restores |
| Patterns | 1 | specializes |
| What the text says | 1 | states |

(`enemy_of`, `contrary_to`, `ally_of`, `co_regent_with` and the other symmetric ones are counted once in the file and appear under their own category.)

### Definitions worth knowing (quoted from the file)

- `father_of`: "A person is the father of another, as a direct generation; a wider descent is recorded as ancestry instead." Inverse label: "is the son/daughter of".
- `spoke_to`: "That one spoke to another, as the narrator tells it ... The speech turn is its evidence; what was said is the turn's content, not this relation."
- `quotes`: "The Berean editors note that this verse quotes that one: Matthew 4:4 quotes Deuteronomy 8:3." The editors make the link; the two verses' shared words are its evidence.
- `alludes_to`: "Always a reading, never a statement of the text or of the editors."
- `possibly_same_as`: "this is not an identity, each record keeps its own verses, and the evidence is given on both sides."
- `spoken_of_as`: "the edge says only that a particular verse says so, and it is not a claim that the two are the same."
- `happens_to` versus `acted_in`: who undergoes an event versus who does something in it, each named by a verse of the event's telling.
- `located_in`: "A place or object lies within a larger place." Inverse: "contains".

### Why the "Verse to verse" category matters

`quotes`, `echoes`, `alludes_to`, `points_to` and `says_the_same_as` are the graph's own cross-references. They overlap with the **OpenBible.info cross-references**, one of the three candidates in WI-040. The Bible Ontology adds the relation type and the certainty to each pair, which a plain cross-reference list does not.

---

## 5. `meaning.ttl`: what things are

### Entity classes (WordNet-aligned)

The top of the tree is `bom:Entity`. Its subclasses gather WordNet lexicographer files (`bom:lexfile`), so every WordNet noun sense lands in exactly one class by construction.

```
Entity
├─ Abstract        Attribute, Cognition, Communication, Feeling, Motive, Possession, Quantity, Relation, Shape
├─ Being           Animal, Group, Plant, PersonalBeing (Deity, HeavenlyBeing, Human, Spirit)
├─ Occurrent       Act, Event, Phenomenon, State
├─ Setting         Place, Time
└─ Thing           Artifact, BodyPart, Food, NaturalObject, Substance
```

`bom:fromEntityType` records the crosswalk from the site's own record types (14 classes carry it, for example `creature` for `Animal`, `object` for `Artifact`).

### The five layers (word, sense, referent, figure, reading)

| Layer | Classes and key properties |
|---|---|
| **Word** (OntoLex-Lemon) | `bom:Lexeme` (language: hebrew, aramaic, greek), `bom:Occurrence`, `bom:CardWord`; `ofLexeme`, `hasSense`, `inSense`, `septuagintRendering` (Hebrew lexeme to the Greek lexeme MACULA aligns to it) |
| **Sense** | `bom:Sense`, `bom:Category`, `bom:SituationType`, `bom:Concept`; `hasCategory`, `extendedFrom` (heart the inner self from heart the organ), `wordnetSynset` ("an alignment, not an identity"), `aktionsart`, `polarity` |
| **Referent** | `bom:Individual`, `bom:World` (`StoryWorld`, `ToldWorld`); `mentions`, `inWorld`, `opens` (a parable, dream or vision opens a told world), `assumedFormOf` |
| **Figure** | `bom:Image`, `bom:ImageField`, `bom:FigurativeUse`, `bom:FigureMode` (metaphor, simile, metonymy, personification, symbol); `ofImage`, `vehicle`, `tenor`, `tenorBasis`, `marker`, `drawsOn`, `drawnFrom` |
| **Reading** | `bom:Reading` with `SymbolReading`, `ThemeStamp`, `UsageReading`, and the deprecated `TypologyReading`; `bom:Usage` values Literal, Figurative, Sign, Contested, Unmarked; `bom:Reader` |

Other classes: `bom:Predication` (what the text says about an individual: `predicatedCategory`, `predicatedIdentity`, "NOT owl:sameAs"), `bom:Classification`, `bom:Saying`, `bom:Tie` (a reified link with `source`, `target`, `relation`), `bom:Title`.

Design points to remember:

- "Literal and figurative are not assumed." An occurrence is `Unmarked` unless something marks it, "and describes most words". `bom:Contested` exists for "This is My body" (Mat 26:26).
- Every predication, figure and reading requires `bom:evidence` (the occurrences or clause it rests on). A fact that came through an English gloss carries `bom:derivedVia "English"`, "so a reader can discount it".
- **Quality and display policy** (`bom:filterPolicy`): "Strongest by default, the rest on request; nothing is deleted." Two tiers (`bom:default`, `bom:onRequest`). A card word shows by default at a `cardWordShare` of 0.15 or more. The navigator keeps its first view to 21 records, the centre included (`bom:navigatorFloor`). `bom:salience` (a `dqv:Dimension`) measures "how strongly the text supports showing a thing first".
- Pensamiento profundo can reuse this idea: a small first context, ranked by tie strength, with the rest available on request.

---

## 6. `structure.ttl` and `biblio.ttl`

### structure: how the text is built

The base is `bos:Unit`. A `bos:Clause` is "one act of saying something: a content, said with a force" and is the unit the rest groups. `bos:asserts` links a clause to a `bos:Content`; "the force is on this edge, not on the content", so one content can be commanded in one clause and reported in the next.

38 classes by status (`bos:status`): **19 built**, 7 proposed, 6 deferred, 6 withdrawn. Of the 117 object properties: 81 built, 30 deferred, 5 proposed, 1 withdrawn. Withdrawn terms are marked `owl:deprecated true` and kept at their address.

| Group | Classes |
|---|---|
| Clause and force | `Clause`, `Assertion` (derived from the verb form: wayyiqtol, qatal, yiqtol, participle, Greek indicative), `Directive`, `Question`, `Illustration` (proposed) |
| Content | `Content`, `Action`, `State` (proposed) |
| Grouping | `Group`, `Composite`, `Together`, `Conditional`, `Imperative`, `Parallel`, `AgentActs`, `Concession`, `Context`, `Episode`, `List`, `HeadQualifier`, `Descriptions`, `ActionState` |
| Communication | `Communication`, `Turn` (a speech turn), `Writing`, `Address`, `Author`, `Psalmist` |
| Words | `Word`, `Verb`, `Generic` |

Properties are in three layers (`bos:layer`): "Upper (language-independent)" 77, "Words" 35 and "Language" 5. Useful ones:

- Participants: `agent`, `speaker` ("always inferred, by alternation between the last two to take a turn"), `sender`, `addressee`, `recipient`, `beneficiary`, `refers_to` (what a pronoun is), `resolves_to`.
- Links between clauses: `because`, `therefore`, `though`, `if`, `unless`, `lest`, `purpose`, `result`, `condition`, `consequence`, `contrast`, `elaborates`, `grounds`, `sequence`, `circumstance`, `concession` (`conceded`), among others. Each carries `bos:reads`, a template such as `{src}, so that {dst}`.
- Fulfilment: `fulfils` (a report that a command was carried out, made "only where the text SAYS so with a pro-form"), `comes_true` ("an earlier word coming true ... made only where the text itself says so").

For Evangeliza this layer is **out of scope for a first version**. It describes Hebrew and Greek grammar. It is only needed if the app ever shows how a verse is built, or follows `claim:clause` or `claim:evidencedBy` back to a clause. Do not load it on the device.

### biblio: the text and its witnesses

Built on **LRMoo 1.1.1**: a psalm (and later a book) is a Work (`F1_Work`); the Hebrew and each translation are Expressions (`F2_Expression`); an edition or dataset is a Manifestation (`F3_Manifestation`). The vocabulary adds only what LRMoo does not:

| Term | Meaning |
|---|---|
| `biblio:Segment` | One numbered verse of one Expression's text. "Verse numbers are a reference system added to the text later." Property `segmentNumber`, and `segmentOf` (to exactly one Expression). |
| `biblio:alignedWith` | Two segments in two Expressions of the same Work render the same stretch (an English verse and the Hebrew verse it translates). "A correspondence, not an identity; where the versification of two texts differs, the alignment is not one to one." |
| `biblio:translationOf` | An Expression translated from another (R76 is derivative of). "A translation is never a new Work." |
| `biblio:Arrangement`, `ArrangementEntry`, `Section` | The order a tradition gives a collection: the Psalms in Masoretic order, Book III being Psalms 73 to 89. Properties `position`, `positionInSection`, `firstPosition`, `lastPosition`, `inArrangement`, `inSection`, `member`, `arrangementOf`, `sectionOf`. |
| `biblio:composedBy`, `biblio:superscriptionNames` | "Used only as the relation of a described claim." Authorship is a reading, never stated. |

**This is the module that connects the graph to adr-009.** Evangeliza identifies a verse as `b-c-v` independent of the version. `biblio:alignedWith` is how the Bible Ontology expresses the same idea, and it admits that numbering is not always one to one. That is RSK-012 (verse-numbering mapping to the Reina Valera files) in another form.

---

## 7. How the ontology maps onto the Evangeliza plan

| Evangeliza item | Source | What the ontology offers | Gap or risk |
|---|---|---|---|
| **FR-050** offline knowledge graph of concepts, characters and theological relationships | `.sdd/SPEC.md` | People, places, events, concepts and 157 relation types, each with a verse | Names and labels are English. Spanish naming needs its own approach (named in TASK-134). |
| **AC-FR050-01** offline traversal returns related entities and linked verse IDs | SPEC | Every claim carries `claim:verse`; the verse page scheme is `/p/<Book>.<chapter>.<verse>` | Verse IDs must be mapped to `b-c-v` (adr-009). The Book code list differs from Evangeliza's book numbers and must be mapped once. |
| **AC-FR050-02** request grounded by retrieved `[v:b-c-v]` verses; every reference backed by a sent verse | SPEC | Certainty, voice and modality help decide what may be sent as "the text says" | The Bible Ontology cites Berean verses. Evangeliza must send the verse of the **active** version (RVG, RV 1909, RV 1858), not the Berean text. |
| **WI-040 / TASK-134** choose dataset and licence (candidates: STEPBible TIPNR, Nave's Topical Bible, OpenBible.info cross-references) | `.sdd/TASKS.md`, `.sdd/PLAN.md` | The Bible Ontology is a plausible fourth candidate. Its licence (CC BY 4.0) allows reuse with credit. | Not a candidate in the approved plan. **Decision needed** (section 9). |
| **TASK-135 / adr-018** graph store: SQLite `WITH RECURSIVE` on a read-only asset DB built by `index-builder`; Room v3 as the alternative | PLAN, adr.md | Records and claims fit a node table and an edge table. The `Tie` class even models a reified edge (`source`, `target`, `relation`). | Max traversal depth and a relation whitelist are needed (section 8). Size budget counts against RSK-018. |
| **TASK-137** Pensamiento profundo mode under the Análisis bíblico instructions | TASKS | Certainty factor, voice and a "strongest first, rest on request" policy | The ontology says "no automated inference". The mode must traverse and cite, not derive. |
| **Licence and attribution** | PRODUCT, SPEC | CC BY 4.0 needs credit | Add an attribution line in Ajustes > Acerca de, and in the Play listing if the graph ships. |
| **Reina Valera text is licensed and git-ignored** | CLAUDE.md, `bible/` | The graph holds no Bible text of its own (only links to verses) | Nothing licensed must be copied into this folder or the graph build. |

### What you can reuse from each module on the device

| Module | Use on the device | Reason |
|---|---|---|
| `relation` | **Yes**, as the edge-type table (name, category, inverse label, symmetric flag, source and target kinds) | Small (157 rows) and defines what an edge means |
| `claims` | **Yes**, certainty (4 values), voice, modality as columns on each edge | Needed to ground and to filter |
| `meaning` | **Partly**: the entity class tree (63 classes) and `Individual`, `Predication`, `Tie`; not the figure and reading layers at first | The five layers are research-grade and their joins are unfinished |
| `biblio` | **Mapping only**: `alignedWith` ideas for verse mapping | Evangeliza already has adr-009 |
| `structure` | **No** | Hebrew and Greek clause grammar is far beyond a Spanish study app |

---

## 8. Design rules the ontology imposes (or suggests)

These come from the "Reasoning policy" and "Versioning" comments repeated in each file and from the FAQ's ten principles.

### Reasoning policy (must be kept in Pensamiento profundo)

- "These terms describe the graph; they are not built for automated inference over it."
- **No `owl:sameAs` between records.** `possibly_same_as` and `spoken_of_as` are readings and names, never identities.
- **No functional or inverse-functional kinship.** "The accounts name more than one father or mother for some people, and the graph keeps both."
- **No transitive chaining of images, figures, symbols or places.**
- Nothing about the records of God, the Father, Jesus or the Holy Spirit is derived by inference: "they change only by a recorded editorial decision".
- "The policy forbids derivations, not descriptions. Constraints are checked, closed-world, by the SHACL shapes ... not inferred."

**Consequence for adr-018.** A `WITH RECURSIVE` query is a form of transitive closure. It is acceptable only along relations where chaining is meaningful (for example `father_of` to build a genealogy, or `part_of`), with a hard depth limit, and never along the relations above. The store needs an allow-list of relation types that may be traversed recursively, and each hop must keep the weakest certainty on the path. A traversal result must always return its edges and their verses, never only the endpoints.

### Versioning

- "A term's address never changes and is never reused." A term whose meaning changes gets a new address; the old one gets `owl:deprecated` and `dcterms:isReplacedBy`. Additions raise the minor version, a meaning change raises the major.
- Each release is kept at its dated version IRI. Evangeliza should **pin a release** (1.8.0, 2026-11-27) in the importer and record it in the asset database.

### Principles to pass on to the AI prompt

1. Built from the text: every connection carries its verse.
2. The original language decides over a translation.
3. Record what the text says, not what it means. Anything beyond is a reading with its reader.
4. Structure, not doctrine: take no side where readers divide.
5. Readings stay readings, credited to their source.
6. Tensions stay as the text leaves them.
7. The Hebrew Scriptures keep their own voice.
8. Literal and figurative are not assumed.
9. Nothing is stated more strongly than the text states it; a path is as weak as its weakest step.
10. Hard verses are not softened.

These ten map directly to the Análisis bíblico instructions of TASK-137 and to the product's neutrality stance. The site checks its own sentences with AI readers that imitate eleven traditions (Lutheran, Reformed, Wesleyan, Baptist, Pentecostal, Catholic, Orthodox, a biblical-theological reader, a rabbi, a young African American believer, a secular scholar) and keeps a sentence only if all accept it. The site says plainly that these are AI readings, not real members of those traditions. The graph itself was largely **drafted by AI models** under the owner's direction; the About page says what each tool did. Expect errors and thin areas, which the site admits.

---

## 9. Steps ahead

Each step names its owner and the gate it must pass under the Evangeliza workflow (Read, Design, Code, Verify). No step here has started. Nothing in this list changes `.sdd/` documents; that waits for approval.

### Step 0. Decide whether the Bible Ontology is a candidate (user)

**Decision needed.** WI-040 lists three candidates (STEPBible TIPNR, Nave's Topical Bible, OpenBible.info cross-references). The Bible Ontology is not on the list. Options:

- Add it as a fourth candidate in TASK-134 (this was the first recommendation; **the owner decided otherwise on 2026-12-18**: design reference only, see `README.md`), because it is the only one with relation types, certainty and verse per link, all under CC BY 4.0).
- Use it only as a **design reference** and keep the three candidates.
- Reject it (for example for its English-only labels and the AI-drafted content).

### Step 1. Read the source repository (TASK-134, Read stage)

- Locate the public repository named in the FAQ and read `NOTICE` and `SOURCES` (the third-party terms: MACULA, Berean Standard Bible and so on). The CC BY 4.0 grant on the graph does not remove a third party's terms from its sources.
- Record the exact data format, size, and how the 11,589 records and 22,849 connections are exported (the FAQ says about 11,500 and 21,000; the home page says 11,589 and 22,849; use the release's own count).
- Find out whether the data export is a single RDF dump, per-record files, or a database, and whether the MCP server (a read-only server for AI assistants) exposes a bulk route.

### Step 2. Compare the candidates (TASK-134, Design stage)

Compare on the five axes the task already names, plus two new ones:

1. License and attribution (CC BY 4.0 here).
2. Spanish naming approach (the ontology's labels are English; names of people and places may be mapped through a Spanish table).
3. Verse-numbering mapping to the Reina Valera files (RSK-012); the verse scheme here is `Book.chapter.verse` on Berean numbering.
4. Size on the device and in the Play bundle (RSK-018). Estimate by importing a release and measuring rows and bytes.
5. Coverage: the site says the graph is "thin in places" and covers the 66 books of the Protestant canon only.
6. **New:** whether the data was drafted by AI. The user decides if that is acceptable for a feature that cites the Bible.
7. **New:** update policy (how a new release would be imported, since addresses never change).

Record the decision in the WI-040 section of `.sdd/PLAN.md` (the task says so). TASK-134 is a **user-approval gate**.

### Step 3. Design the graph schema (TASK-135, adr-018)

Starting points from this ontology (a proposal, not a decision):

- `node(id, kind, class, label_en, label_es)`, with `kind` from the 17 record kinds and `class` from the `bom:` tree.
- `edge(id, src, relation, dst, certainty, voice, modality, negated)` plus `edge_verse(edge_id, b, c, v)` using adr-009 `b-c-v` (a claim can rest on several verses).
- `relation(name, category, inverse_label, symmetric, recursive_allowed)` as a lookup table filled from `relation.ttl`.
- `meta(key, value)` holding the pinned release (`1.8.0`), the import date and the attribution text.
- Query rules: maximum depth, allow-list for recursion, weakest-step certainty along a path, and return the verses of every edge used.
- Keep the **read-only asset database built by `index-builder`** (the plan's default). The Room v3 alternative would put third-party data into the user's own database, which this data does not need.
- Open point: it must state the size budget, the migration plan if Room changes, and the maximum traversal depth, as TASK-135 requires. **Stop for user acceptance** before any code (adr-018 is `Proposed` until then).

### Step 4. Build the importer (TASK-136)

- An `index-builder` command that reads the pinned release, validates it (the SHACL shapes can be run offline with a SHACL engine, or a simpler set of checks written in Kotlin), maps verse IDs to `b-c-v`, writes the asset database, and reports counts.
- Tests: offline multi-hop traversal and verse-ID linkage (AC-FR050-01). Use **invented** fixture records, never real verse text.
- A new dependency (an RDF or SHACL library) needs approval first. A plain Turtle or JSON-LD parser in the builder, not in the app, keeps the app free of it.

### Step 5. Build Pensamiento profundo (TASK-137)

- Traverse the graph from the entities of the question, rank edges by tie strength (certainty factor times a relation weight), keep the first context small (the Navigator uses 21 records), and add the rest only on request.
- Retrieve the `[v:b-c-v]` verses of the **active version** for every edge used, and send only those as scripture. Send the edge itself as "the graph records ...", with its certainty and voice.
- Verify citations with the extraction of TASK-103: every reference in the request must be backed by a sent verse.
- Add the attribution line in Ajustes > Acerca de.

### Step 6. Keep it current

- Watch for new releases (the dated version IRIs are kept forever). Importing a new release is an `index-builder` run, a new asset database and a new app version. It is not a data migration on the device.

### Questions to take to the user

1. Is the Bible Ontology accepted as a TASK-134 candidate, or only as a design reference?
2. Is AI-drafted graph content acceptable for a feature that tells users what "the Bible says"?
3. Should labels be shown in Spanish only, English as a fallback, or mixed? Who maintains the Spanish names?
4. Which relation categories matter first (Kinship, Places, Verse to verse, Concepts, Father, Son & Spirit)? A first import of only these keeps the size small.
5. Are the claims of a character (for example an accusation) shown to the user at all, or only the narrator's?

---

## 10. Glossary

| Term | Meaning here |
|---|---|
| **Claim** | One relation of the graph, with its verses, certainty and voice. |
| **Voice** | Whose claim it is: the narrator, a speaker in the text, or a reader. |
| **Record** | A person, place, event, concept, object and so on; the site gives each its own page `https://bibleontology.org/e/<id>`. |
| **Verse page** | `https://bibleontology.org/p/<Book>.<chapter>.<verse>`. |
| **Structure id** | A clause address such as `https://bibleontology.org/structure/John.3.16#cl0`. |
| **Tie** | A reified link with a strength used by the navigator. |
| **Tenor and vehicle** | The thing a figure is about (tenor) and the image used to say it (vehicle), after I. A. Richards. |
| **LRMoo** | The IFLA library reference model in OWL (Work, Expression, Manifestation). |
| **OntoLex-Lemon** | The W3C model for lexicons, used by the word layer. |
| **SHACL** | The W3C language for checking graph shape; here it checks, it never infers. |
| **MACULA** | The Hebrew, Aramaic and Greek linguistic datasets the graph is built from. |
| **Named graph** | A set of triples held under one name; in the RDF 1.1 export, one per voice. |

---

## 11. What was checked, and what was not

Checked:

- All five files parse as Turtle with `rdflib` 7.6.0 (triples: biblio 104, claims 255, meaning 761, relation 1,883, structure 1,313).
- All counts in sections 2 to 6 come from parsing those files. The shape count (221) and the SPARQL-shape count (10) come from reading the published shapes page, which is not in this folder.
- The site's home page, FAQ, `/ns/structure`, `/ns/relation`, `/ns/meaning`, `/ns/claim`, `/ns/biblio`, `/ns/shapes` and `/ns/word` were fetched on 2026-12-18.

Not checked or not possible:

- **The Reddit thread** (first reference below) could not be read: the site refused an automated request (HTTP 403). Its design arguments are therefore **not** summarised here. Read it by hand and add what matters (the thread title speaks of "design choices and open questions").
- The graph data itself, its repository, `NOTICE` and `SOURCES` files, and the MCP page were not read in depth. Step 1 covers them.
- No SHACL validation, no size measurement and no import was run.
- The numbers of records and links on the home page and in the FAQ differ (11,589 and 22,849 against about 11,500 and 21,000). The site's own numbers change between releases.

---

## References

The links below are the ones the project owner supplied to support the documentation.

- https://www.reddit.com/r/semanticweb/comments/1x40bn1/bible_ontology_design_choices_and_open_questions/
- https://bibleontology.org/
- https://bibleontology.org/ns/structure
- https://bibleontology.org/ns/relation
- https://bibleontology.org/ns/meaning
- https://bibleontology.org/ns/claim
- https://bibleontology.org/ns/biblio

Pages read in addition, linked from those: `https://bibleontology.org/faq`, `https://bibleontology.org/about`, `https://bibleontology.org/ns/shapes`, `https://bibleontology.org/ns/word`.

Standards named by the ontology: RDF 1.1 and 1.2, RDFS, OWL 2, SKOS, Dublin Core Terms, OntoLex-Lemon, SHACL, PROV-O, DQV, LRMoo 1.1.1 (IFLA), WordNet (lexicographer files and verb classes), Rhetorical Structure Theory.

Evangeliza documents this connects to: `.sdd/SPEC.md` (FR-050, AC-FR050-01, AC-FR050-02), `.sdd/PLAN.md` (WI-040), `.sdd/TASKS.md` (TASK-134 to TASK-137), `adr.md` (adr-009, adr-018 once proposed), RSK-011, RSK-012, RSK-013 and RSK-018.
