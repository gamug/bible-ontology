# Nave's Topical Bible: capabilities, limitations and findings

Research note of 2026-12-18. It decides nothing. It answers one question: **is `BSB-publishing/bsb-data` enough to document Nave's as a knowledge-graph source?** Short answer: **no, not by itself**, but the search found a better source, and this note is written from that source.

> **Decisions:** the owner's answers to the questions in this note are recorded in [`README.md`](README.md). The questions below are kept as the record of what was asked.

**How this was checked.** I read the `bsb-data` README, `ATTRIBUTION.md`, `scripts/enrich_topics.py` and `scripts/fetch-sources.sh` through the GitHub API. I looked for other sources with a web search and the GitHub API. I downloaded one dataset (`NavesTopicalDictionary.csv`, 1.46 MB) to a scratch folder outside the project and parsed all of it. Numbers marked *(counted)* come from that parse. I did **not** read the original 1896 book, the CCEL text (it refuses automated downloads, see section 2) or any legal opinion on its copyright.

---

## 1. Is `bsb-data` enough?

| Question | Answer |
|---|---|
| Does `bsb-data` contain Nave's data? | **No.** It is a build pipeline (Python scripts, CC0). Its `output/` folder holds only `base/greek-tsv`, `hebrew-tsv` and `text-only`. The generated data is meant for a separate repository (`bsb-data-output`) whose link in the README is still a placeholder (`github.com/USER/...`). |
| Where does it get Nave's? | `scripts/fetch-sources.sh` downloads `https://www.ccel.org/ccel/nave/bible.xml` (CCEL, ThML format). `ATTRIBUTION.md` names scrollmapper's `bible_databases` as the source instead; I found **no** Nave's file in that repository's listing or README, so the attribution and the script disagree. |
| Could I download that file? | **No.** CCEL answered my automated request with a browser challenge page ("Establishing a secure connection"), HTTP 403. I did not try to get around it. The pipeline may fail the same way for anyone running it from a script. |
| What does it keep from Nave's? | `enrich_topics.py` reads only `<term>` and `<scripRef osisRef=...>` elements and builds **verse → list of topic names** (`"tp": ["Creation"]` in the verse index). It throws away the **subtopic structure** and the **"See" links between topics**, which are the graph part of Nave's. |
| Project health | 1 star, created 2026-01-19, last push 2026-07-17, GitHub shows licence "NOASSERTION" (the code is CC0, the data follows its sources). |

**Conclusion.** `bsb-data` is useful as a **reference** (how to parse the CCEL ThML and map OSIS book codes to three-letter codes, `OSIS_TO_BOOK_CODE`), but it is not a data source and its parsed output would lose the structure you want. It is not enough to document Nave's.

---

## 2. Where Nave's data actually exists (search results)

| Source | What it is | Status |
|---|---|---|
| **`BradyStephenson/bible-data`**, file `NavesTopicalDictionary.csv` | The whole of Nave's as one CSV: `section, subject, entry` | **Downloaded and parsed.** Licence declared: **CC BY 4.0** (full licence text in the repository; GitHub shows NOASSERTION only because of the file format). 93 stars. Nave's file last updated 2026-10-03 ("Updated to Unicode CSV file format"), first committed 2021-04-02. Cite as Brady Stephenson, *BibleData* (Zenodo DOI 10.5281/zenodo.19539956). |
| CCEL (`ccel.org/ccel/nave/bible`) | The reference digital edition, generated from ThML, with a table of contents by letter | Reachable in a browser; **automated download is blocked**. Not read by me. |
| navestopicalbible.org | A wiki to clean up the public-domain digital text and provide a downloadable copy | The search snippet says the export is not yet published; not opened by me. It warns that some newer versions "have been heavily edited and are therefore not public domain". |
| `bsb-data` (this note, section 1) | Parser only | Not a source. |
| Sword module `sword-dictionary-nave` (listed on MacPorts) | A Crosswire/Sword dictionary module of Nave's | Seen in search results only; format and licence **not checked**. |
| Other repositories (for example `elcafe7/naves-cli`, MIT) | Apps that search Nave's | Not checked; they must get the text from one of the above. |

The work itself is old: Orville J. Nave, first published **1896** (Wikipedia gives copyrights of 1896 and 1897; publisher Topical Bible Publishing Company, Lincoln, Nebraska; later editions by Thomas Nelson). CCEL says Nave worked on it for 14 years and describes "over 20,000 topics" (other sites say "more than 20,000 topics and subtopics and over 100,000 Scripture references"). The text of the 1896 book is generally treated as public domain, **but I found only secondary statements** (study sites, a 1990s text file). Later editions and digitisations may add copyrightable edits. **Before use, confirm the public-domain status in writing or from a primary source.** This is a task for TASK-134 (licence).

---

## 3. The dataset in numbers *(counted from `NavesTopicalDictionary.csv`)*

| Item | Value |
|---|---|
| File size | 1,461,993 bytes (about 0.4 MB compressed, estimate) |
| Rows (one per main heading) | **5,319**, all with a unique `subject` |
| Letter sections | 25 (A to Z, no X) |
| Lines inside the entries | 29,006: 16,567 first-level lines (start with `-`), 11,993 second-level lines (indented 5 spaces), 443 third-level (indented 10), 3 deeper |
| Entries with a single line | 2,412; the largest have hundreds of lines (maximum 428) |
| Verse-reference tokens (rough count) | about **41,000**, of which about **1,040 are whole chapters** (`NUM 17`) rather than verses |
| Distinct `BOOK chapter:verse` starts | about 16,900 |
| "See" pointers | **4,511** lines contain "See"; **479** headings are nothing but a pointer (for example `ABARIM` → `-See NEBO`); only **3,184** of the 4,511 target text matches a heading exactly |
| Most-cited books | Genesis, 1 Chronicles, Matthew, Acts, Luke, Isaiah, Psalms, Exodus |

(So the book is smaller than the "20,000 topics" figure suggests if you count only headings; the figure counts topics and subtopics together, and the 29,006 lines are closer to it.)

### Structure and examples (real data, text shortened)

```
section,subject,entry
A,ABAGTHA,"-A Persian chamberlain EST 1:10"
A,ABARIM,"-See NEBO"
F,FORGIVENESS,"-OF ENEMIES EXO 23:4,5; PRO 19:11; ... ROM 12:14,17,19-21; ...
     -See ENEMY
-INSTANCES OF
     -Esau forgives Jacob GEN 33:4,11
     -Joseph forgives his brothers GEN 45:5-15; 50:19-21
-OF SINS
     -See SIN, FORGIVENESS OF"
```

- **Heading** = `subject` (a topic, a person, a place or an object; Nave's mixes them).
- **Subtopic** = a line starting with `-`; nested ones are indented by 5 or 10 spaces.
- **Reference list** = verse references at the end of the line, semicolon-separated, in the pattern `BOOK chapter:verse,verse-verse`, with three-letter uppercase book codes (`GEN`, `1CH`, `MAT`).
- **Cross-link** = a line `-See OTHER HEADING` (sometimes `See also`).
- Person entries read like a biography outline (Aaron: "Lineage of", "Marriage of", "Children of", with the verses) and carry "Also called ABRAM".

---

## 4. What it is, as a knowledge-graph source

Nave's is a **topical index** (a classified concordance by idea), not an ontology. In graph terms it gives three kinds of edge and no node typing:

| Edge | From the data | Count |
|---|---|---|
| `topic → verse` | A reference under a heading or subtopic | about 41,000 tokens |
| `topic → subtopic` | The `-` and indentation levels | about 12,400 sub-levels |
| `topic → topic` | "See ..." pointers | 4,511 (3,184 resolvable by exact match) |

There is **no relation type** beyond these three, no class tree (a heading can be a virtue, a person, a city or a thing), no certainty, no speaker. That is the nature of a topical index.

---

## 5. Capabilities

1. **It covers concepts, which TIPNR does not.** FAITH, FORGIVENESS, LOVE, GRACE, SIN and thousands more; each with the verses where the idea appears and with sub-aspects ("Forgiveness: of enemies, instances of, of sins"). This is the part of FR-050 ("concepts and theological relationships") that STEPBible-Data cannot supply.
2. **Human, scholarly source.** One compiler, 14 years, 1896. There is **no AI** in the data, which answers your concern about AI-built graphs. (See section 6, point 6: the CSV transcription has edits.)
3. **Verse-backed by design.** Every line ends in references, so AC-FR050-02 (every reference backed by a retrieved verse) is natural.
4. **Browsable hierarchy.** Topic → subtopic lines give an outline that can feed a "temas relacionados" list in the app, and "See" links give related topics.
5. **Small and simple.** 1.5 MB of text, plain CSV, no new dependency; one parser in `index-builder`.
6. **Overlaps well with the other candidates.** Person and place headings can be joined to TIPNR records by name; verse lists join to OpenBible.info cross-references through the verse ID.
7. **Permissive licence on the dataset** (CC BY 4.0) and an underlying public-domain work (to be confirmed, section 2).

---

## 6. Limitations and risks

1. **Data quality: one entry is cut off.** `JESUS, THE CHRIST` is exactly **32,767 characters** long, the spreadsheet cell limit, and ends mid-reference (`... Head of every man 1CO 1`). That heading, one of the most important, is **truncated** in this CSV *(counted)*. `GOD` (31,681 characters) is complete. A different source (CCEL XML, or a re-export) is needed for that entry.
2. **OCR and transcription artefacts.** 69 lines have leftovers such as `[2601]GOD, LOVE OF`, `-0F MAN FOR JESUS` (zero for the letter O), `-See also [260]ANGER OF GOD`, and a lower-case `Jude 1:21`. The importer needs cleaning rules and tests.
3. **Not all text is the 1896 original.** For example "Head of the ekklesia (body)" appears in a Jesus entry. Either the digitisation or a later editor changed words. This affects the licence reading (section 2) and the claim that the data is purely Nave's.
4. **English and KJV-based.** Headings, subtopics and verse numbering follow the English (KJV) Bible of 1896. For Evangeliza: **topic names need Spanish labels** (5,319 headings; a translation task, and a place where AI help would reappear), and **verses must be mapped to the Reina Valera numbering** (RSK-012; STEPBible's TVTMS is one tool for that).
5. **References are text, not data.** They are written as `JOS 21:4,10; 1CH 6:2,3; 23:13`, with shorthand such as `NUM 17`, `EXO 28; 29`, `with 1KI 2:8,9`, and cross-chapter ranges. A reference parser with tests is the main piece of work; about 1,040 references point to a whole chapter and not to a verse. The `bsb-data` parser shows how not to do it: it **drops cross-chapter ranges** and keeps only the start.
6. **Cross-links are only partly machine-readable.** Of 4,511 "See" lines, 3,184 name a heading exactly; the rest name a heading with a different form, a sub-heading ("SIN, FORGIVENESS OF"), "See also", or an alias. Resolving the rest needs rules and a review pass.
7. **Mixed node types.** Headings are people, places, objects, virtues, actions and ideas with no type field. To join them to TIPNR or to type them (person, place, concept) a heuristic or a manual list is needed.
8. **No relation semantics.** Nothing says "forgiveness is commanded by Jesus"; only that these verses are filed under FORGIVENESS. The depth of "reasoning" over this data is retrieval, not logic. For Pensamiento profundo that is fine if the prompt is honest about it ("the verses indexed under this topic by Nave"), but it is **not** theology claims.
9. **A century-old Protestant frame.** The headings and sub-headings follow the 1896 compiler's own classification, which reflects the framing of that time (visible, for example, in the long entries on God, Jesus and the church). The product principle of no denominational bias means the app should present Nave's as "an index by Orville Nave (1896)", not as neutral truth.
10. **Very large headings** (`GOD` 31,681 characters, `ISRAEL` 13,110, `CHURCH` 11,369) cannot be sent whole to the model; traversal needs a limit and ranking.
11. **Single maintainer for the CSV** and a changing format (the file was converted to Unicode on 2026-10-03). Pin a commit; keep the importer reproducible.
12. **Public-domain status not verified from a primary source** (section 2).

---

## 7. Fit with the Evangeliza plan

| Item | Fit |
|---|---|
| FR-050, AC-FR050-01 (offline traversal returns related entities and linked verse IDs) | **Good for concepts**: topic → subtopic → verses, and topic → topic. Poor for people and places relations (use TIPNR). |
| AC-FR050-02 (every reference backed by a retrieved `[v:b-c-v]` verse of the active version) | Good in principle, **once references are parsed and mapped** from KJV numbering to the three Reina Valera files. |
| adr-018 (read-only asset DB by `index-builder`, SQLite `WITH RECURSIVE`) | Good fit: tables `topic(id, label_en, label_es, section)`, `topic_edge(parent, child, kind)` (`sub` or `see`), `topic_verse(topic, b, c, v_from, v_to)`. Recursion is bounded by 3 nesting levels plus "See" hops; `See` loops are possible and need a visited-set or depth cap. |
| TASK-134 licence | CC BY 4.0 on the CSV; **public-domain status of the book to be confirmed**; credit Brady Stephenson and Orville Nave. |
| Spanish naming | Unresolved: 5,319 headings need Spanish labels. |
| Size and RSK-018 | Small (text 1.5 MB; the database should be of the same order or smaller). Not measured. |
| Your AI concern | The data has no AI. A Spanish translation of the headings, if made by AI, would be the one AI-touched layer; it would be a separate, labelled field. |

### How it combines with the other sources

| Combination | What you get |
|---|---|
| **TIPNR + Nave's** | People, places and genealogy **and** concepts. Probably the best match for FR-050 as written. Nave's heading "AARON" and TIPNR's `Aaron@Exo.4.14` can be joined by name. |
| Nave's alone | Concepts and topics only; person and place entries are outlines, with no family fields. |
| Bible Ontology (`bible-ontology.md`) | Richest relations, but AI-drafted (your objection). Useful as a design reference only. |

Possible related source found in passing: the same `BradyStephenson/bible-data` repository also holds `BibleData-Person`, `PersonRelationship` (family and other relations such as killer or concubine), `Place`, `Event` and other CSVs under the same CC BY 4.0. Authorship, method and quality of those files were **not examined**; they are a lead, not a finding.

---

## 8. Open questions

1. **Source of truth for the text.** Use the Brady CSV (easy, but truncated on one entry and with transcription artefacts), or get the CCEL XML by hand (a human can download it in a browser; automated download is blocked)? Or ask navestopicalbible.org for its export?
2. **Licence confirmation.** Who verifies that Nave's 1896 text is public domain in the places where the app is published, and that the CSV's CC BY 4.0 is the only extra obligation?
3. **Spanish labels.** Translate 5,319 headings (by hand, with AI help and review, or not at all), or show the English heading and the Spanish verse text?
4. **Scope of the first import.** All 5,319 headings, or a core subset (for example the concept headings with the most verses), to keep the first Release 4 small?
5. **Cross-chapter ranges and whole-chapter references.** Expand them to verse ranges, or keep them as ranges in the database?
6. **Typing the headings** (person, place, concept, other) by rule, by joining with TIPNR, or not at all in version 1.

---

## 9. Steps ahead (if this source is chosen)

1. **TASK-134 (gate):** add Nave's to the licence comparison; settle the source of the text (question 1) and the public-domain confirmation (question 2); record the decision in WI-040 of `.sdd/PLAN.md`.
2. **Throwaway measurement** (outside the repository): parse the CSV, count headings, edges and resolvable "See" targets, list unparseable references, and measure the SQLite size.
3. **TASK-135 (adr-018, approval needed):** add the Nave's tables above to the schema proposal next to the TIPNR tables; state the "See" hop limit and the maximum depth.
4. **TASK-136:** importer in `index-builder` with a reference parser covering the cases in section 6, point 5, and tests using **invented** headings and verses (never the real file or licensed text); a clean-up rule list for the artefacts in point 2.
5. **TASK-137:** Pensamiento profundo shows topic-linked verses of the **active version**, labels them as "indexed under <topic> by Nave", and the attribution line goes in Ajustes > Acerca de.

---

## References

- `https://github.com/BSB-publishing/bsb-data` (README, `ATTRIBUTION.md`, `scripts/enrich_topics.py`, `scripts/fetch-sources.sh`; read on 2026-12-18)
- `https://github.com/BradyStephenson/bible-data` (`README.md`, `LICENSE`, `NavesTopicalDictionary.csv`; read and parsed on 2026-12-18)
- `https://github.com/scrollmapper/bible_databases` (listing and README checked; no Nave's file found)
- CCEL edition, `https://www.ccel.org/ccel/nave/bible.xml`: automated request blocked (HTTP 403), not read
- Search results used: CCEL Nave's pages, Wikipedia "Nave's Topical Bible", navestopicalbible.org, StudyLight concordance pages (all secondary, not opened in full)
- Related notes in this folder: `stepbible-data.md`, `bible-ontology.md`
- Evangeliza documents: `.sdd/SPEC.md` (FR-050, AC-FR050-01, AC-FR050-02), `.sdd/PLAN.md` (WI-040), `.sdd/TASKS.md` (TASK-134 to TASK-137), `adr.md` (adr-018 once proposed), RSK-012, RSK-018
