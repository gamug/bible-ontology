# STEPBible-Data: capabilities, limitations and findings

Research note of 2026-12-18 about `https://github.com/STEPBible/STEPBible-Data`, a candidate for the offline knowledge graph (FR-050, WI-040, TASK-134). It decides nothing. It is written to be read later and compared with `bible-ontology.md`.

> **Decisions:** the owner's answers to the questions in this note are recorded in [`README.md`](README.md). The questions below are kept as the record of what was asked.

**How this was checked.** I read the repository README and its file listing through the GitHub API, then downloaded two data files (TIPNR, TVTMS) to a scratch folder outside the project and read their headers and records. Numbers marked *(counted)* come from parsing the TIPNR file. Everything else comes from the repository README or file headers and is quoted or paraphrased. I did **not** open the Hebrew and Greek text files (TAHOT, TAGNT), the lexicons or the morphology files beyond their names, sizes and README descriptions.

---

## 1. The short answer

- **STEPBible-Data is a set of datasets, not an ontology.** There is no RDF, no OWL, no class tree and no typed relation vocabulary. It is tab-separated text files with a custom multi-line record format.
- The part that matters for a knowledge graph is **TIPNR**: every proper noun in the Bible (people, places, a few other things), one record per individual, with **parents, siblings, partners, offspring, tribe or nation, all references, and place coordinates**. It is a **people-and-places graph with family links**, nothing more.
- It has **no concepts, no themes, no theological relations and no cross-references**. FR-050 asks for "concepts, characters, and theological relationships"; this repository covers **characters and places** only. The rest would have to come from another source (Nave's Topical Bible and the OpenBible.info cross-references are the other two WI-040 candidates).
- **The core data is scholarly (Tyndale House, Cambridge), and the AI-written part is small, labelled and separable.** This answers the concern about the Bible Ontology (section 5).
- The licence is **CC BY 4.0** (attribution required), with **one non-commercial exception** (`TTESV`, CC BY-NC) that must stay out of the app.

---

## 2. What the repository is

| Fact | Value | Source |
|---|---|---|
| Owner | STEPBible.org, a UK Charitable Incorporated Organisation (#1193950); data created by Tyndale House, Cambridge | README |
| Licence | **CC BY 4.0**: use in software and publications without asking, change and record the changes, credit "STEP Bible" linked to www.STEPBible.org | README, TIPNR and TVTMS headers |
| GitHub licence field | Empty. The licence is declared in the README and in each file header, not in a `LICENSE` file | GitHub API |
| Created / last commit | 2018-01-16 / 2026-11-02 ("Licence summary clarified") | GitHub API |
| Popularity | 234 stars; repository size about 750 MB (the older formats are kept) | GitHub API |
| Format | UTF-8 plain text, tab-separated; one-line records by default; multi-line records separated by a line starting with `$` | README |
| Reference style | UBS-based three-letter book codes and dots, for example `Gen.1.10-12`, `1Ki.2.4,5`, `Job.1.3--2.4` | README |
| Contact for errors | A public list of reported errors and an email address are given in the README | README |

The stated aim is "reliable and freely usable data for studying the Bible without any denominational or doctrinal bias", and much of it "has been compared with non-public sources so that differences can be checked by Tyndale scholars".

### Directories and files (sizes from the listing)

| Dataset | What it holds | Size | Useful for FR-050? |
|---|---|---|---|
| **TIPNR** (`Proper Nouns/`) | Every proper noun, one record per individual person, place or thing, with forms in Hebrew and Greek, family links and all references | 8.2 MB | **Yes, the core** |
| **TVTMS** (`Versification/`) | The verse-numbering differences between English, Hebrew, Latin and Greek traditions, with rules to re-number a whole Bible | 5.8 MB | **Yes, for verse mapping (RSK-012)** |
| TAHOT (4 files) | Hebrew Old Testament, every word tagged with lexical, morphological and semantic data | about 70 MB in 4 files | No for v1 (word-level original-language study) |
| TAGNT (2 files) | Greek New Testament (NA27/28, TR and other editions), every word tagged | about 30 MB in 2 files | No for v1 |
| TBESH, TBESG | Brief Hebrew (abridged BDB) and Greek lexicons linked to extended Strong numbers | 3.3 MB, 4.7 MB | Optional, for word study |
| TFLSJ (2 files) | Full LSJ Greek lexicon | 24 MB + 8 MB | No |
| TEHMC, TEGMC | Expanded morphology codes | 0.4 MB, 0.5 MB | No |
| TTESV | Tags for the ESV translation text | 4.4 MB | **Excluded: CC BY-NC (non-commercial)**, and it carries ESV text |
| `Older Formats/`, `Tagged-Bibles/Arabic Bibles` | Previous formats of the same data | | No |

**Announced but not yet available** (README "Datasets coming"): TAGOT (Greek Old Testament), TFBDB (full BDB lexicon), TOTMM and TNTMM (manuscript variants), and **TBCWG** (Biblical concept word groups, "created by Claude 3 AI"). TBCWG would be the only concept layer in the repository, and it is AI-made and not yet released.

---

## 3. TIPNR in detail (the dataset that matters)

**Name:** Translators Individualised Proper Names with all References. "Proper Nouns in the ESV (+ differences in KJV & NIV) with unique tag for each individual and location."

### Contents *(counted from the file, 4,252 records)*

| Category | Records |
|---|---|
| PERSON | about 3,130 |
| PLACE | about 997 |
| OTHER | about 103 |
| EXCLUDED OTHER | 11 |
| PLACE+PERSON | 10 |

About **1,718** of the 4,251 headers have a parents field filled in. The file says individuals are separated "into individual people & places & things": for example one record per man named Zerah, not one per name.

### Record layout

A record starts with a `$==========` line naming its category. Its first line holds the fields of the individual, and the indented `–` lines are sub-records, one per form of the name. The fields, as the file's own description gives them:

| Field | Content |
|---|---|
| UnifiedName=uStrong | A unique tag such as `Aaron@Exo.4.14-Heb=H0175`: the common ESV form, then `@`, the first certain reference; a trailing `-Book` shows the last book where the individual appears |
| Description | For example "Man living at the time of the Patriarchs" |
| Parents, Siblings, Partners, Offspring | Lists of unique tags (so family links are **edges between records**) |
| Tribe/Nation | For example "Tribe of Judah" |
| Summary | A standard sentence built from those fields |
| Type | Male, Female, Group, Place, Language, Time, Supernatural, Musical, Star, Title, Other |
| Sub-records | Each form of the name: Hebrew or Greek text, translated name, **disambiguated Strong number (dStrong)**, and **all references** where that form occurs |
| `@Briefest`, `@Brief`, `@Short`, `@Article` | Descriptions of 3 words, 10 words, one sentence and up to six paragraphs |
| Places | Links to Google Maps and PalOpenMaps with **latitude and longitude** (geolocation "based on OpenBible") |

Markers on family links record uncertainty: `(?)` an ambiguous decision, `(d)` a group or nation descended from the parent, `(a)` an ancestor rather than a parent, `(f)` a founder. The file says its decisions are "based on maximum links, minimum anonymous individuals, and maximum coherence with the Hebrew text, in that order", and ambiguous genealogies are discussed in a public document it links to.

Example (real data, Salma, 1 Chronicles 2:51; only structure shown): man from the tribe of Judah; parent Hur; sibling list (Uri, Shobal, Hareph and others); offspring Bethlehem (marked `(f)`, founder); form `Salma` = `H8007` with references `1Ch.2.51; 1Ch.2.54`.

### Size on the device *(counted)*

| Variant | Bytes |
|---|---|
| Full file | 8,202,454 (about 1.9 MB compressed) |
| Without the four description fields | 3,808,162 (about 0.7 MB compressed) |

An `index-builder` that loads people, places, family edges and references into SQLite will be of the same order or smaller, well under what RSK-018 is likely to allow, but this was **not measured**.

---

## 4. TVTMS: the verse-numbering key

TVTMS records "all the versification differences" between the traditional Hebrew, Latin and Greek texts and an English standard (now KJV-based; the file was NRSV-based until December 2024), and gives **rules** such as "if this chapter has 29 verses, it is using Greek versification", so that a whole Bible can be re-numbered to another tradition. It also gives machine mappings (`jsword_mappings`) such as `2Cor.13.13=2Cor.13.14`.

Why it matters: every TIPNR reference uses **standard English versification**. Evangeliza stores verses as `b-c-v` (adr-009) over three Reina Valera files, whose numbering can differ from English in places (RSK-012). TVTMS is the published tool for that mapping. **Not checked:** how well it covers the specific differences of RVG 2004, RV 1909 and RV 1858; that needs a test over the real files.

---

## 5. The AI question (your concern)

| Part | Who made it |
|---|---|
| Names, forms, Strong numbers, **all references**, parents, siblings, partners, offspring, tribe, type, coordinates | Tyndale House and STEPBible scholars (README), with geolocation from OpenBible |
| `@Brief`, `@Short`, `@Article` descriptions in TIPNR | "Adapted from the output by **Claude 3 Opus AI in April 2024**" (the file header says so for each of the three fields); `@Briefest` is described as non-standard and frequently missing |
| The `#` summary sentence | Generated from the structured fields (a template), not free AI text |
| TBCWG concept groups (not released) | "created by Claude 3 AI" |

The AI text is **in separate fields**, named in the file header and the README. An importer can skip it without losing any link, reference or family relation. The scholarly data is the part FR-050 needs for "linked verse IDs"; the AI descriptions are the part most likely to say something the Bible does not. Compared with the Bible Ontology (relations, certainty and many sentences drafted by AI), the exposure here is much smaller and easy to switch off. **It is not zero**: if the app shows `@Article` text, it would be showing AI-written text about biblical people, and it should be labelled as such.

**Decision needed (yours):** use the descriptions with an "AI-written" label, or leave them out and show only the structured data.

---

## 6. Capabilities

1. **Named individuals with stable tags.** 4,252 records, each unique, so "which Zerah is this" has an answer.
2. **Family graph.** Parents, siblings, partners and offspring give `parent_of`, `sibling_of`, `partner_of` edges, with markers for uncertain, ancestral, founder and descended relations.
3. **Exhaustive references.** Every form of every name lists every verse where it occurs (standard English numbering). This directly supports AC-FR050-01 ("linked verse IDs") and the rule that every reference sent to the model is backed by a verse (AC-FR050-02).
4. **Places with coordinates**, usable for a map or for "where" questions.
5. **Original-language links.** Each form is tied to a Hebrew or Greek form and a disambiguated Strong number; this also reaches the lexicons (TBESH, TBESG) if word study is wanted later.
6. **A versification method** (TVTMS) that is better documented than anything else among the WI-040 candidates.
7. **Maintained.** Last commit 2026-11-02; public error list; corrections welcomed.
8. **Simple to import.** Plain tab-separated UTF-8 with documented fields, no RDF toolchain, no new dependency in the app. A parser belongs in `index-builder`.
9. **A permissive licence** for the files that matter (CC BY 4.0; the file headers even allow sending the data to AI servers).

---

## 7. Limitations and risks

1. **Not an ontology and not a theological graph.** No classes, no concepts, no themes, no cross-references, no relation types beyond family and "place of". "Characters, concepts and theological relationships" (FR-050) is only partly covered. Pensamiento profundo would have no way to answer a question such as "what does the Bible say about forgiveness" from this data alone.
2. **No certainty or voice per link.** Only the family markers `(?)`, `(d)`, `(a)`, `(f)`. There is nothing like the Bible Ontology's four-step certainty, so the "weakest step" rule would have to be built from those markers.
3. **English names.** Tags use ESV, KJV and NIV forms (`Abraham`, `Zerah`). Spanish names (`Abraham`, `Zera`, `Moisés`, `Jerusalén`) need a mapping table that nobody supplies. This is the "Spanish naming approach" of TASK-134. The Hebrew and Greek forms and Strong numbers are a bridge, but not a Spanish label.
4. **English versification.** All references need mapping to `b-c-v` of the Reina Valera files (TVTMS helps; unproven for these files; RSK-012).
5. **Custom, multi-line format.** Records mix fields, sub-records and long prose in one file, with a leading byte-order mark, stray control characters and a "regex extract" recipe in the header. A robust parser needs tests against the real file. Mixed-quality lines (tabs, `>` markers, comments) are normal.
6. **Names only.** The graph links individuals, not events, speeches, covenants or things that happened. "Who did what to whom" is out of scope.
7. **Uneven descriptions.** `@Briefest` is "frequently missing"; descriptions are AI-written; some records are single mentions ("Man living at the time of ..."), and many individuals have no parents recorded (roughly 1,700 of 4,250 have them *(counted)*).
8. **Licence details to respect.**
   - **Credit "STEP Bible" with a link to www.STEPBible.org**, and Tyndale House (the file headers add this).
   - The headers ask users **not to post copies of the file elsewhere**, "so that this remains the single up-to-date source". Bundling a derived database in the app is "include in software" and is allowed, but **do not commit the raw TIPNR file into the Evangeliza repository**. Let `index-builder` download a pinned commit.
   - Changes you make must be recorded and available to later users.
   - **`TTESV` is CC BY-NC and carries ESV text: never use it.** The ESV is itself copyrighted; TIPNR quotes only names, which the repository treats as data.
   - The repository has no `LICENSE` file, so a legal reading rests on the README and the file headers. Ask STEPBible for written confirmation if the app is ever sold.
9. **Not all content is final.** TBCWG, TAGOT, TFBDB, TOTMM and TNTMM are "still being finished and/or being checked".
10. **Coordinates are embedded in map URLs**, not in their own columns; extraction needs a pattern, and some places have none.
11. **Single-source dependency.** One small organisation maintains it. Pin a commit and keep the importer reproducible.

---

## 8. Fit with the Evangeliza plan

| Item | Fit |
|---|---|
| FR-050, AC-FR050-01 (offline traversal returns related entities and linked verse IDs) | **Good for people and places** (family edges with verses). **Poor for concepts and theology.** |
| AC-FR050-02 (every reference in the request backed by a retrieved `[v:b-c-v]` verse) | Good: references are exhaustive per form of a name. Mapping to the active version is required. |
| adr-018 (read-only asset DB by `index-builder`, SQLite `WITH RECURSIVE`) | Good: about 4,250 nodes, a few thousand family edges, and a references table. Family traversal (ancestors, descendants, siblings) is the natural recursive query; the depth is bounded by the genealogies themselves. Places and "other" records have no recursive relation. |
| Licence (TASK-134) | CC BY 4.0 with attribution; exclude TTESV; do not publish the raw file. |
| Spanish naming | Unresolved; needs a decision and a source. |
| Size and RSK-018 | Probably small (under 1 MB compressed without the AI descriptions *(counted)*; the importer's real output was not measured). |
| Pensamiento profundo | Can ground answers about **who a person is, who their family is, where a place is and where a name occurs**. Cannot ground conceptual questions. |

### Possible combinations to discuss (not decisions)

1. **STEPBible TIPNR alone**: smallest and cleanest, answers "characters and places" only. FR-050's "concepts and theology" stays unmet.
2. **TIPNR + Nave's Topical Bible**: people, places and topics (concepts) with verse lists. Nave's is the other WI-040 candidate; it is now documented in `naves-topical-bible.md` (5,319 headings, about 41,000 verse references, no AI, but English and KJV-numbered, one truncated entry, and a licence to confirm).
3. **TIPNR + OpenBible.info cross-references**: adds verse-to-verse links (with votes), still no concepts.
4. **TIPNR + Bible Ontology relations as a design reference only** (not as data): keep the idea of certainty and voice, built from the family markers.

---

## 9. Open questions

1. Is a **characters-and-places** graph enough for FR-050 in Release 4, or must concepts and theology be covered by a second source (Nave's)?
2. Are the AI-written descriptions (`@Brief`, `@Short`, `@Article`) **excluded**, or shown with an "AI-written" label?
3. Who supplies **Spanish names** for 4,252 records? Options: a mapping table from a public Spanish source, labels from the Reina Valera text itself (the app already has the Spanish names in the verses), or showing the English form with the Spanish text of the verse.
4. Does **TVTMS** map the three Reina Valera files correctly? This needs a test over the real files (RSK-012), without copying any licensed text.
5. Is the licence position acceptable (CC BY 4.0, header requests not to repost, no `LICENSE` file)? Should STEPBible be asked in writing?
6. Is **word-level data** (TAHOT, TAGNT, lexicons) wanted later for Strong's-based word study? It would add tens of megabytes, so it would need its own work item and size decision.

---

## 10. Steps ahead (if the user chooses this source)

1. **TASK-134 (gate):** add STEPBible TIPNR and TVTMS to the comparison with the three candidates already listed; read the TIPNR geography and genealogy decision documents; record the decision in WI-040 of `.sdd/PLAN.md`.
2. **Measure:** run a throwaway import (outside the repository) to count nodes, edges and references and the size of the SQLite file, with and without the descriptions.
3. **TASK-135 (adr-018, approval needed):** node table (tag, category, type, labels), edge table (parent, sibling, partner, offspring, with the `(?)` `(d)` `(a)` `(f)` marker), reference table (tag, form, `b-c-v`), metadata (pinned commit, import date, attribution text). Recursion allowed only along parent and offspring, with a maximum depth.
4. **TASK-136:** importer in `index-builder`, tests with **invented** records (never real verse text or the raw file), verse mapping through a TVTMS rule table.
5. **TASK-137:** Pensamiento profundo sends graph results plus verses of the **active version**, labelled with their source, and the attribution line is added in Ajustes > Acerca de.

---

## References

- Repository: https://github.com/STEPBible/STEPBible-Data (README, directory listing, last commits via the GitHub API on 2026-12-18)
- Files read: `Proper Nouns/TIPNR - Translators Individualised Proper Names with all References - STEPBible.org CC BY.txt` (header, field descriptions, record counts and sample records) and `Versification/TVTMS - ... CC BY.txt` (header and first rules)
- Links the files give and that were **not** opened: the TIPNR spreadsheet and JSON exports, the disambiguated-Strongs explanation (www.TinyURL.com/STEP-Disambiguated), the geography categories and the genealogy decision documents, the public list of reported errors
- Related notes in this folder: `bible-ontology.md`
- Evangeliza documents: `.sdd/SPEC.md` (FR-050, AC-FR050-01, AC-FR050-02), `.sdd/PLAN.md` (WI-040), `.sdd/TASKS.md` (TASK-134 to TASK-137), `adr.md` (adr-009, adr-018 once proposed), RSK-012, RSK-018
