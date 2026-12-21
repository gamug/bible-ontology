# OpenBible.info: what it really is, and what Evangeliza can take from it

Research note of 2026-12-18. It decides nothing. It was written because the project owner found that OpenBible.info is **not an ontology**; it is a website that hosts several unrelated Bible datasets and experiments. WI-040 (TASK-134) lists "the OpenBible.info cross-references" as one of three candidate sources. This note splits the site into its parts and says which parts are data, which are experiments, and what each is worth for a knowledge graph.

> **Decisions:** the owner's answers to the questions in this note are recorded in [`README.md`](README.md). The questions below are kept as the record of what was asked.

**How this was checked.** I read the site pages Labs, Cross References, Topical Bible and Geocoding (fetched 2026-12-18). I downloaded the two published data files, `cross-references.zip` and `topic-scores.zip`, and parsed them in a sandbox *(counted)*. For geocoding I read the GitHub repository listing and its 54 KB readme (not the 11 MB data file). I did **not** read the Bible Cross References visualisations, the blog, or any Labs experiment other than its listing. The site and the GitHub repository do not describe each other's licences identically; the exact statements are quoted below.

---

## 1. The short answer

- **OpenBible.info is a one-person site** (the contact address is a personal Gmail, the author describes themself on the geocoding page as having "no special qualifications, only a lot of free time"), hosting **three real datasets** and a long list of Labs experiments. Its default licence is **Creative Commons Attribution** ("unless otherwise indicated").
- The three datasets are **cross-references** (verse → verse, with votes), a **topical Bible** (topic → passages, with a score), and **Bible Geocoding** (places with coordinates and identification confidence). They are **independent**: no shared schema, no shared IDs except Bible references, and no ontology.
- **None of the three has typed relations.** A cross-reference says "these verses are related", the topical Bible says "these passages are relevant to this word", the geocoding says "this place may be at these coordinates". That is a **link and index container**, as you found.
- The **non-AI data** is the cross-references (public-domain Treasury of Scripture Knowledge plus votes) and the geocoding (hand-built from commentary sources). The **Labs section contains many AI-generated items**, which are experiments, not datasets. Section 6 separates them.
- For FR-050 it is useful as a **supporting layer** (verse links, place coordinates), not as the graph itself.

---

## 2. Map of the site

| Part | Address (under openbible.info) | What it is | Data download | Use for FR-050 |
|---|---|---|---|---|
| **Cross References** | `/labs/cross-references/` | "About 340,000 cross references"; browse by verse | `a.openbible.info/data/cross-references.zip` (2 MB) | **Yes**, verse ↔ verse links |
| **Topical Bible** | `/topics/` | A mashup of web searches and the Bible: topics people look for, with relevant passages | `a.openbible.info/data/topic-scores.zip` (0.4 MB), `topic-votes.txt`, raw counts | **Maybe**, with strong caveats (section 4) |
| **Bible Geocoding** | `/geo/` | "The location of every identifiable place mentioned in the Bible" | GitHub `openbibleinfo/Bible-Geocoding-Data` (JSON Lines, KML) | **Yes** for places, if a map or "where" is wanted |
| **Labs** | `/labs/` | About 25 "small experiments with Bible data", 2007 to 2026 | varies | **No** (experiments; several AI-made) |
| Blog | `/blog/` | Notes | | Background only |

---

## 3. Cross references

### What it is

The page says: "This data draws primarily from public-domain sources, especially the **Treasury of Scripture Knowledge** [TSK], which provides most of the data. It also includes data (to seed the initial votes) from my Topical Bible and Twitter Bible Search." Users **vote** on cross references; the author created the page "because it was hard to find Bible cross-reference data on the web".

### The file *(counted from `cross_references.txt`, header dated 2026-12-14, CC-BY)*

```
From Verse	To Verse	Votes
Gen.1.1	2Pet.3.5	110
Gen.1.1	Prov.3.19	90
Gen.1.1	Jer.10.12	80
```

| Item | Value |
|---|---|
| Size | 8.3 MB text (2.0 MB zipped) |
| Rows | **344,799** directed pairs |
| Distinct source verses | 29,364 |
| Targets that are ranges (`Rom.13.8-Rom.13.10` style) | 88,150 (about 26%) |
| Votes: maximum / minimum | 1,323 / -85 |
| Rows with 10 or more votes | 46,188 (13%) |
| Rows with zero votes | 2,143 |
| Rows with negative votes | 1,171 |

### Capabilities

1. **A large, flat verse-to-verse graph** under a clear licence, tiny to ship (2 MB zipped; a database would be a few MB).
2. **Crowd-sourced strength** (the votes) lets you rank links and keep only the strong ones; "10 votes or more" leaves about 46,000 links, which is a reasonable first import.
3. **Mostly public-domain origin** (TSK, nineteenth-century), so no AI in the core data. Votes are human behaviour.
4. **References only, no Bible text** in the file, so no licence conflict with the ESV or the Reina Valera.
5. **Reference format is simple** (`Book.chapter.verse`, OSIS-like). Easy to parse.

### Limitations

1. **No relation type.** "Related" only. It cannot say "quotes", "fulfils" or "contrasts" (the Bible Ontology can; this cannot).
2. **Directed but not symmetric**; whether the reverse link exists must be tested per pair.
3. **English versification** (the TSK is KJV-based; I did not verify the exact scheme of the file). Mapping to Reina Valera is needed (RSK-012).
4. **Votes mix origins**: seeds from the author's own topical data and from "Twitter Bible Search", plus users' votes. A link with many votes is popular, not necessarily well founded. Popular verses (John 3:16, Romans 8:28) dominate.
5. **Ranges on the target side** (26% of rows) complicate the traversal table (store a range, or expand it).
6. **Not a curated scholarly dataset**: a single maintainer; the file is regenerated (the header says 2026-12-14).

---

## 4. Topical Bible

### What it is

"This Bible is a mashup of the Yahoo! and ESV Bible web services. It searches the Internet for the topics that interest people, many of which you'd never find in a traditional topical Bible. Then it shows relevant verses." The author states: "**I didn't come up with the list of topics or suggest the verses; people's actual behavior has shaped them.**" Some offensive topics are moderated. It is **not** Nave's Topical Bible and not a theological index.

### The file *(counted from `topic-scores.txt`, header dated 2026-12-14, CC-BY)*

```
Topic	OSIS	Quality Score (based on percentage of votes for the passage)
10 commandments	Exod.20.1-Exod.20.26	7
10 commandments	Gal.5.14	4
```

| Item | Value |
|---|---|
| Size | 2.0 MB text (0.4 MB zipped) |
| Rows (topic, passage, score) | **71,409** |
| Distinct topics | **6,714** |
| Examples of topics in the data | `the da vinci code` (44 passages), `gypsies` (38), `the tsunami` (38), `animals not having souls` (36), `healthy` (36) |

### Capabilities

1. **Topics in the words ordinary people use** ("healthy", "anxiety"), which Nave's 1896 headings do not cover.
2. **Passages, not only verses**, with a score per passage.
3. **Small and easy** (a three-column table).
4. **No AI** in the topic data as described (web-search behaviour and votes).

### Limitations (these matter)

1. **The topic list is a record of web searches, not of the Bible.** It contains news and culture items (a film title, a disaster, a word some people find offensive), and the author says only "some of the more offensive topics" are moderated. A Bible-study app cannot present such a list as "what the Bible says about..." without a filter.
2. **The scores are vote shares** ("percentage of votes for the passage"), a popularity signal, with no scholarship behind them.
3. **Seeded from search-engine results** (Yahoo!) and the **ESV** web service. The verse choice is thus partly shaped by the ESV's wording; the passages are in English wording terms.
4. **No hierarchy and no links between topics** (no sub-topics, no "see also"), unlike Nave's.
5. **The page itself warns**: "The Bible isn't a Magic 8-Ball or a fortune cookie". The author's caution about context applies to the app.
6. **English topic names**; Spanish labels would be a new job.
7. **Overlap and overlap risk with Nave's.** Both give topic → passages; Nave's is scholarly, hierarchical and human; this one is behavioural. If both are used they must not be merged without labelling their different nature.

---

## 5. Bible Geocoding

### What it is

A dataset that "catalog[s] the location of every identifiable place mentioned in the Protestant Bible", drawing on "over seventy modern sources (mostly Bible commentaries, dictionaries, encyclopedias, and atlases), with over 400 unique sources cited". It records **possible locations of each place and the confidence** in each identification, and links to Wikidata, Pleiades, the Digital Atlas of the Roman Empire and **TIPNR** (the STEPBible proper-names dataset). The data repository is `openbibleinfo/Bible-Geocoding-Data`, licence **CC BY 4.0** (the repository declares it; OpenStreetMap-derived parts follow ODbL 1.0; images have mixed open licences).

| Fact | Value |
|---|---|
| Format | JSON Lines: `ancient.jsonl` (11.6 MB, places as the Bible mentions them), `modern.jsonl` (3.2 MB, modern locations), `geometry.jsonl`, `image.jsonl`, `source.jsonl`, plus KML and GeoJSON |
| Last commit | **2021-11-01** (first commit 2021-10-31); the data was not re-published after that in this repository |
| Popularity | 147 stars |
| Contents (from the readme) | For each place: identifications with votes and score, resolutions, linked data, modern associations, verses with translation name counts (ten English translations) |
| Confidence | Per identification, from vote scores: for example "a total of 500 with a single vote means there's no substantial disagreement on the location (Dan)", "500 or higher represents high confidence" |
| Place counts | 1,342 places, 1,309 with coordinates, as reported by the `bsb-data` project that converts it (not counted by me) |

### Capabilities

1. **Honest confidence** per location, and several candidate locations for uncertain places.
2. **Joins to other datasets**: `tipnr.id` (for example `Adadah@Jos.15.22`) ties a place to the STEPBible record, which is the join that makes TIPNR place coordinates better than TIPNR's own map links.
3. **Wikidata, Pleiades and DARE links**, useful for an optional map or for later enrichment.
4. **Per-place verse lists**, so a place gives a link to verses.
5. **Open licence**, non-AI data (hand-reviewed from commentaries).

### Limitations

1. **Frozen since November 2021** in the repository (the website may differ).
2. **Complex JSON** ("The structure of the JSON is somewhat complex. Sorry!" says the readme).
3. **English names** (names counted across ten English translations); Spanish place names need a mapping.
4. **Only places.** No people, events or concepts.
5. **Size**: the full data is about 17 MB of JSON Lines plus images (thumbnails are a separate 180 MB archive, which the app would never need); a reduced table (place, latitude, longitude, confidence, TIPNR id, verses) is small.
6. **Maintainer says**: "There are almost certainly errors."

---

## 6. Labs: not data, and often AI-made

The Labs page lists about 25 experiments. Many are visual toys. These are **AI-generated or AI-assisted**, as the page itself says, and are therefore the opposite of what the owner wants:

| Experiment (date) | AI involved |
|---|---|
| Make Your Own Interlinear (October 2026) | "AI aligns your text with the original language" |
| Interlinear Alignments, ASV (September 2026) | An alignment of the ASV with Hebrew and Greek (method not stated on the Labs page) |
| AI-Enhanced Aerial Photos of Palestine (June 2026) | Yes |
| AI-Generated Leviticus Flowcharts (November 2025) | Yes |
| AI-Generated Holy Land Maps (November 2025) | Yes |
| AI Sermon Outline Generator (January 2023) | Yes |
| 2023 Cross Reference Bible Reading Plan | "AI-generated content explains how the main verse and each cross reference relate" |
| AI-Assisted Bible Study (August 2022) | "AI-generated prompts for each chapter" |
| AI-Generated Bible Art (July 2022) | Yes |

Non-AI Labs items (for example the Bible Reference Parser, the cross-reference visualisation, the Book Browser) are old and not data. **Take nothing from Labs into the graph.** The cross-reference plan with its AI text is worth noting only because it shows what to avoid: an AI explanation attached to each cross reference.

---

## 7. How the pieces relate to the other candidates

| Need | OpenBible.info part | Better or complementary source |
|---|---|---|
| Verse ↔ verse links | **Cross references** (344,799 rows, votes) | The Bible Ontology has typed links (`quotes`, `alludes_to`) but is AI-drafted (`bible-ontology.md`) |
| Concepts and topics | Topical Bible (behavioural, noisy) | **Nave's** (`naves-topical-bible.md`): human, hierarchical, 5,319 headings |
| People and genealogy | None | **TIPNR** (`stepbible-data.md`) |
| Places and coordinates | **Geocoding** (with confidence, joins TIPNR by id) | TIPNR itself carries map links derived from OpenBible |
| Verse numbering | None | TVTMS (`stepbible-data.md`) |
| Typed, certain relations | None | The Bible Ontology only |

**Note on the join:** the STEPBible TIPNR places already use OpenBible geolocation ("geolocation based on OpenBible"), and the Geocoding data holds a `tipnr` identifier. Taking TIPNR for people and places makes the Geocoding data mostly redundant, except for its confidence values and alternative locations.

### Combinations to discuss (not decisions)

1. **TIPNR + Nave's + OpenBible cross references.** People, places and genealogy; concepts; verse-to-verse links. All three sources are mostly human and open. This is the most complete mix **without** the AI-drafted Bible Ontology.
2. **Add the Geocoding confidence** only if a map or "where was this" answer is wanted.
3. **Leave out the Topical Bible**, or import it into a separate table labelled "what people search for", never mixed with Nave's.

---

## 8. Licence and attribution

- The site's default is **Creative Commons Attribution** for all content "unless otherwise indicated"; the data files carry a header "CC-BY". Geocoding is **CC BY 4.0**, with OpenStreetMap parts under ODbL 1.0 and images under varied open licences.
- The data files contain **references and numbers, not Bible text**, so there is no ESV copyright issue in the files. The site's own pages quote the ESV (Crossway, copyright 2001) and **must not be copied**.
- Credit "OpenBible.info" in Ajustes > Acerca de if any of this ships.
- The cross-reference file draws on the **Treasury of Scripture Knowledge** (public domain) and on the author's other data. The licence of the TSK part is thus not an obstacle, but the CC-BY claim covers the vote data and the compilation. Verification of the "public domain" status of the TSK is **not** done here.
- The site has no formal terms page I found; the licence statements are in the page footer and in file headers. Ask the author in writing if the app is ever sold.

---

## 9. Open questions

1. Are **verse-to-verse links (cross references)** wanted in Release 4, given that they carry no relation type? If yes, which vote threshold (for example 10 votes or more, about 46,000 links)?
2. Should the **Topical Bible** be excluded, or imported with a filter and a "what people search" label? Who decides which topics are acceptable to show?
3. Is a **map or place coordinates** feature wanted at all? If not, Geocoding is not needed (TIPNR already has links).
4. Does the app expand **range targets** (26% of cross references) into verse lists, or store ranges?
5. How to map the English-versified references to the three Reina Valera files (RSK-012)? TVTMS from STEPBible is the candidate.
6. Is the licence position (CC-BY, one maintainer, TSK public domain, no terms page) acceptable?

---

## 10. Steps ahead (if cross references and/or geocoding are chosen)

1. **TASK-134 (gate):** record in WI-040 of `.sdd/PLAN.md` that "OpenBible.info" is three datasets, and decide which of them is a candidate. Cross references are the natural candidate; the topical Bible and Labs are not.
2. **Measure** (outside the repository): import the cross-reference file, count rows after the vote threshold, check how many targets fail to map after TVTMS, and measure the table size.
3. **TASK-135 (adr-018, approval needed):** `xref(from_b, from_c, from_v, to_b, to_c, to_v_from, to_v_to, votes)`; recursion only along cross references with a hop limit and a minimum vote, with the source "openbible-xref" stored per row so the strength is visible.
4. **TASK-136:** importer in `index-builder`, with tests using **invented** verse IDs, never the real data file or licensed text.
5. **TASK-137:** Pensamiento profundo shows cross-referenced verses **of the active version**, labelled "cross-reference (OpenBible.info / TSK)", never as an explanation of how they relate (the data does not say how).

---

## References

- Site pages (fetched 2026-12-18): `https://www.openbible.info/labs/`, `/labs/cross-references/`, `/topics/`, `/geo/`
- Data downloaded and parsed in a sandbox: `https://a.openbible.info/data/cross-references.zip` (header dated 2026-12-14), `https://a.openbible.info/data/topic-scores.zip` (header dated 2026-12-14)
- Geocoding: `https://github.com/openbibleinfo/Bible-Geocoding-Data` (listing, `readme.md`, commits; the data file itself was not read)
- Not opened: the blog, the cross-reference visualisations, `topic-votes.txt`, the Labs experiments, the Treasury of Scripture Knowledge
- Related notes in this folder: `naves-topical-bible.md`, `stepbible-data.md`, `bible-ontology.md`
- Evangeliza documents: `.sdd/SPEC.md` (FR-050, AC-FR050-01, AC-FR050-02), `.sdd/PLAN.md` (WI-040), `.sdd/TASKS.md` (TASK-134 to TASK-137), `adr.md` (adr-018 once proposed), RSK-012, RSK-018
