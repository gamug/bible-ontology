# The church answering pipeline: interpret the question deeply, gather per theme, structured answer

Status: design of WI-040 (parent `FR-027`, depends on WI-038), written on 2026-12-25 after an interactive session with the owner and the owner's correction of the same day, and confirmed in TASK-161 with the owner's answers to the 16 decisions of section 17, given on 2026-12-25 in a second interactive session. The acceptance criteria are `AC-FR027-12` to `AC-FR027-26` in `.sdd/SPEC.md`, with `AC-FR027-08` amended and `AC-FR027-11` kept as the WI-038 record. It extends `docs/design/grag-thinking.md` (sections 3, 5, 6, 8 and 15) and is linked from its section 16. The owner's decisions are marked "decided"; everything else is the Designer's proposal, for the owner to change; section 17 lists the decisions, all answered on 2026-12-25, and section 17.1 that nothing blocks (the owner accepted the amendment of `adr-037` on 2026-12-25). Facts marked "verified" were checked read-only on 2026-12-25 in the code or by a local call with invented data; facts marked "not verified" were not. WI-039 (the unread-citation rule, the fact cap of question 4 and the gather diagnosis of question 8) was folded into this Work Item by the owner on 2026-12-25 (section 10).

## 1. Purpose and scope

The agent answers questions of Christian people in a church who want to settle a doubt. The owner's correction of 2026-12-25 sets the main point: almost every question has one obvious topic, and the agent must interpret it deeply to capture its underlying meaning. The Cain question (where Cain went after he killed Abel) is about Cain, but also about sin, about the responsibility for our actions and about murder. The Jonah question of the validation set also involves the consequences of not following God's advice and orders. So the analysis produces, for each question, the literal topic and its underlying themes (theological, moral, narrative), and the answer gives the direct answer first and then each theme tied to its evidence. A question that really mixes several topics is handled by the same structure, with more than one literal part.

The evidence the agent collects will later be used to build sermons, but that is out of scope here (decided on 2026-12-25): there is no sermon mode, no mode flag and no saved or exported evidence file. The only requirement this puts on the design is that the evidence stays a clean, code-built structure (section 8) that a later tool could consume.

Owner requirements (decided on 2026-12-25):

1. The agent serves questions over all the subgraphs of the graph. The first task is a read-only audit of what the tools reach (section 3).
2. Question analysis captures the literal topic and the underlying themes of each question, each marked literal or underlying, with the reason a theme was inferred (section 4).
3. The gather runs per theme, and the literal topic keeps a guaranteed share, so deep themes never displace the direct answer (section 5).
4. The answer gives the direct answer first, then the underlying themes, each tied to evidence; a theme with no evidence is stated as not covered, never invented (section 7).
5. When nothing is found, the agent gives clarification so the user can focus the next question (section 11).
6. The pipeline order is: question analysis and fraction (splitting the question into its literal parts and underlying themes); queries and subqueries over the graph; evidence collecting; evidence filtering; model answer structuring; evidence section structuring; possible related topics; answering (section 2).
7. At most three DeepSeek calls per question: the plan call, the thinking call and the clarification call (section 13, the `adr-039` amendment of 2026-12-25).
8. When passages support more than one reading, the answer shows the readings side by side with their passages and says that the evidence does not settle it, neutral across traditions (section 7).
9. The owner provides, in the untracked folder `validation/`, the underlying themes and the items each of the 13 current questions should reach for them; the evaluator measures deep-theme coverage apart from the existing pass rule (section 15).

## 2. Target pipeline

| # | Stage (owner's order) | Where | Input | Output | DeepSeek call |
| --- | --- | --- | --- | --- | --- |
| 1 | Question analysis and fraction | plan call (replaces the understanding call of section 15 of `grag-thinking.md`) | the fixed plan prompt and the question | the validated `Plan`: literal parts and underlying themes, each with its layer, kind, reason, names, topics and phrases (section 4) | call 1 |
| 2 | Queries and subqueries over the graph | code | the code pivots of the whole question, the parts of the plan | the code gather (round 1 and round 2, unchanged) and one plan phase per part, literal parts first, with the subgraph routes of each part's kind (sections 5 and 5.1) | none |
| 3 | Evidence collecting | code | the gather results | verses (the ledger of verses read) and facts, each tagged with the parts it serves | none |
| 4 | Evidence filtering | code | the tagged chunks, the shares and quotas | the kept chunks and a trace of what was dropped and why (section 6) | none |
| 5 | Model answer structuring | thinking call | the fixed thinking prompt, the question, the part texts, the fenced evidence | the direct answer, then one section per theme, cited by evidence id, with one coverage entry per part (section 7) | call 2, thinking enabled; skipped when the evidence is empty |
| 6 | Evidence section structuring | code | the ledger, the fact lines, the ids the answer cites | the evidence section, never written by the model (section 8) | none |
| 7 | Possible related topics | code | the seeds of the gather and the plan phase | at most 8 graph topics near the question (section 9) | none |
| 8 | Answering, and clarification when needed | code, and the clarification call | the answer, the coverage, the related topics | the printed answer; when the evidence is empty or a literal part is not found, clarifying questions (section 11) | call 3, thinking disabled, only on its trigger |

With an empty gather the thinking call is skipped and the clarification call runs (two calls). With a literal part marked not found all three run. Otherwise only the first two run. With `--no-understanding` (kept as the flag name, decided on 2026-12-25, decision 10) the plan call is not made and the plan is the fallback of section 4.5. With `--no-clarify` the clarification call is never made and the code-built list of section 11.4 is printed instead. No path makes more than three calls, and no subgraph route of section 5.1 adds a call.

## 3. Subgraph audit (TASK-159, verified read-only on 2026-12-25)

The owner asked that the agent serve every subgraph. The audit read the code (`navigator_tools.py`, `thinking_gather.py`, `grag_agent.py`, `graph_store.py`) and ran counts on the local index `.cache/graph/index.sqlite` (opened with `mode=ro`) and on the local retriever files in `.cache/retrieval/`. It printed counts, predicates, class names and label counts only; no network, no model call. Scripts were throwaway and are not in the repository.

Index totals (verified): 274,827 claims (269,990 plain `Claim`, 3,706 `NameMatch`, 1,131 `AlignmentClaim`, 0 `PlaceMatch`), 81,403 edges, 80,436 passage rows (46,148 distinct passages), 46,480 labels and 7 sources (OpenBible cross references, OpenBible Bible Geocoding Data, TIPNR to Nave's name matches, Nave's Topical Bible, TIPNR, OpenBible topical Bible, TVTMS). Label counts by node kind: topic 31,946; searchtopic 6,714; person 5,752; place 1,755; group 148; other 165.

Reading the table: "round 1 and 2" are the code steps of `thinking_gather.py`; "tool" is one of the eight `adr-038` tools. The gather uses the same tools through `Session.call`, plus direct store queries (`claims_to_range`, `claims_to_node`, `neighbours`, `passage_range`) in the bridge, the reverse topics and round 2. Question kinds and theme kinds are inferred from what each route returns; the audit did not run the 13 questions per subgraph (see "Not verified").

| Subgraph or source | Size (verified) | What reaches it | Question kinds served | Theme kinds served |
| --- | --- | --- | --- | --- |
| TIPNR persons, places, groups (nodes and labels) | 5,752 person, 1,755 place and 148 group labels | `lookup_name` (kind filter person, place, group) and the gather `names` step; the bridge for names finds persons from text hits | who, where, "which person" | the person or place of a literal part; no theme by itself |
| TIPNR name forms (`hasForm`, `occursIn`) | 5,580 `hasForm` claims (3,754 from persons, 1,536 from places, 105 from groups, 185 other); 32,701 `occursIn` claims from 5,567 forms to passages | only the bridge (`_bridge_persons`: text hit verses, then the forms occurring there, then the owner person) and `route_passages` of the old `grag_agent.py` (not used by the thinking gather). No tool reads them: `node_passages` asks the node itself, and 0 person nodes carry a `topicPassage`, `relevantTo` or `occursIn` claim | "who is meant in this verse" through a text hit | none |
| TIPNR family edges | `parentOf` 1,945; `siblingOf` 5,280; `partnerOf` 288; `ancestorOf` 2; no `childOf` or `descendantOf` edge | `describe_node` (edges of the node as subject, up to 30) and gather `expand` (kept as fact links) | genealogy, "who was the father or brother of" | family and lineage; no moral theme |
| TIPNR tribes (`memberOfTribe`) | 1,345 claims, person to group (for example a person to the group of a tribe); not an edge | not reached: it is not in the edge table, so `describe_node` does not list it; `node_passages` and the gather do not read it; a group node is only found by name | tribe of a person | none |
| Nave's topics | 31,946 topic labels; `topicPassage` 75,303 claims from 21,837 topics (10,109 topic labels have no passage); `parentTopic` 24,419 edges; `seeAlso` 4,432 claims (3,173 edges to topics, 1,259 with no node object, so no edge) | `lookup_name` (kind topic), `node_passages`, `topics_for_passage`, `describe_node` (parent and `seeAlso`), gather steps names, reverse topics, bridge topics (`topicPassage`), `expand`, semantic seeds (retriever class `Topic`, 29,738 rows, all with a label) and round 2 enclosing topics | all kinds that name a subject, doctrine or event | the main route of every theme kind (counts below) |
| Nave's sub-topics (`hasSubtopic`) | 0 edges: the index holds `parentTopic` only; no `hasSubtopic`, `childOf` or `descendantOf` edge exists | `describe_node` asks for `hasSubtopic` and so returns an empty `children` list for every node; the gather `expand` therefore never adds a sub-topic link | none today | none today (see the contradiction noted below) |
| OpenBible search topics | 6,714 labels; `relevantTo` 71,427 claims, all with a passage | `lookup_name` (kind searchtopic), `node_passages`, `topics_for_passage`, gather reverse topics, bridge topics, semantic seeds (class `SearchTopic`, 6,714 rows) and round 2 | topic and theme questions; user-voted labels | the second route of every theme kind (counts below) |
| OpenBible cross-references | 46,296 `crossReference` edges (claims with votes) | `cross_references`, gather `cross` and round 2 cross-references | "where else is this said", related passages | tied to a verse, not to a theme |
| TIPNR locations (`hasLocation`) and OpenBible geocoding | 972 `hasLocation` claims, TIPNR place to a TIPNR location node (all from the shard `tipnr/location-0001.ttl`; corrected in TASK-161, the first audit named the source OpenBible); no coordinate is in the index (claims, edges and labels hold no coordinate), although the shards hold them (section 3.5) | not reached: `hasLocation` is not an edge, no tool or gather step reads it | "where is it" (map) | none |
| Name-match bridge (`NameMatch`) | 3,706 claims: topic to person 2,841, to place 770, to group 30, to other 65; 2,097 flagged ambiguous; methods `exact-normalised` 3,511 and `alias` 195 | `lookup_name` (up to 5 matches per node, with the ambiguous flag); the gather `names` step reads the flag | a name that is both a person and a Nave topic | links a person to its Nave topics, so a person reaches topic passages |
| Place matches (`PlaceMatch`) | 0 claims in the index; `store` can select the kind (`graph_store.py`), but none was imported; `.cache/sources/place-match` holds source rows (1,342 ancient, 1,596 modern, 442 source lines) | not reached because the data is not in the index | none | none |
| TVTMS versification (`AlignmentClaim`) | 1,131 `alignsTo` claims, passage to passage, 587 distinct subjects | not reached: `store.name_matches` selects `NameMatch` only and no tool reads `alignsTo` | a verse number that differs between Bibles | none |
| Retriever class `AiDescription` | 15,505 rows; their IRIs (`/id/description/...`) are in no label, claim or edge of the index, although the shard `tipnr/description-0001.ttl` holds the 15,505 nodes with their `bo:describes` link (section 3.5) | `semantic_search` returns them, but the gather keeps a hit only if `store.label(iri)` exists (steps `semantic`, `round_two_semantic` and `model_topics`), so every description hit is dropped; the text is also not kept by decision (open decision 10 of `grag-thinking.md` section 12) | none today | none today |
| Retriever class `TBox` | 94 rows; none has a graph label | the same filter drops every hit | none | none |
| Retriever classes `Topic` and `SearchTopic` | 29,738 and 6,714 rows, all with a graph label | `semantic_search` then the gather seeds (steps `semantic`, `round_two_semantic`, `model_topics`) | topic and theme questions in natural language | the semantic route to a theme |
| Verse text (the Bible file) | not a graph subgraph | `read_verses`, `search_text`, gather text steps | every kind | the only evidence text |

### 3.1 Theme labels in the topic subgraphs (verified by label counts)

Match: case-insensitive substring of the English label in the `label` table, per node kind; "with passages" counts the matched topics that hold at least one `topicPassage` (Nave) or `relevantTo` (search topic) claim. A substring match is loose (for example "sin" also matches "single", "judg" matches "judge"), so the counts are an upper bound on the topics of that theme; exact-label matches are listed apart. Counts are of labels, not of passages, and the quality of the passages was not read.

| Theme kind (substring) | Nave labels | Nave with passages | Search-topic labels | Search-topic with passages |
| --- | --- | --- | --- | --- |
| sin | 358 | 304 | 196 | 196 |
| judg (judgment) | 149 | 131 | 30 | 30 |
| repent | 24 | 23 | 4 | 4 |
| obey, obedien | 54 | 52 | 28 | 28 |
| disobed | 17 | 16 | 6 | 6 |
| consequen | 16 | 16 | 2 | 2 |
| punish | 80 | 65 | 11 | 11 |
| responsib | 10 | 9 | 17 | 17 |
| murder, homicid, manslaug | 43 | 36 | 8 | 8 |
| forgiv | 19 | 17 | 33 | 33 |
| guilt | 19 | 17 | 5 | 5 |
| tempt | 38 | 35 | 4 | 4 |
| wrath | 7 | 5 | 3 | 3 |
| curse | 32 | 29 | 9 | 9 |
| bless | 60 | 54 | 22 | 22 |
| covenant | 142 | 135 | 13 | 13 |
| salvation | 26 | 24 | 11 | 11 |
| faith | 75 | 61 | 38 | 38 |
| prayer | 91 | 74 | 31 | 31 |
| exile, banish | 69 | 64 | 0 | 0 |

Exact labels found (case-insensitive): Nave has `sin` 4, `judgment` 2, `repentance` 2, `murder` 2, `obedience` 1, `punishment` 1, `responsibility` 1; the search topics have one each of `sin`, `judgment`, `repentance`, `obedience`, `disobedience`, `consequences`, `responsibility`, `murder` and `punishment`. So the graph holds topics for the deep themes of the owner's examples (sin, responsibility, murder, disobedience, consequences, judgment) in both topic sources; whether the topics reached through them are the right ones for a question was not measured (the evaluation of section 15 does that). Whether `semantic_search` returns these topics for a question was not run (it needs the local vector files and the embedding model; see "Not verified").

### 3.2 Subgraphs no tool or gather step reaches: decided, reach all of them

The owner decided on 2026-12-25 (decision 12) to reach every subgraph this audit found unreached. Section 5.1 holds the route of each, what it serves, what it costs and its task; section 3.5 holds the data prerequisites, verified. In short:

1. **Tribes (`memberOfTribe`, 1,345 claims).** A plan-phase route for a person part (the tribe of the person) and for a group part (the members of the tribe), read with `claims_from` and `claims_to_node`; no data prerequisite (TASK-173).
2. **Locations (`hasLocation`, 972 TIPNR place links) and the OpenBible geocoding.** A plan-phase route for a place part that gives the coordinates of the place as a fact; it needs the index to keep the coordinates the shards already hold, which the amendment of `adr-037`, accepted on 2026-12-25, allows (decision 20; TASK-172, then TASK-175).
3. **Place matches (`PlaceMatch`, 0 in the index).** The fallback of the location route for a place that `hasLocation` and the exact-tag join leave without coordinates; it needs the place-match source to be finished and indexed by the maintainer's local run, decided on 2026-12-25 (decision 19: `place-match` only, no AI suggestions; TASK-175).
4. **TVTMS alignments (`AlignmentClaim`, 1,131).** A fact for a reference of the question whose numbering differs between Bibles, and a code-built note in the evidence section for a cited verse that has an alignment (TASK-176).
5. **Sub-topics (`hasSubtopic`, 0 edges).** Read as the reverse of `parentTopic` (`claims_to_node`, since `parentTopic` is also a claim: 24,419 claims and 24,419 edges, verified) in the plan phase and in the related topics; the navigator tool `describe_node` is not changed, so `adr-038` needs no amendment (TASK-174).
6. **Person, place and group passages.** A plan-phase route from the node through `hasForm` to `occursIn` (as `route_passages` of the old agent does), filling the part's own verse share (TASK-173).
7. **AI descriptions (`AiDescription`, 15,505) and `TBox` (94).** A description hit becomes a seed of the node it describes, with no description text sent (decided on 2026-12-25, decision 18); a `TBox` hit on a property or class of a route turns that route on for the part, and is never evidence (TASK-177 and TASK-174).
8. **Inverse family edges.** The parents of a person read as the reverse of `parentOf` (`claims_to_node`; `parentOf` is also a claim, 1,945 claims and 1,945 edges, verified) in the plan phase and in the related topics (TASK-173).

### 3.3 Not verified

- Which of the 13 questions each subgraph serves in practice: the audit did not run questions; the "question kinds" and "theme kinds" columns are read from what each route returns.
- Whether `semantic_search` returns the theme topics of 3.1 for a question (it needs the local vectors and the embedding model, not started here); that it reaches a theme topic is the item on `semantic_search` reach in section 16, still open.
- The quality and relevance of the passages behind the theme topics (counts of labels only; no passage or verse text was read).
- Whether `PlaceMatch` or the coordinates exist in the dataset on Hugging Face (only the local index was checked); whether the 165 nodes of kind "other" in the labels matter (not looked at).
- That the old `route_passages` route would give person passages on real questions (read in code, not run).

### 3.4 Diagnosis of question 8: why the gather misses MAT 26:14-15 and JHN 12:6 (TASK-160, verified offline on 2026-12-25)

Method: `gather_replay` for question 8 on the local index, the local Bible CSV and the retrieval model, no network and no model call, with and without the saved understanding of the fourth real run, plus a throwaway trace of the gather state in the scratchpad (outside the repository). Only references, ids, scores and counts were read; no question text and no verse text is kept here. The must-reach item is one `read` item that needs all of MAT 26:14, MAT 26:15 and JHN 12:6.

Verified results of the replay:

- Without the items: 180 verses, 80 facts, reach 0 of 1, none of the three verses in the evidence (round 1 included). With the items: 200 verses, 84 facts, reach 0 of 1; MAT 26:15 enters through the model phase, MAT 26:14 and JHN 12:6 do not.
- Pivots of the code gather: 0 references, 0 numbers, 0 quotes, 2 names, 3 windows, 3 words. The 3 windows and the 1 word search return 0 hits; the 2 name searches return 5 and 40 hits (20 distinct); none of those hits is one of the three verses. The three verses are in no candidate of round 1 (58 candidates) or of round 2 (64 candidates).
- The seed list (12 at the cap) holds 7 persons from the bridge of the first name pivot, in this order: `person/Matthew@Mat.9.9-Act` (5 of 5 hit verses), `Alphaeus`, `James` and `Thomas` (4 of 5), `Bartholomew`, `Judas` and `Philip` (3 of 5), the last six with ids ending in `@Mat.10.3-Act` (the rule of the bridge: at most the first 20 hit verses of the pivot, a person must occur in at least 2 of them and in at least half; this pivot has 5 hit verses), among them the person node `person/Judas@Mat.10.3-Act`, 2 topics from the semantic search and 3 from the reverse topics. No seed is a Judas topic. In round 2 the seed `topic/JUDAS (JUDE)#7` appears (semantic search of a window) but none of the passages it holds is one of the three verses. The budget notes that fire: seeds, bridge queries (80), facts (80), `describe_node` (6), `cross_references` (8), the evidence cap of 120 verses, the round 2 cap of 60.
- The nodes that would reach the passages exist in the index. MAT 26:14 is backed by 20 claims (13 `topicPassage`, 4 `relevantTo`, 2 `occursIn` from form nodes, 1 `crossReference`), MAT 26:15 by 22 (17 `topicPassage`, 4 `relevantTo`, 1 `crossReference`) and JHN 12:6 by 26 (13 `topicPassage`, 13 `relevantTo`); 3 more incoming `crossReference` claims overlap JHN 12:6. Among the subjects are `searchtopic/judas` (`node_passages` returns 15 passages, all three verses among them), `searchtopic/judas iscariot` (15 passages, JHN 12:6 among them), the Nave topics `TRAITOR#2`, `BETRAYAL#1`, `APOSTASY#14` (MAT 26:14-15) and `THEFT AND THIEVES#9`, `HYPOCRISY#20`, `COVETOUSNESS#33` (JHN 12:6). Of the 68 claims on the three verses, 4 have a subject that is a seed of any phase.
- The person seed does not lead there: `node_passages` of `person/Judas@Mat.10.3-Act` returns 0 passages (confirms section 3.2 item 6), and the person node has no `hasForm` claim as subject.

Cause (verified): two failures in a row. First, a missing pivot: the premise of the question names another person, so no name, window or word pivot is Judas; the only route to Judas is the bridge, which takes Judas as one of 7 persons of the bridge, and a person node has no passage route. Second, with the items of the model (name `Judas Iscariot` and its phrases) the Judas topics do arrive in the model phase, but as one-item candidates of weight 15: MAT 26:14 is rank 73 and JHN 12:6 rank 84 of 93 candidate verses (run with the saved items, model phase, 20 model slots, the 180 code verses taken), while the 20th slot has score 30 and 2 items win first; MAT 26:15 is rank 1 (a phrase hit, 2 items). So the code gather has no route and the model phase has the route but ranks it below the cap.

Cheapest route found (the Designer's proposal, not built): when a person is a seed from the bridge, also seed the search topic whose label equals the person label (here `searchtopic/judas`, found with `find_labels` on the label of the person) in the same step. A simulation that patches the bridge step in the scratchpad, without the items, gives MAT 26:14 and MAT 26:15 in the evidence (round 1 chooses them: both are candidates of rank 36 of 85, score 15; run without the saved items, round 1 cap of 120 verses) and the simulation did not cost one slot: it seeded 3 same-label search topics (the labels of 3 of the 7 bridge persons have one) with the reserve argument at 0, and the 12 seeds of the cap include the 5 slots that the name and bridge steps leave reserved (3 for reverse topics, 2 for the semantic search), so the bridge persons stop at 7 (the note `seeds: budget of 7 reached` fires today). The 3 new seeds were admitted by the cap of 12 and took the places that the later steps then lost: the 2 semantic topics and 1 reverse topic of today's list were never seeded. Nothing of the 7 bridge persons gave way; the reserved slots did, because the simulation ignored them. Each new seed also uses a `node_passages` call (cap 12), and it is a `describe_node` call only if it is among the first 6 seeds (it is not). A build that keeps the reserve (the new seed counted with the 5 reserved) would instead drop one bridge person or leave the semantic and reverse seeds fewer slots; that case was not simulated It is not enough alone: JHN 12:6 stays out (candidate rank 48 and 49 of 85, in a tie of 55 candidates at score 15 that the selection breaks by Bible order, 253 candidate verses for the 120 slots), and with the items the result is the same (MAT 26:14 and MAT 26:15 in, JHN 12:6 out). A tie-break by the number of claims that back the passage was tried in the same way and does not move JHN 12:6 into the cut (rank 49 and 56), so it is not proposed. No route that brings JHN 12:6 in at the current caps was found; the options for the owner (decision to add to section 17) are to give a person-label search topic the weight of two routes (`seed2`, 25), so that its passages come before the 55-way tie, or to leave JHN 12:6 to the per-part gather of section 5, where the part "the betrayer and his motive" would have its own share of slots. Both are untested. The owner decided on 2026-12-25 (decision 16): the second option, with the same-label seed added, measured offline on all 13 questions before it is built (TASK-164); the weight of two routes is not adopted.

Measure of the same-label seed (TASK-164, decision 16; verified offline on 2026-12-25 with runs equivalent to `gather_replay` on the local index, the local Bible CSV and the retrieval model; no network, no model call; counts and ids only, no question text). The seed ran in the bridge step behind the switch `SAME_LABEL_SEED` of `thinking_gather` (off in the gather, set only by `gather_replay --same-label-seed`), counted with the 5 reserved seed slots, with the search topic found by `find_labels` on the exact label. The 13 questions were run with the seed off and on, with no items and with the saved items of the fourth real run (the items only add the model phase after round 2, so the code seeds are the same in both).

| Run | Must-reach items in the evidence (of 14) | Verses `Q8` / `Q9` | Facts `Q8` / `Q9` | Seeds that gave way |
| --- | --- | --- | --- | --- |
| no items, seed off | 12 | 180 / 178 | 80 / 80 | none |
| no items, seed on | 12 | 179 / 180 | 80 / 80 | 2 in `Q8`, 1 in `Q9` |
| saved items, seed off | 13 | 220 / 218 | 86 / 86 | none |
| saved items, seed on | 13 | 219 / 220 | 87 / 86 | 2 in `Q8`, 1 in `Q9` |

Verified results: no must-reach item is lost and none is gained (without the items `Q7` and `Q8` stay out, with them only `Q8`; the saved items, read as one lone literal part with the whole plan budget, reach the same 13 of 14 as the model phase of WI-038); the evidence of the other 11 questions has the same verses, facts and seeds (in `Q1` only the order of the seeds changes, because `searchtopic/moses` was already a seed); the seeds that gave way are `person/Judas@Mat.10.3-Act` and `person/Philip@Mat.10.3-Act` in `Q8` (replaced by `searchtopic/matthew` and `searchtopic/james`) and `topic/FAITHFULNESS#13` in `Q9` (replaced by `searchtopic/job`); the evidence of `Q8` and `Q9` changes by 35 and 68 verses without the items, with no must-reach effect. With the seed counted with the reserved slots, MAT 26:14 and MAT 26:15 do not enter without the items (the Judas person seed gives way instead of staying beside its topic), and with the saved items MAT 26:15 enters with or without the seed, MAT 26:14 and JHN 12:6 stay out, so the `Q8` item is still not reached. Decision for the code: the seed is left out of the code gather, because it gains no must-reach item, it displaces the person seed of the betrayer in `Q8`, and it changes today's code evidence that this task must keep; the switch stays off and is one line to turn on if the owner wants it.

Not verified in 3.4:

- The `occursIn` claims of MAT 26:14 come from 2 form nodes; the link from those forms to a person node was not found with `hasForm`, `occursIn`, `relevantTo` or `topicPassage` and was not pursued, so the person-to-form route of section 3.2 item 6 is untested for this question.
- That the weight of two routes would not push must-reach items out of the other 12 questions (not adopted, not built); the same-label seed was measured on all 13 questions (above).
- That the fourth real run chose the same items as the saved file (the replay reads the saved file only), and that a real plan call of the new pipeline would name Judas at all (it depends on the interpretation of the premise in section 4).
- The text of the passages and whether `searchtopic/judas` is the right evidence for a sermon (counts and ids only).

### 3.5 Data prerequisites of the new routes (TASK-161, verified read-only on 2026-12-25)

Method: read the code of `graph_store.py`, `run_all.py`, `manifest.py`, `place_match.py` and `answer_labels.py`, listed the `build/` folder and its markers, counted predicates in the built shards with `grep`, and ran counts on the local index opened with `mode=ro`. Nothing was converted, indexed or uploaded; no network, no model call.

- **What the index keeps.** `graph_store.parse_shard` keeps the shortcut edges of the `bo:chainable true` properties, the claim predicates of a fixed list (`_CLAIM_PREDICATES`), the labels, the passages and the sources; every other literal is dropped. `build_index` indexes only the folders of `build/` that have a `<source>.done` marker beside them, and refuses a shard whose SHA-256 does not match `<source>.triples.json`.
- **Coordinates.** The TIPNR shard `tipnr/location-0001.ttl` holds 972 `bo:Location` nodes with `bo:latitude` and `bo:longitude`, the objects of the 972 `hasLocation` claims. The OpenBible shard `geocoding/location-0001.ttl` holds 4,662 `bo:Location` nodes with `bo:latitude`, `bo:longitude`, `bo:confidence` and `bo:source`, 4,250 of them with a `bo:tipnrTag` literal and 1,699 with a `bo:wikidataId`; `adr-022` joins a geocoded place to a TIPNR place by that exact tag and writes no arc (the module header of `place_match.py`). None of these literals is in the index, so the location route needs the index to keep them: a new table of the location node, its two coordinates, its confidence and its TIPNR tag, filled by the same shard parse, and a rebuild of the local index. This is a change of the local cache only; the shards, the conversion and the published dataset do not change (decided on 2026-12-25, decision 20: it needs an ADR line first; the line is written in `adr.md` as an amendment of `adr-037`, which the owner accepted on 2026-12-25).
- **Place matches.** `build/place-match/` holds three shards (written on 2026-12-23) but there is no `build/place-match.done` and no `build/place-match.triples.json`, so `build_index` skips the folder, which is why the index holds 0 `PlaceMatch` claims; `docs/design/dataset-size.md` lists `place-match` as not built for the same reason. `run_all` has `place-match` in its fixed order and writes the marker after a successful conversion (`run_all.py`, `ORDER` and `main`); `place_match.py` reads only the TIPNR and geocoding inputs and imports no network client; the sidecar is written by `manifest.shard_records`, which the size estimate (`dataset_size`) and the release manifest call. So the prerequisite is, in this order: `uv run python -m bible_ontology.run_all --only place-match` (it converts again, since there is no marker, and writes `build/place-match.done`); `uv run python -m bible_ontology.dataset_size --build build` without `--out` (it prints only, changes no tracked file, and writes `build/place-match.triples.json` through `manifest.shard_records`); `uv run python -m bible_ontology.graph_store --build build --ontology ontology --out .cache/graph/index.sqlite` (the commands of the README). Not verified: that the conversion passes its shape check, and its time. `build/place-match-ai/` (the DeepSeek suggestions of `adr-030`) is in `sources.toml` but not in the order of `run_all`, and has neither marker nor sidecar. The release `v0.1.0` does not hold either source, so the agent would read place matches that the published dataset does not have. Decided on 2026-12-25 (decision 19): the maintainer runs the `place-match` step locally (no DeepSeek call, no network, nothing uploaded) and the agent never reads `place-match-ai`.
- **AI descriptions.** The TIPNR shard `tipnr/description-0001.ttl` holds the 15,505 `bo:AiDescription` nodes, each with `bo:describes`, `bo:descriptionText`, `bo:aiGenerated`, `bo:aiModel`, `bo:aiField`, `bo:generatedOn` and `bo:source`. The index keeps none of it (these nodes are not claims and `bo:describes` is not a claim predicate), so a description hit of `semantic_search` cannot be tied to its node today. The route needs the index to keep the `bo:describes` link, never the text. Decided on 2026-12-25 (decision 18, which settles the description part of open decision 10 of `grag-thinking.md` section 12 for this path): the text is not sent to DeepSeek; a description hit is a seed only.
- **Reverse edges.** `parentTopic` (24,419) and `parentOf` (1,945) exist as claims as well as edges, and `memberOfTribe` (1,345), `alignsTo` (1,131) and `hasLocation` (972) as claims only, so `claims_from` and `claims_to_node` (at most 50 rows a call) read all five with no change of the index. `claims_from` filters by subject and predicate, not by claim kind, so it reads the `AlignmentClaim` rows too.
- **Labels.** `answer_labels.py` holds three Spanish section labels and three confidence labels, marked as a proposal; decision 13 makes the table of section 7.1 the fixed one.

## 4. Question analysis: the plan call

### 4.1 Why

The understanding call of WI-038 returns one flat list of names, topics and phrases for the whole question. It finds what the question is about on its surface, not what it means. A pastor reading the Jonah question also sees disobedience to God and its consequences; reading the Cain question, sin, responsibility and murder. The plan call reads the question that way: one or two literal parts, then a few underlying themes, each with the reason it was inferred, so the gather can search each theme and the trace shows why each theme is there.

### 4.2 What the call sends

Exactly what the understanding call sends today (`grag-thinking.md` section 15.2): the fixed plan prompt, the question text as the only user message, `model`, `messages`, the thinking field of section 4.6, `max_tokens`, `response_format: {"type": "json_object"}`, and the key only in the `Authorization` header. No verse text, no graph fact, no answer language, no fence token, no tool schema. The model names no Bible reference (the owner's rule of 2026-12-24 that all evidence comes from the graph).

### 4.3 The plan schema

The reply is one JSON object with exactly one key, `parts`, a list of parts, each an object with exactly these keys:

| Key | Type | Rule (proposal) |
| --- | --- | --- |
| `id` | string | `L1`, `L2` for literal parts, `T1` to `T3` for underlying themes, unique |
| `layer` | string | `literal` (what the question asks) or `underlying` (a theme it carries) |
| `text` | string | the part as a short question or theme in the language of the question, at most 120 characters |
| `kind` | string | literal: `person`, `place`, `group`, `topic`, `event`, `number`, `passage`; underlying: `theological`, `moral`, `narrative` |
| `reason` | string | underlying only: why the question carries this theme, at most 160 characters (empty for a literal part); shown in the console trace and saved by the evaluator, never searched |
| `names` | list of strings | people, places or groups, in the Spanish Bible form and in English; at most 4 |
| `topics` | list of strings | English topic phrases as a topical index would head them; at most 4 |
| `phrases` | list of strings | likely Spanish word forms of the verses, at most 4 words each; at most 4 |

Every item of `names`, `topics` and `phrases` is at most 60 characters.

Caps (decided on 2026-12-25, decision 4): 1 or 2 literal parts, at most 3 underlying themes (section 4.7 on why the cap is low). Draft of the fixed prompt, to be fixed in the code task:

```text
You read one question about the Bible, asked by a member of a church, and interpret it as a pastor would,
so that a search can find the passages and knowledge-graph nodes it needs. You do not answer it and you name
no Bible reference. Return first what the question literally asks (1 or 2 literal parts), then the
underlying themes it carries without naming them: theological (sin, judgment, grace, repentance), moral
(responsibility, obedience, the harm done to others) or narrative (what the story shows about God and
people). Add an underlying theme only when the question clearly carries it, at most 3, and give the reason
in one sentence. Reply with one JSON object only: {"parts": [...]}; each part has exactly the keys "id"
("L1", "L2" for literal parts, "T1" to "T3" for themes), "layer" ("literal" or "underlying"), "text" (at
most 120 characters, in the language of the question), "kind" (literal: person, place, group, topic,
event, number, passage; underlying: theological, moral, narrative), "reason" (underlying only, at most 160
characters; empty for a literal part), "names" (each in the form a Spanish Bible uses and in English),
"topics" (English topic phrases as a topical index would head them), "phrases" (Spanish word forms the
verses are likely to contain, at most 4 words each). At most 4 items in each list, each at most 60
characters. No other keys and no other text.
```

Illustration with the Cain question (an expected shape written by the Designer, not a model output; the graph labels these items would reach are not checked):

| Part | `layer` | `kind` | `reason` (short) | `names` | `topics` | `phrases` |
| --- | --- | --- | --- | --- | --- | --- |
| L1 where Cain went after killing Abel | literal | `event` | | Caín, Cain, Abel | Cain | salió Caín |
| T1 sin and its consequences | underlying | `theological` | the question rests on a murder and what followed it | | Sin, Punishment | castigo del pecado |
| T2 responsibility for our actions | underlying | `moral` | Cain is asked about his brother and answers for his act | | Responsibility | guarda de mi hermano |
| T3 murder | underlying | `moral` | the act the question names | | Murder | la sangre de tu hermano |

### 4.4 Validation

The rules of `grag-thinking.md` section 15.3 carry over: `finish_reason` `stop`, the JSON parsed by `grag_agent._json_object`, exact keys and types or the whole reply is rejected; inside a valid reply an item that is empty, too long, holds a line break, a control character or the fence marks, or reads as a Bible reference (`grag_agent.parse_references`) is dropped; a phrase of more than 4 words is dropped. A part is dropped when its `kind` does not fit its `layer`, its `id` is a duplicate or does not fit its layer, or an underlying part has an empty `reason`; literal parts past 2 and underlying parts past 3 are dropped in order. A part's `text` and `reason` reach the thinking prompt and the clarification call, so they get the same string rules: a `text` or `reason` that is too long, holds a line break, a control character or the fence marks, or reads as a Bible reference is rejected (proposal). A part whose `text` is rejected is dropped; an underlying part whose `reason` is rejected is dropped, like one with an empty reason. A reply with no literal part left is a fallback (section 4.5). A part's `text` and `reason` are never searched: only its names, topics and phrases are, so a steering text can only change the headings of the answer and the trace.

### 4.5 Fallback

Fallback reasons are named as today (`question` for an empty question, which makes no call, `transport`, `length`, `filtered`, `json`, `keys`, `types`, `empty`). On any fallback, and with `--no-understanding`, the plan is one literal part L1 whose text is the question itself, with no items, an empty `kind` (so no subgraph route of section 5.1 runs) and no theme: the gather is then exactly the code gather, and the answer keeps the structure of section 7 with the direct answer only.

### 4.6 Which model plans (decided on 2026-12-25, decision 2)

Decided: option B, `deepseek-flash` with thinking enabled (`reasoning_effort` `high`, no temperature, `max_tokens` 8,000), for the first measured run, compared with option A (thinking disabled) on the same questions; option C (`deepseek-v4-pro`) only for the rows where B misses the owner's themes, with a separate approval. How the comparison is run (one run that makes a second plan call per question for that measure only, or two runs) is named in the owner's approval of the run (TASK-171). The `reasoning_content` of the plan reply is dropped, never printed or stored, as in the thinking call. The table below is the analysis the decision was made on.

The understanding call today is `deepseek-flash` with thinking disabled, temperature 0 and `max_tokens` 800. Interpreting a question deeply is closer to reasoning than to extraction, so the plan call may need more. Three options:

| Option | Request | Worst case at peak (method below) | Notes |
| --- | --- | --- | --- |
| A. flash, thinking disabled | `deepseek-flash`, `thinking` disabled, temperature 0, `max_tokens` 2,000 | about 0.0026 US dollars | today's call with a larger reply; the most repeatable |
| B. flash, thinking enabled | `deepseek-flash`, `thinking` enabled, `reasoning_effort` `high`, no temperature, `max_tokens` 8,000 | about 0.0098 | reasons before it splits; `reasoning_content` dropped as in the thinking call; temperature ignored, so less repeatable; a reply cut by reasoning is `length`, so a fallback |
| C. `deepseek-v4-pro` | thinking enabled, `max_tokens` 8,000 (or disabled with 2,000) | about 0.033 (or 0.009) | about 3.4 times the price of flash (`grag-thinking.md` section 4); quality not measured |

Cost estimate method (the same for every option, and for the guard of section 12): worst case = input tokens (the prompt and the question, characters divided by 3, about 800 tokens) x the cache-miss input price + `max_tokens` x the output price, with the peak prices; the prices of 2026-12-24 in `grag-thinking.md` section 4 (flash 0.30 and 1.20, pro 1.32 and 3.96 US dollars per million at peak), read again from the pricing page before any run. Typical cost comes from the reported usage of a run. Recommendation: B for the first measured run, because the deep reading is the point of this Work Item and the worst case stays under one cent a question; compare A and B on the 13 questions in the same owner-approved run if the owner allows two plan calls per question for that measure only (otherwise one run each), and keep C for the rows where B misses the owner's themes, with a separate approval.

### 4.7 The risk: invented themes

The model may infer themes the question does not carry, and each theme drives its own searches, so an invented theme brings irrelevant evidence into the prompt and a section into the answer. Mitigations (proposal):

1. **A low cap:** at most 3 underlying themes per question, and each needs a `reason`.
2. **Bounded effect:** a theme only uses its own plan-phase budget and slots (section 5); it can never displace a code chunk or a literal chunk.
3. **Stated, not invented:** a theme whose evidence is empty or that the answer marks `not-found` is printed as not covered (section 7), with no text from memory.
4. **An offline precision check** (section 15.3): over the owner's theme list for the 13 questions, the share of the model's themes whose evidence reaches at least one item the owner expects; if it falls under 0.5 (decided on 2026-12-25, decision 9, as a review rule and not a gate), the cap drops to 2 and the prompt is tightened before any default switch.

## 5. Queries and subqueries: the gather per part

The code gather of the whole question (round 1 and round 2) stays exactly as it is, so its verses, facts and routes are the same with and without a plan. It is in effect the first and largest share of the literal topic. This is the lesson of WI-038 (`grag-thinking.md` section 15.14.2), where model items in round 1 displaced 802 code verses. The model phase of WI-038 becomes a plan phase that runs once per part after round 2, literal parts first, with the model-phase routes of section 15.14.3 (names through `lookup_name`, phrases through `search_text` and their bridge, topics through `semantic_search`, then `node_passages` and `cross_references`):

| Item per part (proposal) | Literal part | Underlying theme | WI-038 model phase for the whole question |
| --- | --- | --- | --- |
| `search_text` calls for phrases | 3 | 1 | 6 |
| `lookup_name` calls for names | 2 | 1 | 4 |
| `semantic_search` calls for topics | 1 | 2 | 3 |
| seeds | 3 | 2 | 6 |
| `node_passages` calls | 3 | 2 | 6 |
| `cross_references` calls | 2 | 1 | 4 |

A plan of one literal part and no theme (and a saved understanding of WI-038, read as that part) gives the part the whole budget of 43 calls (12 phrase searches, 8 name lookups, 6 semantic searches, 8 seeds, 8 passage calls, 9 cross-reference calls, the Designer's split), so it is never worse than the model phase it replaces. A literal part runs its names first, then phrases, then topics. An underlying theme runs its topics first, because a theme reaches the graph through topics, not through the text. One part never spends another part's budget. With 2 literal parts and 3 themes the plan phase makes at most 2 x 11 + 3 x 7 = 43 local calls (the seeds row is a cap, not a call; on the same basis the model phase of `GATHER_MODEL_CALLS` makes 23) plus one `read_verses` call per verse.

**Slots and the guaranteed share (decided on 2026-12-25, decision 4: 40 verses, 12 facts, at least 20 and 6 for the literal parts, the 60,000-character cap kept; the split rules below are the Designer's).** The plan phase has 40 verse slots and 12 fact slots on top of the code evidence (WI-038 had 20 and 6). The literal parts own at least 20 verse slots and 6 fact slots (shared equally when there are two); the themes share the other 20 verses and 6 facts equally (`20 // t` and `6 // t`, for `t` themes); the remainder (for example the 2 verses left by `20 // 3`) goes to the themes in plan order, one slot each. With no theme (`t` = 0, including the fallback plan), the literal parts take all 40 verses and 12 facts, and no share is computed. Slots a literal part cannot fill go to the themes; slots a theme cannot fill go back to the literal parts first. Inside a share, candidates are ranked as in section 15.14.3 (distinct items that reach the verse, then score, then Bible order). A candidate already in the code evidence is not added again, but it is tagged with the part (section 6). Session caps: 180 + 40 = 220 verses and 80 + 12 = 92 facts with an `ok` plan; The 60,000-character cap of the evidence is kept.

**Budget basis (verified in `thinking_gather.py` on 2026-12-25).** Three counts are kept apart, all local. (1) `GATHER_MAX_CALLS`, the `Session` budget, counts the calls made through `Session.call`, the `read_verses` calls of round 1 and round 2 included: today 49 (round 1) + 21 (round 2) + 180 (reads, `GATHER_READ_BUDGET`) + 23 (`GATHER_MODEL_CALLS`) = 273. The plan phase replaces the 23 calls of the model phase by its 43, so `GATHER_MAX_CALLS` becomes 273 - 23 + 43 = 293 calls. (2) The plan-phase reads are on top, as the model-phase reads are today (the session grows by `GATHER_MODEL_READ_BUDGET`, 20, when the phase starts): at most 40, so the session cap during the plan phase is 293 + 40 = 333 calls and reads. (3) Direct `GraphStore` queries are not `Session` calls and have their own allowances, as the bridge has (`GATHER_MODEL_BRIDGE_QUERIES`, 80); the subgraph routes of section 5.1 get one of 26 store queries (a new constant, proposal). So a question with an `ok` plan makes at most 293 calls, 40 plan-phase reads and 26 route store queries, 359 local operations in all, besides the existing store allowances that do not change. `GATHER_MAX_CALLS` itself is 293 with or without the routes.

Two choices of the build, kept as documented: a node that an earlier part already holds as a fact makes no second fact chunk for a later part (the later part still seeds it and uses its passages), and a verse chosen by one part is owned by that part, so a later part never takes it again and its route list names only the owning part; a plan call that the code gather already made is skipped and one that an earlier part made is answered from the earlier answer, so neither counts toward the 10 duplicate calls of the session. Every route of the plan phase starts with `suggested by the model for L1` (or the id of its part, such as `T2`), so the trace and the evaluator see which part brought each chunk.

**The same-label seed (decided on 2026-12-25, decision 16).** When the bridge makes a person a seed, the search topic whose label equals the person's label (found with `find_labels`) is seeded in the same step, counted with the reserved seed slots of the code gather (the case the simulation of section 3.4 did not run). It is part of the code gather, so it changes today's code evidence: TASK-164 replayed all 13 questions offline with and without it, with and without the saved items (section 3.4): no must-reach item is lost and none is gained, 3 seeds give way, so it is left out of the code gather behind the replay-only switch `SAME_LABEL_SEED`, awaiting the owner. JHN 12:6 is left to the per-part share of a literal part on the betrayer; the weight of two routes is not adopted.

### 5.1 Subgraph routes (decided on 2026-12-25, decision 12: reach all of them)

Each route is code, runs inside the plan phase of a part whose `kind` it fits (or after the answer, for the evidence-section note), and uses `GraphStore` queries directly, as the bridge and the reverse topics do; none of the eight `adr-038` tools changes. No route adds a DeepSeek call, a verse slot or a fact slot: a route's candidates fill the share of the part that ran it (section 5), so the literal guarantee holds by construction (a literal part's route evidence counts in the literal share; a theme's in the theme's share, down to its quota of section 6). Inside a share, a route fact for a `person`, `place` or `group` part ranks before the part's topic facts (it answers "who" and "where" directly), at most 2 facts per route per part; elsewhere it ranks after them. Every chunk a route brings carries the route text `suggested by the model for <part id>: <route>` (for example `L1: tribe`), so the trace and the evaluator see it. The numbers are proposals.

| Subgraph | Route | Part kinds | What it serves | Store queries (cap) | Slots | Prerequisite (section 3.5) | Task |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Tribes (`memberOfTribe`) | `claims_from(person, memberOfTribe)` gives the tribe; `claims_to_node(group, memberOfTribe)` gives at most 10 members | `person`, `group` | "which tribe", the members of a tribe, the people of a group; no theme | 1 per person or group node, at most 2 per part | the part's fact share, at most 2 facts | none | TASK-173 |
| Inverse family edges | `claims_to_node(person, parentOf)` gives the parents (the missing `childOf`) | `person` | genealogy, "who was the father of"; also the related topics of section 9 | 1 per person node, at most 1 per part | the part's fact share, at most 2 facts | none | TASK-173 |
| Person, place and group passages | `claims_from(node, hasForm)` then `claims_from(form, occursIn)` for at most 3 forms; verses ranked by the number of forms that reach them, then Bible order, then read | `person`, `place`, `group` | the passages where the person or place occurs, which `node_passages` cannot give (0 person nodes carry a route claim) | at most 4 per part, plus the reads of the verses kept | the part's verse share | none | TASK-173 |
| Locations (`hasLocation`) and OpenBible geocoding | `claims_from(place, hasLocation)`, then the coordinates of the location node; with no TIPNR location, the geocoded locations whose TIPNR tag equals the place's (the `adr-022` join) with their confidence; a place with a TIPNR location gets the TIPNR fact only, and the geocoded locations of its tag are not read | `place` | "where is it": a fact with the coordinates and the source; the TIPNR coordinates first, the OpenBible ones as other identifications with their confidence (Designer's proposal) | at most 3 per part | the part's fact share, at most 2 facts | the index keeps the coordinates (TASK-172, allowed by the accepted `adr-037` amendment) | TASK-175 |
| Place matches (`PlaceMatch`) | for a place with no coordinates after the step above, the `PlaceMatch` claims of the place, then the coordinates of the matched geocoded place, marked "matched by the same name only" | `place` | the same, for the places the exact-tag join leaves apart | 1 per part, inside the 3 above | inside the 2 location facts | the place-match source built by the maintainer's local run of `run_all --only place-match`, with its sidecar and the index rebuild (decision 19; `place-match-ai` never read); with 0 claims the step is skipped and the trace says so | TASK-175 |
| TVTMS alignments (`AlignmentClaim`) | (a) for a reference of the question, `passages_in` then `claims_from(passage, alignsTo)` gives "numbered X in other Bibles" as a fact; (b) after the answer, the same for each cited verse run, as a note of the evidence section (section 8), never sent to the model | `passage`; all parts for (b) | a verse number that differs between Bibles | (a) at most 2 per part; (b) at most 10 per question, counted with the store queries of section 9 | (a) the part's fact share, at most 1 fact; (b) none | none | TASK-176 |
| Sub-topics (reverse of `parentTopic`) | `claims_to_node(topic, parentTopic)` for the topic seeds of the part; the sub-topics whose labels share a token with the part's items become candidate seeds inside the part's seed cap; the others go to the related topics | `topic`, `event` and every underlying theme | the narrower topics of a theme (for example a sub-topic of a sin topic), which `describe_node` never returns | at most 2 per part | the part's seeds and shares | none | TASK-174 |
| Ontology terms (`TBox`) | a `semantic_search` hit of class `TBox` on a property or class of a route (`memberOfTribe`, `parentOf`, `hasLocation`, `alignsTo`, `Person`, `Place`, `Group`) turns that route on for the part even when the part's `kind` does not select it; a fixed table in code | every literal part | the route choice only; never evidence, never sent | 0 (the hits come from the part's own `semantic_search` calls) | none | none | TASK-174 |
| AI descriptions (`AiDescription`) | a `semantic_search` hit of class `AiDescription` becomes a seed of the node it describes (`bo:describes`), which then runs the routes of its kind; the text is not kept and not sent | literal parts | a person or place that the question describes without naming it | 1 per kept hit, at most 2 per part | the part's seeds and shares | the index keeps the `bo:describes` link (TASK-172, allowed by the accepted `adr-037` amendment); the text is never sent (decision 18) | TASK-177 |

Budget: a literal part makes at most 10 route queries and an underlying theme at most 2 (only its sub-topics), so with 2 literal parts and 3 themes the routes add at most 2 x 10 + 3 x 2 = 26 local store queries to the plan phase, in their own allowance outside `GATHER_MAX_CALLS`, which stays 293 calls (333 with the 40 plan-phase reads; 359 local operations with the route queries, section 5, budget basis); the verse reads of the passage route are among the 40 plan-phase reads already counted. The store queries after the answer go from 6 (section 9) to 16 (the 10 alignment notes). The DeepSeek calls stay at most three, the verse and fact caps stay 220 and 92 with an `ok` plan, the evidence stays under 60,000 characters, and the fallback plan (no parts but L1, `kind` unknown) runs no route, so `--no-understanding` keeps today's evidence. What the routes add to the requests is graph facts (`adr-037`), never a new kind of data; the description text is never sent (decision 18).

Not served by these routes: the theme kinds, except through the sub-topics. The routes serve the literal parts ("who", "where", genealogy, numbering), which is where the audit found the gaps; the deep themes still reach the graph through the Nave and search topics of section 3.1.

## 6. Evidence filtering

Today the filtering is hidden in `thinking_answer.build_evidence` (the caps and the drop order). It becomes its own stage, a pure function over the gather result and the plan that returns the kept chunks and a drop list, which `build_evidence` then renders.

1. **Tags.** Every chunk is tagged with the parts it serves: a plan-phase chunk with its part; a code chunk with every part whose items reach the same verse or node, and with `Q` (the whole question, counted as literal) otherwise. A chunk may serve several parts.
2. **Unrouted facts first.** A reverse-topic fact whose seed was refused carries links but no route (`grag-thinking.md` section 15.14.2: round 1 of question 4 made 69 facts, many of them such facts). These are dropped first, which frees the slots `TYPES#3` needs in question 4 (open decision 3 of section 15.14.6, folded from WI-039). Decided on 2026-12-25 (decision 3): drop unrouted facts first, not a higher fact cap; this changes today's code evidence, which the offline replay of TASK-165 reports.
3. **Drop order over the caps:** theme chunks first (the fewest routes, then the last in Bible order), down to a quota per theme (decided on 2026-12-25, decision 4: 4 verses and 1 fact); then literal plan-phase chunks; then today's order (round-2 verses, context verses, facts from the end, the verses with the fewest routes). So a theme can never push out a literal or code chunk.
4. **Trace.** One stage row `filter`: per reason (`unrouted`, `cap`, `chars`, `duplicate`) and per part, the count and the ids or references dropped, never text. The run file of the evaluator holds the same row.

**Offline replay of TASK-165** (13 questions, local index, no network and no DeepSeek call, no plan). In the trace row, the `count` of a reason is the number of distinct chunks dropped and the `count` of a part is per tag, so a chunk serving several parts makes them differ. The numbers up to the end of the `TYPES#3` position come from the code state with the filtering stage alone (before the gather eviction), where rule 2 is the only change from today's evidence. Rule 2 dropped 639 unrouted facts in all (21 to 68 per question), which cut the fact chunks from 80 to between 12 and 47 per question, and the must-reach coverage is 12 of 14 items with and without it, so rule 2 loses no must-reach item and gains none. `TYPES#3` is not in the facts of question 4, with or without rule 2: the gather result of question 4 already holds 80 facts, 55 unrouted and 25 routed, and `TYPES#3` is not among them, because the gather's own budget of `GATHER_MAX_FACTS` (80 fact chunks) is spent on the unrouted facts before the filtering stage runs. With that budget raised to 400 in a throwaway script, `TYPES#3` is in the gather result (position 83, one route, one link). So the filtering stage cannot free the slot by itself: the unrouted facts must not take a slot of the gather budget, which the gather now guarantees (the numbers from here on are with that eviction): with the budget full, a node that gets a route (a seed, or a round 2 topic passage) takes the slot of the last-added unrouted fact, and an unrouted fact never takes the slot of a routed one, the budget staying at 80. Replay after this change: `TYPES#3` is in the facts of question 4 (51 fact chunks, from 25), the must-reach coverage is still 12 of 14 items (none lost), the evidence of 11 of the 13 questions changed (more routed facts, 15 to 80 fact chunks per question), and the largest evidence is 50,990 characters, under the 60,000 cap.

## 7. Model answer structuring: the thinking prompt and its section contract

The thinking call stays the one call of `adr-039` (thinking enabled, `reasoning_effort` `high`, no tools, no temperature, `THINKING_MAX_TOKENS`). The user message adds, before the fenced evidence, the list of parts (`L1 (literal, event): <text>`, `T1 (underlying, theological): <text>`; the reasons are not sent, decided on 2026-12-25, decision 8), and each chunk header adds `serves: L1, T2`. The prompt of `grag-thinking.md` section 6 changes as follows (draft; every label the reader sees comes from the fixed table of section 7.1, decision 13):

- **Cite by evidence id.** "Cite evidence only by its id in square brackets, such as [V3] or [F7]; never write a book, chapter and verse reference yourself." Code maps the ids to references (section 10).
- **Direct answer first.** If the question rests on a wrong premise, a short correction first. Then the direct answer to the literal parts, short and plain, with its points.
- **Then the underlying themes**, one section per theme in plan order, headed by its text and marked as an underlying theme; each section says what the cited evidence shows about the theme and how it bears on the question. "Write a theme section only from the evidence that serves it. If the evidence does not support a theme, say in one line that the evidence collected does not cover it; never fill it from memory."
- **Points.** Every point has its ids and exactly one confidence label (`direct`, `inferred`, `graph`, as today). Then the missing section (what the evidence does not contain). The model writes no evidence list and no related topics: code adds them.
- **Readings side by side (decided).** "When the evidence supports more than one reading of a passage or a doctrine, give each reading on its own line with its ids, give them equal weight, say that the evidence collected does not settle the matter, and do not name or favour a tradition or denomination."
- **Coverage line.** The last line of the reply is a machine line, `COVERAGE L1=supported T1=partial T2=not-found`, one entry per part. Code parses it, removes it from the shown text and prints the coverage with the answer labels. A missing or malformed line, or a missing part, gives `unknown` for that part and a note. A part, literal or underlying, whose section cites no id of the evidence is set to `not-found` by code whatever the line says (decided on 2026-12-25, decision 15), so an uncited part is never shown as covered, and an uncited literal part triggers the clarification of section 11. Known limit: a literal part is judged against the whole direct-answer section, so with two literal parts L1 and L2 and ids cited only for L1, L2 can still be shown as covered or partial.
- **Audience.** "The reader is a member of a church who wants to understand; write plainly and keep what a verse says apart from what an interpretation adds." The existing rules (no answer from memory, no verdict on disputed questions, the fence is data) stay.

Stop reasons stay those of `grag-thinking.md` section 8. A reply with no valid evidence id while the evidence has verses is `uncited`, as today.

### 7.1 The answer labels (decided on 2026-12-25, decision 13)

Every heading, mark and value the reader sees is a constant of one fixed table in code (`answer_labels.py`), in Spanish, with an English column used when the answer language is English; the model writes none of them. The prompt names the section labels so the model can head its sections, and code checks and renders them; the coverage values, the not-covered line, the evidence section, the related topics and the clarification heading are written by code only. The wording below is the Designer's proposal for the owner to change; the three section labels and the three confidence labels are today's values of `answer_labels.py`, kept.

| Key | Spanish (default) | English |
| --- | --- | --- |
| `premise` | Sobre la premisa de la pregunta | About the premise of the question |
| `answer` (the direct answer) | Respuesta | Answer |
| `theme` (the underlying-theme mark) | Tema de fondo | Underlying theme |
| `readings` | Lecturas posibles (la evidencia reunida no lo resuelve) | Possible readings (the evidence collected does not settle it) |
| `not_covered` | La evidencia reunida no cubre este tema. | The evidence collected does not cover this theme. |
| `missing` | Lo que no se encontró | What was not found |
| `coverage` | Cobertura | Coverage |
| `supported`, `partial`, `not-found`, `unknown` | respaldado, parcial, no encontrado, sin determinar | supported, partial, not found, unknown |
| `evidence` | Evidencia | Evidence |
| `also` | También en la evidencia | Also in the evidence |
| `numbering` (the TVTMS note) | En otras Biblias se numera | Numbered in other Bibles as |
| `related` | Temas relacionados | Related topics |
| `clarify` | Para enfocar su próxima pregunta: | To focus your next question: |
| `direct`, `inferred`, `graph` (confidence) | texto directo, inferido de varios textos, dato del grafo | direct text, inferred from several texts, graph fact |

An answer language other than Spanish or English uses the Spanish column (the local Bible file is Spanish), and the trace notes it.

## 8. Evidence section structuring (code-built)

The evidence section is built by code from the verse ledger and the fact lines, never by the model (Designer's proposal). For the direct answer and then for each theme: the ids the answer cites for it, each rendered as its reference (a verse run as `GEN 4:16-17`, a fact as its kind, label and decoded id), its routes in short form, the TVTMS note "numbered X in other Bibles" when the cited verse run has an alignment (section 5.1, route (b)), and, in the console only, the verse text from the owner's local file. Then the chunks of the evidence the answer did not cite, by part, as references only ("also in the evidence"). The structure is an immutable value (part id, layer, cited ids, references, routes, kinds) so a later tool, such as the sermon builder that is out of scope, could consume it; nothing is written to disk. The trace file and the run file hold the same structure without verse text.

## 9. Possible related topics

Code, no model. From the seeds of the gather and the plan phase, in this order, at most 8 in all (proposal), each with its kind and English label as the graph holds it:

1. the parent topic, sub-topics and `seeAlso` neighbours of the topic seeds (`describe_node` for the parent and `seeAlso`; the sub-topics read as the reverse of `parentTopic`, decided on 2026-12-25 with decision 12, because the index holds no `hasSubtopic` edge and `describe_node` returns no children, verified in section 3);
2. the family edges of the person seeds (`parentOf`, `siblingOf`, `partnerOf`, and the parents read as the reverse of `parentOf`) and the tribe of a person seed (`memberOfTribe`);
3. the targets of the strongest cross-references of the cited verses that are not in the evidence (most votes first, at most 3);
4. graph nodes that a theme's topics reached through `semantic_search` but whose passages were not kept.

A node whose facts the answer already cites is left out. The labels are graph content (English, user-voted for OpenBible search topics, so marked as such); they are offered as directions for the next question, never as an answer. They need at most 6 more local structure queries (the sub-topic, parent and tribe reads included), counted in the trace with the 10 alignment notes of section 8, plus at most 16 label and passage-range lookups (each node read once, a candidate past the cap is skipped, never guessed), reported separately as `lookups`. The bound is 22 reads. With the 10 alignment note queries of section 8 (TASK-176, counted in the same trace row as `alignment_queries`, `alignment_cap`, `reads` and `reads_cap`) the structure reads are 16 and the bound 32 reads; the notes' passage-range lookups share the 16 lookups. The note shows the reference of the other numbering (the index keeps no name for it).

## 10. Citation by evidence id (folded from WI-039)

### 10.1 What was decided

`grag-thinking.md` section 15.14.8 records the owner's decision of 2026-12-25 to relax the unread-citation rule later, by accepting (a) references that appear in a fact line when the answer does not claim to quote them, (b) a range with at least one verse read, and (c) a passage named only in the not-found part, while an answer that claims direct text for an unread passage still fails. The same session fixed the numbered-book reading as a bug (done in the closing pull request of WI-038) and left the relaxations as rules for later. WI-039 held that work; the owner folded it into WI-040 on 2026-12-25.

Decided on 2026-12-25 (decision 1): citation by evidence id replaces the relaxations (a), (b) and (c), and the genuine-violation rule stays. The model cites `[V3]` or `[F7]`; code maps each id to its references from the ledger and the fact lines. A `[V..]` id is a run of verses that were read, so an unread verse cannot be cited and case (b) cannot occur; a `[F..]` id is a graph fact, cited as a graph fact, so case (a) becomes an ordinary `graph` citation. One rule stays as the genuine violation: a point labelled `direct` whose only support is a plain reference that is not a read verse fails. Other plain references the model writes despite the prompt (for example inside the missing section, case (c)) are listed in the notes as "named outside the evidence" and do not fail the evaluation (Designer's proposal). An id that is not in the evidence fails, like an unread citation today. A part whose section cites no id, literal or underlying, is set to `not-found` whatever the coverage line says (section 7, decided on 2026-12-25, decision 15).

### 10.2 Remaining parser edge cases (verified on 2026-12-25)

The plain-reference parser still reads the question's references and any reference the model writes. A local call of `ask.check_citations` with an invented book table (the names `Juan`, `1 Juan`, `2 Juan`, `3 Juan` passed to `grag_agent.default_books` through a stub; the real names of the CSV were not used) gave:

| Text | Read as | Expected (proposal) |
| --- | --- | --- |
| `1.º Juan 5:16` | `JHN 5:16` | `1JN 5:16` (an ordinal before a book) |
| `tengo 3 Juan 5:16` | `3JN 5:16` | `JHN 5:16`, because `3JN` has one chapter: a numbered-book reading whose chapter does not exist falls back to the unnumbered book |
| `compré 2 Juan 3 libros` | `JHN 3` | nothing: a whole-chapter reading followed by a lower-case word is not a reference |
| `vimos 1 Juan 5:16` | `1JN 5:16` | as read (the WI-038 fix) |

### 10.3 The language-name bug of the pipeline (verified in code)

`grag_agent.answer` passes `features.language`, the ISO 639-1 code the feature call returns, to `ANSWER_RULES`, so the default pipeline's prompt reads "Answer in es" (`grag_agent.py`, `answer_prompt` and `answer`). The thinking path maps the code with `ask.language_name` and is not affected. Fix: map the code through `ask.language_name` (or a shared helper) before the prompt; a test pins "Answer in Spanish" for the code `es`.

## 11. The clarification path

### 11.1 When it runs

The clarification call (call 3) runs when (a) the gather is empty (no verse and no fact), in which case the thinking call is not made; or (b) the coverage marks a literal part `not-found`. An underlying theme that is not covered, or a part marked `unknown`, is stated in the answer and does not trigger the call (decided on 2026-12-25, decision 7), so a model-inferred theme cannot cost a third call. It does not run after a thinking error, or with `--no-clarify` (a new flag, decided on 2026-12-25, decision 10), which uses the code-built list of section 11.4.

### 11.2 What it sends

The fixed clarification prompt; the question; the part texts with their layer, kind and coverage; the answer-language name (as the thinking call sends it, open decision 10 of `grag-thinking.md` section 12); and at most 12 graph topic labels with their kinds (the related topics of section 9 and, for a part not found, the best labels its topics reached through `semantic_search`). No verse text, no IRI, no fact line, no reason text, no fence token, no tool schema, never the key. The request fields: `deepseek-flash` (a constant `CLARIFY_MODEL`), thinking disabled, temperature 0, `max_tokens` 600, `response_format` JSON, timeout 30 s, no retry.

### 11.3 What it returns

One JSON object with exactly the key `clarifications`, a list of at most 4 objects with exactly `question` (a short question to the user, at most 140 characters, in the answer language) and `focus` (one of the labels it was given, or empty). Validation as in section 4.4: a `focus` that is not a given label is emptied, an item that reads as a Bible reference or holds the fence marks is dropped. The printed result: the heading `clarify` of the fixed table of section 7.1 and the items.

### 11.4 Fallback

On any failure, an invalid reply, `--no-clarify` or the cost guard (section 12), code builds the list: for each part not found, its text and "near it in the graph:" with at most 3 of the given labels; with no label, a fixed line asking for a person, a place or a passage. The fallback never raises and never blocks the answer.

### 11.5 Determinism, trace and privacy

As `grag-thinking.md` sections 15.7 and 15.8: temperature 0 does not promise the same reply; no cache in `ask`; one stage row `clarify` with model, status (`ok`, `fallback:<reason>`, `skipped:<reason>`), `finish_reason`, the three token counts, elapsed seconds and the item count; the item texts only in the console trace, cut to 80 characters; never the prompt, the raw reply or the key. The plan row adds the layer, kind and item counts per part; the part texts and reasons appear in the console trace only, cut to 80 characters, and in the evaluator's saved plan files outside the repository. The evaluator saves the validated plan to `plan/<number>.json` and the validated clarification items to `clarify/<number>.json` in its `--out` folder, outside the repository (decided on 2026-12-25, decision 6; the file names are the Designer's). `--show-evidence` prints each request before it is sent. The console warning names the three calls and when the third one runs.

## 12. Cost guard per question

Decided on 2026-12-25 (decision 5): before each call, code computes its worst-case cost with the method of section 4.6 and adds the reported usage of the calls already made. If a call would take the question past `MAX_QUESTION_COST` (0.08 US dollars), the call is not made: the plan call falls back to the code gather, the thinking call stops with a note and the stop reason `error`, the clarification call falls back to the code-built list. Worst case with the caps of this design at peak: plan about 0.0098 (option B), thinking about 0.044 (`grag-thinking.md` section 5), clarification about 0.001 (input about 1,000 tokens, output 600), about 0.055 in all, so the guard does not bind at the proposed value and only catches a run-away request.

## 13. The `adr-039` amendment and `CLAUDE.md`

The owner decided on 2026-12-25 to allow three DeepSeek calls per question. The amendment is written in `adr.md` under `adr-039` as Accepted 2026-12-25, with what each call sends; it left the plan call's model and thinking field to decision 2, now decided (option B of section 4.6: `deepseek-flash` with thinking enabled, compared with thinking disabled). The subgraph routes of section 5.1 add no call and send only graph facts, so they need no new line in the amendment; the description text stays out (decision 18). The index extension the location and description routes need is an amendment of `adr-037` in `adr.md` (decision 20), accepted by the owner on 2026-12-25.

The acceptance criteria were written in TASK-161: `AC-FR027-12` to `AC-FR027-26` in `.sdd/SPEC.md`. `AC-FR027-08` ("exactly one request is sent") is amended to hold with `--no-understanding` and `--no-clarify`, the path on which one request is still the rule; `AC-FR027-11` (the understanding call: four keys, thinking disabled) is kept as the record of WI-038 and is replaced by `AC-FR027-12` once TASK-163 is merged.

**`CLAUDE.md` (decision 14).** The owner edits `CLAUDE.md`, before any real run; the Designer does not. Proposed wording, for the owner to paste in place of the end of the sentence on what goes to DeepSeek, from "plus, for the question-answering agent only," to the end of the sentence. It needs no item for the answer-language name or the coverage values, which are fixed strings of code (verified on 2026-12-25): the name comes from the table `ask.LANGUAGES` (six names), and an unknown code is sent as the two or three letters the `--language` flag accepts (`[A-Za-z]{2,3}`); the coverage values sent to the clarification call are the four fixed tokens `supported`, `partial`, `not-found` and `unknown` that code parses from the coverage line:

> ...plus, for the question-answering agent only, the question, graph facts and verse text that `adr-037` lists, which `adr-038` may send over several model turns and `adr-039` (with its amendments of 2026-12-24 and 2026-12-25) over at most three calls per question (plan, thinking, clarification), plus the fixed prompts, the part texts and kinds the plan call returns, graph topic labels for the clarification, and the tool schemas, and nothing else from the repository (owner approval 2026-12-25).

## 14. Tests and offline measures

Test-first, invented data, fake transports, no network, no real model, no key, no real Bible text:

- **Plan call:** the request holds only the fixed prompt and the question with the thinking field of the chosen option; each fallback reason gives one literal part equal to the question and the code evidence; the item rules (more than 2 literal or 3 underlying parts, no literal part, a kind that does not fit the layer, an underlying part with no reason, duplicate id, reference-like items, long items, fence marks); a part's `text` and `reason` never reach `lookup_name`, `search_text` or `semantic_search`; a `text` or `reason` with a line break, a control character, the fence marks, a reference or too many characters is rejected and its part dropped; with option B the `reasoning_content` is dropped and never stored.
- **Plan phase:** with an `ok` plan the code verses, facts and routes equal those with no plan; the literal share is kept when every theme has more candidates than its share; a verse reachable only from a theme's topic is in the evidence with the route `suggested by the model for T1`; one part never spends another's budget; two runs give the same evidence.
- **Filtering:** unrouted reverse-topic facts go first; theme chunks go before literal and code chunks over the caps, down to their quota; the drop row lists ids and references only.
- **Citation by id:** ids map to references; an unknown id fails; a `direct` point on an unread plain reference fails; other plain references are notes; the three parser cases of section 10.2 and the language name of section 10.3.
- **Answer structure:** the direct answer comes before the themes; the coverage line is parsed and removed; a missing line gives `unknown`; a theme section with no id is `not-found`, and so is a literal part marked `supported` with no cited id, which then triggers the clarification; readings side by side survive the rendering.
- **Evidence section and related topics:** built from the ledger and the facts only; no text in the trace file; the caps of section 9.
- **Clarification:** it runs on an empty gather (two calls, no thinking call) and on a literal part marked not found (three calls); it does not run for an uncovered theme; each fallback gives the code list; the request holds no verse text and only given labels; at most three requests per question in every path.
- **Cost guard:** a scripted large request is not sent.
- **Labels:** every heading, mark and value comes from the table of section 7.1, Spanish by default and English for `en`; a scripted reply that writes its own coverage value or heading does not change what is printed.
- **Subgraph routes:** on an invented index, each route of section 5.1 runs only for the part kinds it fits (or when a `TBox` hit turns it on), stops at its query cap and its fact cap, fills the share of the part that ran it, and carries its route text; a theme's route never takes a literal slot; the fallback plan runs no route; the index keeps the coordinates and the `bo:describes` link of invented shards and never the description text; with 0 `PlaceMatch` claims the step is skipped with a trace note; the alignment note is in the evidence section and in no request; no route adds a request.

Offline measures: `gather_replay --plan <folder>` (proposal) reads validated plan files written by hand or saved by the evaluator, outside the repository, and reports per question and per part whether the expected items are in the evidence, with and without the plan, and that no code item is lost. The 13 questions of `grag-thinking.md` section 9 are replayed without a plan as a regression check, and again after each route task of section 5.1, which must lose no must-reach item.

## 15. Evaluation

### 15.1 The owner's theme file

The owner provides, in the untracked folder `validation/`, for each of the 13 current questions, the underlying themes it should reach and the items (verses, and graph topics where useful) each theme should reach (decided on 2026-12-25); its format was decided on 2026-12-25 (decision 17): one JSON file, `validation/themes.json`, untracked, keyed by question number, each question with its themes, each theme with an `id`, a `label` and its `items`, each item a verse reference or a graph node id. No question text, theme or item is copied into the repository, its tests or its fixtures; the tests use an invented file of the same shape.

### 15.2 Deep-theme coverage, apart from the pass rule

The existing pass rule of the 13 questions (the must-reach items, the stop reason `answer`, no unread citation) is unchanged and stays the measure for a default switch. The evaluator adds a separate deep-theme report per question and in total:

- **Theme recall:** the share of the owner's themes matched by a plan theme. A plan theme matches an owner theme when its evidence (the chunks tagged with it) reaches at least one item of that owner theme; this is code-checkable and needs no judge. Themes matched only in wording are left to the owner's `judge` reading (the owner reads the answer and marks by hand whether the theme is treated, as for the `judge` items of the evaluator today).
- **Theme evidence coverage:** per owner theme, whether its items are in the evidence (a gather miss otherwise) and cited in a theme section (a thinking miss otherwise), as the `read` items report today.
- **Literal safety:** that every must-reach item of the pass rule that the plan-less gather reaches is still in the evidence with the plan.
- **Stated gaps:** the themes the answer marks `not-found`, and whether the owner expected them.

### 15.3 The precision check (offline first)

Precision answers the risk of section 4.7: the share of the model's underlying themes that match some owner theme (section 15.2), and, for information, the share of theme-tagged verses that are items of any owner theme. A range item (for example one passage of three verses) counts as reached only when every verse of it is in the evidence, and a single verse inside a range is not an item for recall or for the matching, but it is counted by the informational verse share. Before any real run it is measured offline with plan files written by hand (to measure the routes) and, after an approved run, with the evaluator's saved plan files (to measure the model). Decided on 2026-12-25 (decision 9): precision under 0.5 lowers the theme cap to 2 and tightens the prompt, as a review rule; the measure is reported, not a gate of the pass rule.

### 15.4 Real runs

Any new real run needs the owner's new explicit approval, which names how the comparison of option B with option A of section 4.6 is run and how many plan calls per question the run makes. The run reports per question the plan status, the parts by layer and kind, the measures of sections 15.2 and 15.3, whether the clarification ran, the number of calls and the cost against the estimate.

## 16. Not verified

The items of section 3.3 (the audit's own not-verified list); that the plan call returns themes the owner expects, with any of the three options; that `semantic_search` reaches the topics for themes such as sin, responsibility, murder or disobedience (that the graph holds labels for them is verified in section 3.1); that 40 verse and 12 fact slots fit under 60,000 characters (the WI-038 prototype's largest evidence with 20 and 6 was 55,599 characters, the measure of one row, row 10); the token counts of the plan and clarification calls (estimates); whether thinking tokens count against `max_tokens` for option B (`grag-thinking.md` section 4); the latency of three calls; that DeepSeek follows the id citation, the direct-answer-first order and the coverage line reliably; that the unrouted-fact rule frees `TYPES#3` for question 4 (worked out in section 15.14.6 from the request order, not run); that the per-part share brings JHN 12:6 into the evidence of question 8 (section 3.4 found the cause, verified, but the route is untested); the real book names of the local Bible file in the parser cases of section 10.2. For the subgraph routes of section 5.1: which of the 13 questions they change (none was replayed with them); the time and size of the index rebuild with the coordinates and the description links; that the place-match source converts and passes its shape check when run through `run_all` (its shards exist, but the run that wrote them left no marker, and why was not found); how many TIPNR places keep no coordinates after the `hasLocation` and exact-tag steps; the quality of the passages the person-passage route ranks first; that a `TBox` hit is ever returned for a question.

## 17. Decisions

The owner answered decisions 1 to 16 on 2026-12-25 in an interactive session (TASK-161), and decisions 17 to 20, found while recording those answers, later the same day. No decision is open. The amendment of `adr-037` that decision 20 requires was accepted by the owner on 2026-12-25, so nothing in the design blocks a task (section 17.1).

1. **Citation by evidence id** in place of the relaxations (a), (b) and (c) of `grag-thinking.md` section 15.14.8, keeping the genuine-violation rule. Decided 2026-12-25: yes. Consequence: the model cites `[V3]` and `[F7]`, code maps the ids to references, an unread verse cannot be cited, a `direct` point resting only on an unread plain reference still fails (section 10.1; TASK-166; `AC-FR027-15`).
2. **The plan model.** Decided 2026-12-25: `deepseek-flash` with thinking enabled for the first measured run, compared with thinking disabled on the same questions; `deepseek-v4-pro` only for the rows it misses, with a separate approval. Consequence: worst case about 0.0098 US dollars a plan call at peak; the `reasoning_content` is dropped; the run approval names how the comparison is run (section 4.6; TASK-163, TASK-171; `AC-FR027-12`).
3. **Fact cap of question 4.** Decided 2026-12-25: drop unrouted reverse-topic facts first in the filtering stage. Consequence: today's code evidence changes, and the offline replay of TASK-165 reports whether `TYPES#3` enters (section 6; `AC-FR027-14`).
4. **Plan size, slots and shares.** Decided 2026-12-25: as proposed, 1 or 2 literal parts and at most 3 themes; 40 verses and 12 facts for the plan phase, at least 20 verses and 6 facts for the literal parts; a theme quota of 4 verses and 1 fact; the 60,000-character cap kept. Consequence: session caps 220 verses and 92 facts with an `ok` plan; the subgraph routes of section 5.1 add no slot (sections 4.3, 5, 6; `AC-FR027-12` to `AC-FR027-14`).
5. **Cost guard.** Decided 2026-12-25: 0.08 US dollars per question, and the stop reason `error` when it blocks the thinking call. Consequence: the guard does not bind at the worst case of about 0.055 and only catches a run-away request (section 12; TASK-169; `AC-FR027-22`).
6. **Saved plan and clarification files** in the evaluator's `--out` folder, outside the repository, with the part texts and reasons. Decided 2026-12-25: accepted. Consequence: `plan/<number>.json` and `clarify/<number>.json` there, never in the repository (sections 11.5, 15.3; TASK-170; `AC-FR027-26`).
7. **Clarification trigger.** Decided 2026-12-25: only an empty gather or a literal part marked `not-found`; an uncovered theme or `unknown` does not trigger. Consequence: a model-inferred theme can never cost the third call (section 11.1; TASK-169; `AC-FR027-20`).
8. **The theme reasons.** Decided 2026-12-25: kept in the console trace and the saved files, not sent to the thinking call (sections 7, 11.5; `AC-FR027-24`).
9. **The precision threshold.** Decided 2026-12-25: 0.5, as a review rule and not a gate. Consequence: under 0.5 the theme cap drops to 2 and the prompt is tightened before any default switch; the pass rule is unchanged (sections 4.7, 15.3; TASK-170; `AC-FR027-26`).
10. **New flags.** Decided 2026-12-25: `--no-clarify` and `gather_replay --plan`, with `--no-understanding` kept as the name that turns the plan call off (sections 2, 11.1, 14; TASK-164, TASK-169).
11. **Follow-up questions in a session.** Decided 2026-12-25: deferred to a later Work Item, after the evaluation. Consequence: nothing of it is built in WI-040; because a follow-up would send the earlier answer to DeepSeek, that Work Item needs its own ADR line (a new amendment of `adr-039` or a new ADR) before any code.
12. **Unreached subgraphs.** Decided 2026-12-25: reach all of them (tribes, locations and coordinates, `PlaceMatch`, TVTMS alignments, `AiDescription` and `TBox`, the reverse of `parentTopic` as sub-topics, the reverse of `parentOf` as parents, person, place and group passages). Consequence: the routes of section 5.1, with no new DeepSeek call and no new verse or fact slot, 26 more local store queries in the plan phase in their own allowance (`GATHER_MAX_CALLS` stays 293 calls; 333 with the plan-phase reads; 359 local operations with the route queries; section 5, budget basis) and 10 more after the answer; the data prerequisites of section 3.5; new tasks TASK-172 to TASK-177; decisions 18, 19 and 20, answered the same day (`AC-FR027-25`).
13. **Answer labels** (`adr-038` decision 9, open until now). Decided 2026-12-25: a fixed Spanish table held in code, with English for `en`; no label is written by the model. Consequence: the table of section 7.1 (its wording is the Designer's proposal), TASK-167 to TASK-169 (`AC-FR027-23`).
14. **`CLAUDE.md`.** Decided 2026-12-25: the owner asked for proposed wording and edits `CLAUDE.md`. Consequence: the wording is in section 13; the owner's edit is needed before any real run (TASK-171).
15. **Uncited parts.** Decided 2026-12-25: code sets any part whose section cites no evidence id to `not-found`, whatever the coverage line says; for a literal part this triggers the clarification call (sections 7, 10.1; `AC-FR027-17`, `AC-FR027-20`).
16. **Person-label search topic and JHN 12:6.** Decided 2026-12-25: option B (JHN 12:6 left to the per-part share of section 5) with the same-label seed added, measured offline on all 13 questions before it is built; option A (the weight of two routes) not adopted (sections 3.4, 5; TASK-164; `AC-FR027-13`).
17. **The owner's theme file.** Decided 2026-12-25: JSON by question number, `validation/themes.json`, untracked; per question, themes with `id`, `label` and `items` (verse references or graph node ids). Consequence: TASK-170 parses this format and rejects a malformed file with a message; the tests use an invented file of the same shape (section 15.1; `AC-FR027-26`).
18. **AI-written description text.** Decided 2026-12-25: not sent to DeepSeek; in WI-040 a description hit is a seed of the node it describes, nothing more. Consequence: the text part of TASK-177 is dropped; the `CLAUDE.md` wording of section 13 needs no line for it; for this path it settles the description part of open decision 10 of `grag-thinking.md` section 12 (sections 3.5, 5.1; `AC-FR027-24`, `AC-FR027-25`).
19. **Place-match data.** Decided 2026-12-25: the maintainer runs the `place-match` step locally (`run_all --only place-match`, then the sidecar and the index rebuild; no DeepSeek call, no network, nothing uploaded), and `place-match-ai` stays out of the agent. Consequence: the `PlaceMatch` step of TASK-175 reads only the locally built `place-match` claims; the agent reads place matches that the release `v0.1.0` does not hold (sections 3.5, 5.1).
20. **The index extension.** Decided 2026-12-25: an ADR line is needed first. Consequence: the line is written in `adr.md` as an amendment of `adr-037` which the owner accepted on 2026-12-25 (status Accepted); TASK-172, TASK-175 and TASK-177 are no longer gated (section 3.5).

### 17.1 What still blocks

| Item | Blocks | Does not block |
| --- | --- | --- |
| None: the amendment of `adr-037` (decision 20) was accepted on 2026-12-25 | | TASK-162 to TASK-177 |

TASK-171 (the real run) waits for every task above it, so it needs no acceptance now (accepted 2026-12-25). TASK-170 no longer waits (decision 17), and neither does the `PlaceMatch` step of TASK-175 beyond its dependency on TASK-172 (decision 19).

Designer's choices reported here, for the owner to change: the file name of this design; the names `Plan`, `parts`, `layer`, `L1`, `T1`, the theme kinds `theological`, `moral` and `narrative`, `CLARIFY_MODEL`, `MAX_QUESTION_COST`, `--no-clarify` and `--plan`; the `COVERAGE` line format; the route text `suggested by the model for` followed by the part id and, for a subgraph route, its name; the split rules of the shares in section 5; the routes of section 5.1, their caps, their ranking and the `TBox` table; that the same-label seed counts with the reserved seed slots; the wording of the label table of section 7.1 and the Spanish column for other answer languages; the saved file names `plan/<number>.json` and `clarify/<number>.json`; the text of the amendment of `adr-037`, which the owner accepted; the order of the new tasks, with TASK-171 waiting for TASK-172 to TASK-177; every number marked proposal.
