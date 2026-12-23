# Ontology class and property list (approved by the owner, WI-008)

Drafted on 2026-12-21 from the Accepted records adr-007 to adr-014 and the research notes in `docs/research/`. The owner approved the list on 2026-12-21; TASK-024 to TASK-027 wrote it as Turtle in `ontology/`. This approved list is the starting point for the Turtle: a change made while writing it is noted in `.sdd/CHANGELOG.md`. Every count and field name from a source is confirmed against the real file at import (WI-012 onward), never taken from this list.

Conventions: prefix `bo:` is `https://gamug.github.io/bible-ontology/ns#` (adr-008). Terms are English `UpperCamelCase` classes and `lowerCamelCase` properties. OWL axioms are descriptive, no reasoner runs, and checks are SHACL (adr-010). No `owl:sameAs`, no identity property of any kind.

## 1. Files (adr-009)

| File | Holds |
|---|---|
| `ontology/core.ttl` | ontology header, `Source`, `Claim` and the claim properties |
| `ontology/passage.ttl` | `Book`, `Passage`, alignment |
| `ontology/entities.ttl` | `Person`, `Group`, `Place`, `OtherName`, `NameForm`, `Location`, `AiDescription` |
| `ontology/topics.ttl` | `Topic`, `SearchTopic` and their arcs |
| `ontology/edges.ttl` | relation properties (family, cross-reference, match, location) |
| `ontology/provenance.ttl` | provenance properties |
| `ontology/shapes/*.ttl` | one SHACL file per ontology file (WI-009) |

## 2. Classes

| Class | Subclass of | Meaning | Record |
|---|---|---|---|
| `Source` | none | One pinned source (TIPNR, TVTMS, Nave's, an OpenBible dataset) with licence and attribution | adr-014 |
| `Claim` | none | The record of one arc: subject, predicate, object, source, signal, backing passages | adr-010 |
| `AlignmentClaim` | `Claim` | A TVTMS arc between passages of two numbering traditions | adr-007 |
| `NameMatch` | `Claim` | A labelled match between a Nave's topic and a TIPNR name; never identity | adr-012 |
| `PlaceMatch` | `Claim` | A labelled match between a geocoded place, named by its OpenBible place id, and a TIPNR place; never identity | adr-030 |
| `Book` | none | One of the 66 books of the Protestant canon, keyed by USFM code | adr-008 |
| `Passage` | none | A verse, range, or whole chapter with ordinal bounds | adr-007 |
| `Person` | none | A TIPNR individual | adr-011 |
| `Group` | none | A TIPNR group, defined by the measured `Type` value | adr-011 |
| `Place` | none | A TIPNR place | adr-011 |
| `OtherName` | none | Any other TIPNR proper noun, including records flagged `excluded` | adr-011 |
| `NameForm` | none | One original-language form of a name with its occurrences | adr-011 |
| `Location` | none | One coordinate candidate for a place, with confidence and source | adr-011 |
| `AiDescription` | none | An AI-written TIPNR description (`@Briefest`, `@Brief`, `@Short`, `@Article`), one node per record and field, in its own `description` shard of the `tipnr` source | adr-013 |
| `Topic` | none | One Nave's line (heading or subtopic) | adr-011 |
| `SearchTopic` | none | An OpenBible search topic, labelled "what people search for" | adr-011 |

No disjointness is declared between `Person`, `Group` and `Place`, because ten TIPNR records are both person and place (adr-011). A shared parent class `NamedEntity` is not proposed: the shapes constrain each class on its own.

## 3. Object properties

| Property | Domain | Range | Inverse | Notes |
|---|---|---|---|---|
| `claimSubject` | `Claim` | any | none | Subject of the arc the claim records |
| `claimObject` | `Claim` | any | none | Object of the arc |
| `claimPredicate` | `Claim` | property | none | The shortcut property the claim stands for |
| `source` | `Claim`, `Location`, `AiDescription` | `Source` | none | Where the data comes from |
| `backedBy` | `Claim` | `Passage` | none | Backing passages where the source gives them (adr-010) |
| `book` | `Passage` | `Book` | none | Book of the passage |
| `alignsTo` | `Passage` | `Passage` | symmetric | Shortcut for `AlignmentClaim` |
| `parentOf` | `Person`, `Group` | `Person`, `Group` | `childOf` | Direct parent only; marker `a` never lands here (adr-017) |
| `ancestorOf` | `Person`, `Group` | `Person`, `Group` | `descendantOf` | Marker `a` ancestry; `d` and `f` carried as claim qualifiers |
| `siblingOf` | `Person`, `Group` | `Person`, `Group` | symmetric | Only where the source attests it (adr-017) |
| `partnerOf` | `Person`, `Group` | `Person`, `Group` | symmetric | Only where the source attests it (adr-017) |
| `memberOfTribe` | `Person` | `Group` | none | Tribe or nation as a relation, not a class (adr-011) |
| `hasForm` | `Person`, `Group`, `Place`, `OtherName` | `NameForm` | `formOf` | One name form, modelled once |
| `occursIn` | `NameForm` | `Passage` | none | Occurrence of a form; carries no repeated form text |
| `hasLocation` | `Place` | `Location` | none | Several allowed; no precedence asserted |
| `describes` | `AiDescription` | entity | none | The only link from an AI description to the graph; no arc, shape or other class refers to a description, so deleting the `description` shard changes no other shard |
| `parentTopic` | `Topic` | `Topic` | `hasSubtopic` | Nave's nesting, depth measured |
| `seeAlso` | `Topic` | `Topic` | none | Nave's cross-reference; unresolved targets carry the raw text instead |
| `topicPassage` | `Topic` | `Passage` | none | The verses attached to a Nave's line |
| `nameMatchTarget` | `NameMatch` | entity | none | The TIPNR side of a match; the Nave's side is `claimSubject` |
| `placeMatchTarget` | `PlaceMatch` | `Place` | none | The TIPNR side of a place match; the geocoded side is the claim subject, a node minted from the OpenBible place id (`.../id/geocoded-place/<id>`), also kept readable in `geocodedPlaceId`. The node has no type and no other triple; a later task links the `Location` nodes to it |
| `crossReference` | `Passage` | `Passage` | none | OpenBible arc with 10 or more votes, target as from-to bounds |
| `relevantTo` | `SearchTopic` | `Passage` | none | OpenBible topical passage arc |

## 4. Datatype properties

Single-valued properties are declared `owl:FunctionalProperty` (in `passage.ttl`: `book`, `usfmCode`, `bookOrder`, the endpoint and ordinal properties, and `wholeChapter`). The declaration is descriptive; no reasoner is run (adr-010). The three per-source book-code properties are not functional until a conversion verifies them. In `entities.ttl` the functional ones are `sourceTag`, `labelEn`, `sourceType`, `excluded`, `originalText`, `translatedName`, `dStrong`, `latitude`, `longitude`, `confidence` and the five AI description fields; `wikidataId` and `tipnrTag` are not, because a record may carry several or an unmatched state. In `passage.ttl` `subjectNumbering` and `objectNumbering` are functional too. In `topics.ttl` `depth` is functional. In `edges.ttl` the functional ones are `method`, `ambiguous`, `candidateCount` and `nameMatchTarget`, because adr-012 writes one `NameMatch` claim per candidate.

| Property | Domain | Range | Notes |
|---|---|---|---|
| `usfmCode` | `Book` | string | Canonical key, for example `GEN` |
| `bookOrder` | `Book` | integer | 1 to 66, canonical order |
| `tipnrBookCode`, `naveBookCode`, `openbibleBookCode` | `Book` | string | One crosswalk property per source (adr-008) |
| `fromChapter`, `fromVerse`, `toChapter`, `toVerse` | `Passage` | integer | Endpoints; whole chapter uses verse 1 to 999 |
| `fromOrdinal`, `toOrdinal` | `Passage` | integer | book x 1000000 + chapter x 1000 + verse (adr-007) |
| `wholeChapter` | `Passage` | boolean | True for a chapter reference |
| `sourceTag` | entities, `Topic` | string | The source's own stable key (adr-008) |
| `labelEn` | entities, `Topic`, `SearchTopic` | string | English label |
| `sourceType` | entities | string | The type word the source gives the record, as written, such as `Male` or `Time` for TIPNR; optional (adr-018) |
| `excluded` | `OtherName` | boolean | TIPNR `EXCLUDED OTHER` records, imported flagged |
| `originalText` | `NameForm` | string | Hebrew or Greek form; optional, its absence is a warning (adr-017) |
| `translatedName` | `NameForm` | string | Form's translated name |
| `dStrong` | `NameForm` | string | Disambiguated Strong's number |
| `latitude`, `longitude` | `Location` | decimal | Coordinates only; no geometry or images (adr-014) |
| `confidence` | `Location` | decimal | Identification confidence from the source |
| `wikidataId` | `Place`, `Location` | string | Identifier only |
| `tipnrTag` | `Location` | string | Join key to TIPNR; the join has unmatched states (adr-011) |
| `depth` | `Topic` | integer | Measured nesting depth, not capped at 3 |
| `unresolvedTarget` | `Claim` | string | Raw `see` text that matches no topic |
| `marker` | `Claim` | string | Family marker `?`, `d`, `a`, `f`, exactly as attested |
| `descentKind` | `Claim` | string | Qualifier for `d` and `f` |
| `votes` | `Claim` | integer | OpenBible cross-reference votes |
| `score` | `Claim` | decimal | OpenBible topical score; on the arc only |
| `noVerseInSource` | `Claim` | boolean | True when the source gives no backing passage; verses are never invented |
| `geocodedPlaceId` | `PlaceMatch` | string | The OpenBible place id of the geocoded side of a place match (adr-030) |
| `method` | `NameMatch`, `PlaceMatch` | string | On a name match: `exact-normalised`, `alias` or `ai-suggested` (adr-028). On a place match: `name-match` (one candidate) or `ai-suggested` (adr-030) |
| `aiReason` | `NameMatch`, `PlaceMatch` | string | The model's reason for an `ai-suggested` match (adr-028, adr-030) |
| `ambiguous` | `NameMatch`, `PlaceMatch` | boolean | True when several candidates exist |
| `candidateCount` | `NameMatch`, `PlaceMatch` | integer | Number of TIPNR candidates |
| `subjectNumbering`, `objectNumbering` | `AlignmentClaim` | string | Numbering tradition of each end: `english`, `hebrew`, `latin` or `greek` (adr-024) |
| `sourceName`, `pinnedVersion`, `licence`, `attribution`, `sourceUrl`, `changeNote` | `Source` | string | Provenance fields every arc inherits through `source` (`FR-006`, adr-014) |
| `aiGenerated` | `AiDescription`, `NameMatch`, `PlaceMatch` | boolean | Always true |
| `aiField` | `AiDescription` | string | `Brief`, `Short`, `Article`, or `Briefest` |
| `aiModel`, `generatedOn` | `AiDescription`, `NameMatch`, `PlaceMatch` | string, date | On a description: the model and the date text that the TIPNR header states for `@Brief`, `@Short` and `@Article` (Claude 3 Opus, April 2024), `unknown` for `@Briefest` and anything the header does not state (adr-013). On a match: the model and date of the suggestion (adr-028, adr-030) |
| `descriptionText` | `AiDescription` | string | The AI-written text, kept apart from all arcs |

## 5. Annotation properties

| Property | Meaning |
|---|---|
| `chainable` | Marks a relation whose chains are meaningful; consumers may follow it (adr-010) |
| `suggestedMaxDepth` | Recommended maximum chain depth; enforcement belongs to the consumer |

`chainable` is true on `parentOf`, `childOf`, `ancestorOf`, `descendantOf`, `siblingOf`, `partnerOf`, `parentTopic`, `hasSubtopic`, `seeAlso` and `crossReference`, the allow-list of adr-010. `suggestedMaxDepth` is declared but carries no value yet: no record states a depth, so none is invented. The owner decided on 2026-12-21 to take this decision when the knowledge graph is evaluated, not a priori.

## 6. Owner decisions (2026-12-21)

1. **Shortcut triples:** both everywhere, as adr-010 says. Every arc has a claim and a shortcut triple, kept consistent by a shape.
2. **Provenance fields:** on `Source`, linked from each claim. A shard is read together with the `Source` file.
3. **Names:** prefix `bo:`, English `UpperCamelCase` classes and `lowerCamelCase` properties.
4. **Languages:** English only for now. Translation is left to consumers through USFM codes and Wikidata identifiers; labels may be language-tagged later without a structural change.
5. **Deferred terms:** nothing for the Adventist lens (DA-033), TIPNR descriptions beyond the AI ones, Bible Ontology bridges, or Nave's `Person` and `Event` CSVs. They need their own records first. The owner was not asked about this point separately; it follows the audit and is open to change.

## 7. Tasks (in `.sdd/TASKS.md`)

| Task | Output |
|---|---|
| TASK-024 | `core.ttl` and `provenance.ttl`, parsed by a test with `rdflib` |
| TASK-025 | `passage.ttl` with `Book`, `Passage`, and the ordinal rule documented |
| TASK-026 | `entities.ttl` |
| TASK-027 | `topics.ttl` and `edges.ttl` |
| TASK-028 | Tests: every term is declared once, has a label and a comment, and no `owl:sameAs` appears; WI-008 checked |
