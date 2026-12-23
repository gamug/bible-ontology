# SHACL shape plan (WI-009)

Drafted on 2026-12-21 for the owner's agreement. It follows `FR-004` and `AC-FR004-01` ("shapes that constrain every ontology class, edge, and provenance field"), adr-002 (pySHACL), adr-010 (closed-world checks, no reasoner) and adr-015 (six ontology files, one shapes file each). The term list is `docs/design/ontology-terms.md`.

## 1. Owner decisions (2026-12-21)

1. **Strictness:** class shapes are closed on the declared terms (`sh:closed true`). A property the ontology does not declare, such as a misspelled `bo:labelEN`, is a violation. Each closed shape lists `rdf:type` in `sh:ignoredProperties`.
2. **Cross rules:** rules that compare several triples are written as SHACL-SPARQL constraints inside the shape files, so every rule is in Turtle and any SHACL engine can enforce it.
3. **Severity:** structural faults are `sh:Violation`. Gaps the sources really have are `sh:Warning`, reported but never blocking.

## 2. Files and what each constrains

| Shapes file | Targets | Main rules |
|---|---|---|
| `ontology/shapes/core.ttl` | `Claim` | Exactly one `claimSubject`, `claimObject`, `claimPredicate` (a property) and `source` (a `Source`). Signals (`marker`, `votes`, `score`) have the right datatype and are never mixed on one claim. A shortcut triple exists for every claim (SPARQL). `noVerseInSource` true means no `backedBy`; otherwise a warning when `backedBy` is missing. |
| `ontology/shapes/provenance.ttl` | `Source` | `sourceName`, `pinnedVersion`, `licence` and `attribution` are required, non-empty strings; `sourceUrl` and `changeNote` are optional strings. |
| `ontology/shapes/passage.ttl` | `Book`, `Passage`, `AlignmentClaim` | `Book`: `usfmCode` matches the 66 codes, `bookOrder` 1 to 66, one book per code and per order. `Passage`: one `book`, endpoints positive, `fromOrdinal` and `toOrdinal` equal book x 1,000,000 + chapter x 1,000 + verse (SPARQL), from not after to, `wholeChapter` true exactly when the range is verse 1 to 999 of one chapter. `AlignmentClaim`: both ends are passages. |
| `ontology/shapes/entities.ttl` | `Person`, `Group`, `Place`, `OtherName`, `NameForm`, `Location`, `AiDescription` | `sourceTag` and `labelEn` required. `NameForm` has `originalText` and `occursIn`; a form with no `originalText` or no `occursIn` is a warning (adr-017, adr-020). `Location` has latitude in -90..90, longitude in -180..180, a `confidence` with no bound (the source's scores reach 500 and above, and a negative one is a rejected identification, adr-022; a missing one is a warning) and a `source`; no OSM-marked value is accepted (adr-014). `AiDescription` has `aiGenerated` true, `aiField` in the four allowed values, `aiModel`, `generatedOn` and exactly one `describes`. A `wikidataId` that is missing is a warning. |
| `ontology/shapes/topics.ttl` | `Topic`, `SearchTopic` | `Topic`: `sourceTag`, `labelEn`, `depth` of at least 1 (a first-level line is depth 1, as the research notes count levels), at most one `parentTopic`, and a depth that is one more than the parent's, or 1 when there is no parent (SPARQL). A `seeAlso` target that is missing is a warning when `unresolvedTarget` is present. `SearchTopic`: label required; `relevantTo` carries its score on the claim, never on the topic, and only a `relevantTo` claim carries one. `hasSubtopic` counts as a parent like its inverse `parentTopic`, and `unresolvedTarget` belongs only on a topic's `seeAlso` claim. |
| `ontology/shapes/edges.ttl` | the relation properties and `NameMatch` | Each relation's domain and range as in section 3 of the term list. Every shortcut triple has a claim (SPARQL, the reverse of the core rule). `NameMatch`: one `nameMatchTarget`, `method` in `exact-normalised`, `alias` or `ai-suggested` (an `ai-suggested` match also has the AI flag, model, date and reason, adr-028), `ambiguous` true exactly when `candidateCount` is above 1. `crossReference` carries at least 10 votes, and only it carries votes. `marker` belongs only on family and tribe claims. A `NameMatch` has a `Topic` subject and neither `claimObject` nor `claimPredicate`. A `PlaceMatch` (adr-030) has one `geocodedPlaceId`, one `placeMatchTarget` that is a `Place`, a `method` of `name-match` (with exactly one candidate) or `ai-suggested` (with the same AI rules), the same `ambiguous` rule, a minted geocoded-place node as `claimSubject`, and no `claimObject`, `claimPredicate` or `nameMatchTarget`. The shortcut rule covers the family, tribe, location, cross-reference, alignment, topic and name relations (`hasForm`/`formOf`, `occursIn`); `describes` needs no claim, because AI text is kept apart from every arc (adr-013). |

## 3. How the shapes are tested

- Small invented fixtures under `tests/fixtures/shapes/`, one conforming and several violating files per shapes file. A violating fixture names the one rule it breaks and the test asserts that exact rule fails.
- A shared test helper loads the ontology files and one shapes file, then runs pySHACL (RDFS inference off, adr-010).
- A coverage test checks that every class declared in `ontology/*.ttl` is a `sh:targetClass`, and every property is a target or the path of a property shape that a targeted shape uses, so a new term without a shape fails the build. A second test validates one graph that uses every class and relation against all shapes files together. This is the check for `AC-FR004-01`.
- Each rule is first written as a failing fixture test (test first), as in WI-008.

## 4. Proposed tasks

| Task | Output |
|---|---|
| TASK-030 | Test helper, fixture folder and `shapes/core.ttl` (`Claim`) |
| TASK-031 | `shapes/provenance.ttl` (`Source` and the provenance fields) |
| TASK-032 | `shapes/passage.ttl` (books, passages, the ordinal rule, alignment) |
| TASK-033 | `shapes/entities.ttl` |
| TASK-034 | `shapes/topics.ttl` |
| TASK-035 | `shapes/edges.ttl` (relations, `NameMatch`, the shortcut-has-claim rule) |
| TASK-036 | Coverage test over every ontology term; WI-009 checked |

The CI gate that runs the shapes on every pull request belongs to WI-020 (as `README.md` and the changelog say), so these tasks add pytest tests only.

## 5. Not decided here

- **Chain depth (`suggestedMaxDepth`):** the owner decided on 2026-12-21 that these numbers are not set in advance, because depth is too sensitive a feature to fix a priori. The decision is taken when the knowledge graph is evaluated, from the depths the real conversions measure. Until then the property stays without values and no shape checks a depth limit, other than the topic depth rule above.
- The per-source book-code properties stay unconstrained until a conversion verifies them against a real file.
