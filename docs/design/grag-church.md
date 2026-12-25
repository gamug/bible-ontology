# The church answering pipeline: interpret the question deeply, gather per theme, structured answer

Status: outline design of WI-040 (parent `FR-027`, depends on WI-038), written on 2026-12-25 after an interactive session with the owner and the owner's correction of the same day. It extends `docs/design/grag-thinking.md` (sections 3, 5, 6, 8 and 15) and is linked from its section 16. The owner's decisions are marked "decided"; everything else is the Designer's proposal, for the owner to change. Facts marked "verified" were checked read-only on 2026-12-25 in the code or by a local call with invented data; facts marked "not verified" were not. WI-039 (the unread-citation rule, the fact cap of question 4 and the gather diagnosis of question 8) was folded into this Work Item by the owner on 2026-12-25 (section 10).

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
| 2 | Queries and subqueries over the graph | code | the code pivots of the whole question, the parts of the plan | the code gather (round 1 and round 2, unchanged) and one plan phase per part, literal parts first (section 5) | none |
| 3 | Evidence collecting | code | the gather results | verses (the ledger of verses read) and facts, each tagged with the parts it serves | none |
| 4 | Evidence filtering | code | the tagged chunks, the shares and quotas | the kept chunks and a trace of what was dropped and why (section 6) | none |
| 5 | Model answer structuring | thinking call | the fixed thinking prompt, the question, the part texts, the fenced evidence | the direct answer, then one section per theme, cited by evidence id, with one coverage entry per part (section 7) | call 2, thinking enabled; skipped when the evidence is empty |
| 6 | Evidence section structuring | code | the ledger, the fact lines, the ids the answer cites | the evidence section, never written by the model (section 8) | none |
| 7 | Possible related topics | code | the seeds of the gather and the plan phase | at most 8 graph topics near the question (section 9) | none |
| 8 | Answering, and clarification when needed | code, and the clarification call | the answer, the coverage, the related topics | the printed answer; when the evidence is empty or a literal part is not found, clarifying questions (section 11) | call 3, thinking disabled, only on its trigger |

With an empty gather the thinking call is skipped and the clarification call runs (two calls). With a literal part marked not found all three run. Otherwise only the first two run. With `--no-understanding` (kept as the flag name, Designer's choice) the plan call is not made and the plan is the fallback of section 4.5.

## 3. Subgraph audit (first task, read-only)

The owner asked that the agent serve every subgraph. Before any design of new routes the first task (TASK-159) checks, read-only, which subgraphs and sources the eight `adr-038` tools and the thinking gather reach, and which question kinds and theme kinds each serves. The audit reads the code and runs counts on the local index (`.cache/graph/index.sqlite` opened with `mode=ro`), printing counts, predicates and references only. What the Designer read in the code on 2026-12-25 is a starting point, not the audit:

| Subgraph or source | What the tools reach (read in code on 2026-12-25) | Status |
| --- | --- | --- |
| TIPNR persons, places, groups and name forms | `lookup_name` over the labels; passages through the name forms (`hasForm` then `occursIn`) in the bridge; a person node has no passage of its own in `node_passages` (verified in `grag-thinking.md` section 15.14.2) | read in code |
| TIPNR family edges | `describe_node` lists the edges of `store.chainable()` minus `parentTopic` and `hasSubtopic`; the chainable properties of `ontology/edges.ttl` are `parentOf`, `childOf`, `ancestorOf`, `descendantOf`, `siblingOf`, `partnerOf` and `crossReference` | read in code |
| TIPNR tribes (`memberOfTribe`) | not chainable in `ontology/edges.ttl`, so `describe_node` does not list it; no other tool was seen to return it | to verify |
| Nave's topics (`topicPassage`, `parentTopic`, `hasSubtopic`, `seeAlso`) | `node_passages`, `topics_for_passage`, `describe_node` (parent, sub-topics, `seeAlso`), the reverse topics of the gather | read in code |
| OpenBible search topics (`relevantTo`) | `node_passages`, `topics_for_passage`, `semantic_search` | read in code |
| OpenBible cross-references (`crossReference`) | `cross_references` | read in code |
| OpenBible geocoding (`hasLocation`) | no tool was seen to read the coordinates | to verify |
| Name-match bridge (`NameMatch`) | `lookup_name` returns the name matches of a node (`store.name_matches` selects kind `NameMatch` only) | read in code |
| Place matches (`PlaceMatch`) | `store.name_matches` does not select them, and no other tool was seen to | to verify |
| TVTMS versification (`AlignmentClaim`) | no tool was seen to read them | to verify |
| AI-labelled descriptions, TBox terms (retriever) | `semantic_search` over the retriever classes; whether the descriptions reach the evidence is open decision 10 of `grag-thinking.md` section 12 | to verify |

The underlying themes reach the graph mainly through topics (Nave's topics and OpenBible search topics), so the audit also reports, read-only, whether the topic subgraphs hold labels for the theme kinds of section 4 (for example sin, judgment, repentance, obedience), counting labels only.

Done-when of the audit: one table per subgraph in this file (section 3, replaced) with the predicates, counts, the tool or gather step that reaches it (or "not reached"), the question kinds and theme kinds it serves and an example route on invented terms; a list of unreached subgraphs with a proposal for each (a new route in the plan phase, or "out of scope" for the owner to confirm); nothing guessed, and every item it could not check listed as not verified. Adding a tool or a route for an unreached subgraph is not part of the audit: it becomes a task only after the owner's answer.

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

Caps (proposal): 1 or 2 literal parts, at most 3 underlying themes (section 4.7 on why the cap is low). Draft of the fixed prompt, to be fixed in the code task:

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

Fallback reasons are named as today (`transport`, `length`, `filtered`, `json`, `keys`, `types`, `empty`). On any fallback, and with `--no-understanding`, the plan is one literal part L1 whose text is the question itself, with no items and no theme: the gather is then exactly the code gather, and the answer keeps the structure of section 7 with the direct answer only.

### 4.6 Which model plans (open decision 2)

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
4. **An offline precision check** (section 15.3): over the owner's theme list for the 13 questions, the share of the model's themes whose evidence reaches at least one item the owner expects; if it falls under a threshold (proposal 0.5), the cap drops to 2 and the prompt is tightened before any default switch.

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

A literal part runs its names first, then phrases, then topics. An underlying theme runs its topics first, because a theme reaches the graph through topics, not through the text. One part never spends another part's budget. With 2 literal parts and 3 themes the plan phase makes at most 2 x 11 + 3 x 7 = 43 local calls (the seeds row is a cap, not a call; on the same basis the model phase of `GATHER_MODEL_CALLS` makes 23) plus one `read_verses` call per verse.

**Slots and the guaranteed share (proposal).** The plan phase has 40 verse slots and 12 fact slots on top of the code evidence (WI-038 had 20 and 6). The literal parts own at least 20 verse slots and 6 fact slots (shared equally when there are two); the themes share the other 20 verses and 6 facts equally (`20 // t` and `6 // t`, for `t` themes); the remainder (for example the 2 verses left by `20 // 3`) goes to the themes in plan order, one slot each. With no theme (`t` = 0, including the fallback plan), the literal parts take all 40 verses and 12 facts, and no share is computed. Slots a literal part cannot fill go to the themes; slots a theme cannot fill go back to the literal parts first. Inside a share, candidates are ranked as in section 15.14.3 (distinct items that reach the verse, then score, then Bible order). A candidate already in the code evidence is not added again, but it is tagged with the part (section 6). Session caps: 180 + 40 = 220 verses and 80 + 12 = 92 facts with an `ok` plan; `GATHER_MAX_CALLS` becomes 49 + 21 + 180 + 43 = 293 plus at most 40 plan-phase reads, 333 in all, all local. The 60,000-character cap of the evidence is kept (proposal; open decision 4).

Every route of the plan phase starts with `suggested by the model for L1` (or the id of its part, such as `T2`), so the trace and the evaluator see which part brought each chunk.

## 6. Evidence filtering

Today the filtering is hidden in `thinking_answer.build_evidence` (the caps and the drop order). It becomes its own stage, a pure function over the gather result and the plan that returns the kept chunks and a drop list, which `build_evidence` then renders.

1. **Tags.** Every chunk is tagged with the parts it serves: a plan-phase chunk with its part; a code chunk with every part whose items reach the same verse or node, and with `Q` (the whole question, counted as literal) otherwise. A chunk may serve several parts.
2. **Unrouted facts first.** A reverse-topic fact whose seed was refused carries links but no route (`grag-thinking.md` section 15.14.2: round 1 of question 4 made 69 facts, many of them such facts). These are dropped first, which frees the slots `TYPES#3` needs in question 4 (open decision 3 of section 15.14.6, folded from WI-039; this option changes today's code evidence, so it needs the owner's answer, open decision 3 below).
3. **Drop order over the caps:** theme chunks first (the fewest routes, then the last in Bible order), down to a quota per theme (proposal: 4 verses and 1 fact); then literal plan-phase chunks; then today's order (round-2 verses, context verses, facts from the end, the verses with the fewest routes). So a theme can never push out a literal or code chunk.
4. **Trace.** One stage row `filter`: per reason (`unrouted`, `cap`, `chars`, `duplicate`) and per part, the count and the ids or references dropped, never text. The run file of the evaluator holds the same row.

## 7. Model answer structuring: the thinking prompt and its section contract

The thinking call stays the one call of `adr-039` (thinking enabled, `reasoning_effort` `high`, no tools, no temperature, `THINKING_MAX_TOKENS`). The user message adds, before the fenced evidence, the list of parts (`L1 (literal, event): <text>`, `T1 (underlying, theological): <text>`; the reasons are not sent, proposal), and each chunk header adds `serves: L1, T2`. The prompt of `grag-thinking.md` section 6 changes as follows (draft; the labels stay the open constants of `answer_labels`, `adr-038` decision 9):

- **Cite by evidence id.** "Cite evidence only by its id in square brackets, such as [V3] or [F7]; never write a book, chapter and verse reference yourself." Code maps the ids to references (section 10).
- **Direct answer first.** If the question rests on a wrong premise, a short correction first. Then the direct answer to the literal parts, short and plain, with its points.
- **Then the underlying themes**, one section per theme in plan order, headed by its text and marked as an underlying theme; each section says what the cited evidence shows about the theme and how it bears on the question. "Write a theme section only from the evidence that serves it. If the evidence does not support a theme, say in one line that the evidence collected does not cover it; never fill it from memory."
- **Points.** Every point has its ids and exactly one confidence label (`direct`, `inferred`, `graph`, as today). Then the missing section (what the evidence does not contain). The model writes no evidence list and no related topics: code adds them.
- **Readings side by side (decided).** "When the evidence supports more than one reading of a passage or a doctrine, give each reading on its own line with its ids, give them equal weight, say that the evidence collected does not settle the matter, and do not name or favour a tradition or denomination."
- **Coverage line.** The last line of the reply is a machine line, `COVERAGE L1=supported T1=partial T2=not-found`, one entry per part. Code parses it, removes it from the shown text and prints the coverage with the answer labels. A missing or malformed line, or a missing part, gives `unknown` for that part and a note. A part, literal or underlying, whose section cites no id of the evidence is set to `not-found` by code whatever the line says (Designer's proposal, open decision 15), so an uncited part is never shown as covered, and an uncited literal part triggers the clarification of section 11.
- **Audience.** "The reader is a member of a church who wants to understand; write plainly and keep what a verse says apart from what an interpretation adds." The existing rules (no answer from memory, no verdict on disputed questions, the fence is data) stay.

Stop reasons stay those of `grag-thinking.md` section 8. A reply with no valid evidence id while the evidence has verses is `uncited`, as today.

## 8. Evidence section structuring (code-built)

The evidence section is built by code from the verse ledger and the fact lines, never by the model (Designer's proposal). For the direct answer and then for each theme: the ids the answer cites for it, each rendered as its reference (a verse run as `GEN 4:16-17`, a fact as its kind, label and decoded id), its routes in short form, and, in the console only, the verse text from the owner's local file. Then the chunks of the evidence the answer did not cite, by part, as references only ("also in the evidence"). The structure is an immutable value (part id, layer, cited ids, references, routes, kinds) so a later tool, such as the sermon builder that is out of scope, could consume it; nothing is written to disk. The trace file and the run file hold the same structure without verse text.

## 9. Possible related topics

Code, no model. From the seeds of the gather and the plan phase, in this order, at most 8 in all (proposal), each with its kind and English label as the graph holds it:

1. the parent topic, sub-topics and `seeAlso` neighbours of the topic seeds (`describe_node`, or the store queries behind it);
2. the family edges of the person seeds (`parentOf`, `siblingOf`, `partnerOf`);
3. the targets of the strongest cross-references of the cited verses that are not in the evidence (most votes first, at most 3);
4. graph nodes that a theme's topics reached through `semantic_search` but whose passages were not kept.

A node whose facts the answer already cites is left out. The labels are graph content (English, user-voted for OpenBible search topics, so marked as such); they are offered as directions for the next question, never as an answer. They need at most 6 more local store queries (proposal), counted in the trace.

## 10. Citation by evidence id (folded from WI-039)

### 10.1 What was decided and what is proposed

`grag-thinking.md` section 15.14.8 records the owner's decision of 2026-12-25 to relax the unread-citation rule later, by accepting (a) references that appear in a fact line when the answer does not claim to quote them, (b) a range with at least one verse read, and (c) a passage named only in the not-found part, while an answer that claims direct text for an unread passage still fails. The same session fixed the numbered-book reading as a bug (done in the closing pull request of WI-038) and left the relaxations as rules for later. WI-039 held that work; the owner folded it into WI-040 on 2026-12-25.

Proposal, for the owner to confirm (open decision 1): replace the relaxations by citation by evidence id. The model cites `[V3]` or `[F7]`; code maps each id to its references from the ledger and the fact lines. A `[V..]` id is a run of verses that were read, so an unread verse cannot be cited and case (b) cannot occur; a `[F..]` id is a graph fact, cited as a graph fact, so case (a) becomes an ordinary `graph` citation. One rule stays as the genuine violation: a point labelled `direct` whose only support is a plain reference that is not a read verse fails. Other plain references the model writes despite the prompt (for example inside the missing section, case (c)) are listed in the notes as "named outside the evidence" and do not fail the evaluation (proposal). An id that is not in the evidence fails, like an unread citation today. A part whose section cites no id, literal or underlying, is set to `not-found` whatever the coverage line says (section 7, open decision 15).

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

The clarification call (call 3) runs when (a) the gather is empty (no verse and no fact), in which case the thinking call is not made; or (b) the coverage marks a literal part `not-found`. An underlying theme that is not covered is stated in the answer and does not trigger the call (proposal), so a model-inferred theme cannot cost a third call. It does not run after a thinking error, or with `--no-clarify` (a new flag, proposal), which uses the code-built list of section 11.4.

### 11.2 What it sends

The fixed clarification prompt; the question; the part texts with their layer, kind and coverage; the answer-language name (as the thinking call sends it, open decision 10 of `grag-thinking.md` section 12); and at most 12 graph topic labels with their kinds (the related topics of section 9 and, for a part not found, the best labels its topics reached through `semantic_search`). No verse text, no IRI, no fact line, no reason text, no fence token, no tool schema, never the key. The request fields: `deepseek-flash` (a constant `CLARIFY_MODEL`), thinking disabled, temperature 0, `max_tokens` 600, `response_format` JSON, timeout 30 s, no retry.

### 11.3 What it returns

One JSON object with exactly the key `clarifications`, a list of at most 4 objects with exactly `question` (a short question to the user, at most 140 characters, in the answer language) and `focus` (one of the labels it was given, or empty). Validation as in section 4.4: a `focus` that is not a given label is emptied, an item that reads as a Bible reference or holds the fence marks is dropped. The printed result: a heading such as "To focus your next question:" (label in the answer-label constants) and the items.

### 11.4 Fallback

On any failure, an invalid reply, `--no-clarify` or the cost guard (section 12), code builds the list: for each part not found, its text and "near it in the graph:" with at most 3 of the given labels; with no label, a fixed line asking for a person, a place or a passage. The fallback never raises and never blocks the answer.

### 11.5 Determinism, trace and privacy

As `grag-thinking.md` sections 15.7 and 15.8: temperature 0 does not promise the same reply; no cache in `ask`; one stage row `clarify` with model, status (`ok`, `fallback:<reason>`, `skipped:<reason>`), `finish_reason`, the three token counts, elapsed seconds and the item count; the item texts only in the console trace, cut to 80 characters; never the prompt, the raw reply or the key. The plan row adds the layer, kind and item counts per part; the part texts and reasons appear in the console trace only, cut to 80 characters, and in the evaluator's saved plan files outside the repository. The evaluator saves the validated clarification items to `clarify/<number>.json` in its `--out` folder, outside the repository (proposal, open decision 6). `--show-evidence` prints each request before it is sent. The console warning names the three calls and when the third one runs.

## 12. Cost guard per question

Proposal: before each call, code computes its worst-case cost with the method of section 4.6 and adds the reported usage of the calls already made. If a call would take the question past `MAX_QUESTION_COST` (proposal 0.08 US dollars), the call is not made: the plan call falls back to the code gather, the thinking call stops with a note and the stop reason `error` (proposal; open decision 5), the clarification call falls back to the code-built list. Worst case with the caps of this design at peak: plan about 0.0098 (option B), thinking about 0.044 (`grag-thinking.md` section 5), clarification about 0.001 (input about 1,000 tokens, output 600), about 0.055 in all, so the guard does not bind at the proposed value and only catches a run-away request.

## 13. The `adr-039` amendment and `CLAUDE.md`

The owner decided on 2026-12-25 to allow three DeepSeek calls per question. The amendment is written in `adr.md` under `adr-039` as Accepted 2026-12-25, with what each call sends. The `CLAUDE.md` sentence on what goes to DeepSeek names `adr-037` and `adr-038` only; the owner must update it to name `adr-039` and its amendments (the Designer does not edit `CLAUDE.md`). `AC-FR027-08` ("exactly one request is sent") and `AC-FR027-11` (four keys, thinking disabled) no longer describe the path once WI-040 is built; the acceptance criteria are written with the owner before development (TASK-161), following the precedent of the WI-039 outline, which had none. If the owner chooses option B or C of section 4.6, the plan call's thinking field is part of that wording.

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

Offline measures: `gather_replay --plan <folder>` (proposal) reads validated plan files written by hand or saved by the evaluator, outside the repository, and reports per question and per part whether the expected items are in the evidence, with and without the plan, and that no code item is lost. The 13 questions of `grag-thinking.md` section 9 are replayed without a plan as a regression check.

## 15. Evaluation

### 15.1 The owner's theme file

The owner provides, in the untracked folder `validation/`, for each of the 13 current questions, the underlying themes it should reach and the items (verses, and graph topics where useful) each theme should reach (decided on 2026-12-25); its format is agreed in TASK-161 (proposal: one JSON or YAML file keyed by question number, each theme with a short id, a label and its items). No question text, theme or item is copied into the repository, its tests or its fixtures; the tests use an invented file of the same shape.

### 15.2 Deep-theme coverage, apart from the pass rule

The existing pass rule of the 13 questions (the must-reach items, the stop reason `answer`, no unread citation) is unchanged and stays the measure for a default switch. The evaluator adds a separate deep-theme report per question and in total:

- **Theme recall:** the share of the owner's themes matched by a plan theme. A plan theme matches an owner theme when its evidence (the chunks tagged with it) reaches at least one item of that owner theme; this is code-checkable and needs no judge. Themes matched only in wording are left to the owner's `judge` reading (the owner reads the answer and marks by hand whether the theme is treated, as for the `judge` items of the evaluator today).
- **Theme evidence coverage:** per owner theme, whether its items are in the evidence (a gather miss otherwise) and cited in a theme section (a thinking miss otherwise), as the `read` items report today.
- **Literal safety:** that every must-reach item of the pass rule that the plan-less gather reaches is still in the evidence with the plan.
- **Stated gaps:** the themes the answer marks `not-found`, and whether the owner expected them.

### 15.3 The precision check (offline first)

Precision answers the risk of section 4.7: the share of the model's underlying themes that match some owner theme (section 15.2), and, for information, the share of theme-tagged verses that are items of any owner theme. Before any real run it is measured offline with plan files written by hand (to measure the routes) and, after an approved run, with the evaluator's saved plan files (to measure the model). Proposal: precision under 0.5 lowers the theme cap to 2 and tightens the prompt; the measure is reported, not a gate of the pass rule.

### 15.4 Real runs

Any new real run needs the owner's new explicit approval, which names the plan option of section 4.6 and how many plan calls per question the run makes. The run reports per question the plan status, the parts by layer and kind, the measures of sections 15.2 and 15.3, whether the clarification ran, the number of calls and the cost against the estimate.

## 16. Not verified

The rows "to verify" of section 3; that the plan call returns themes the owner expects, with any of the three options; that the graph holds topics for themes such as sin, responsibility, murder or disobedience and that `semantic_search` reaches them; that 40 verse and 12 fact slots fit under 60,000 characters (the WI-038 prototype's largest evidence with 20 and 6 was 55,599 characters, the measure of one row, row 10); the token counts of the plan and clarification calls (estimates); whether thinking tokens count against `max_tokens` for option B (`grag-thinking.md` section 4); the latency of three calls; that DeepSeek follows the id citation, the direct-answer-first order and the coverage line reliably; that the unrouted-fact rule frees `TYPES#3` for question 4 (worked out in section 15.14.6 from the request order, not run); the cause of the gather miss of question 8 (TASK-160); the real book names of the local Bible file in the parser cases of section 10.2.

## 17. Open decisions for the owner

1. **Citation by evidence id** in place of the relaxations (a), (b) and (c) of `grag-thinking.md` section 15.14.8, keeping the genuine-violation rule (section 10.1). Recommendation: yes; it removes the unread-citation failures by construction.
2. **The plan model** (section 4.6): A flash with thinking disabled, B flash with thinking enabled, or C `deepseek-v4-pro`. Recommendation: B for the first measured run (worst case about 0.0098 US dollars a question at peak), compared with A on the same questions, C only for the rows B misses.
3. **Fact cap of question 4:** drop unrouted reverse-topic facts first in the filtering stage, or raise the fact cap (section 6). Both change today's code evidence. Recommendation: drop unrouted facts, because they carry no route the answer can explain.
4. **Plan size, slots and shares:** 1 or 2 literal parts and at most 3 themes; 40 verses and 12 facts for the plan phase, at least 20 verses and 6 facts for the literal parts; a theme quota of 4 verses and 1 fact; the evidence cap kept at 60,000 characters (sections 4.3, 5 and 6). Recommendation: accept, then adjust with the offline measure.
5. **Cost guard** at 0.08 US dollars per question, and the stop reason when it blocks the thinking call (section 12). Recommendation: accept.
6. **Saved plan and clarification files** in the evaluator's `--out` folder, outside the repository, including the part texts and reasons (sections 11.5 and 15.3). Recommendation: yes, like the understanding files.
7. **Clarification trigger:** an empty gather or a literal part marked `not-found`; an uncovered theme or `unknown` does not trigger (section 11.1). Recommendation: accept.
8. **The theme reasons:** kept in the console trace and the saved files, not sent to the thinking call (section 7). Recommendation: accept; the thinking call needs the theme, not the model's justification.
9. **The precision threshold** of 0.5 and its consequence (section 15.3). Recommendation: accept as a review rule, not a gate.
10. **New flags:** `--no-clarify` and `gather_replay --plan`, with `--no-understanding` kept as the name that turns the plan call off. Recommendation: accept.
11. **Follow-up questions in a session** (Designer's proposal): within one `ask` session, a follow-up reuses the plan and the ledger of the previous question, kept in memory only, and gathers only for its new parts. Recommendation: defer to a later Work Item after the evaluation, because it changes what a call sends (the earlier answer) and needs its own ADR line.
12. **Unreached subgraphs** found by the audit (section 3): a new route for each, or out of scope. Decided after TASK-159.
13. **Answer labels** (`adr-038` decision 9, still open), now including the direct-answer heading, the underlying-theme mark, the coverage values, the not-covered line, the readings line, the evidence section, the related topics and the clarification heading.
14. **`CLAUDE.md`**: the owner's own edit of the sentence on what goes to DeepSeek, before any real run (section 13).
15. **Uncited parts** (sections 7 and 10.1): code sets any part whose section cites no evidence id to `not-found`, whatever the coverage line says; for a literal part this triggers the clarification call. Recommendation: accept, so a part is never shown as covered without evidence.

Designer's choices reported here, for the owner to change: the file name of this design; the names `Plan`, `parts`, `layer`, `L1`, `T1`, the theme kinds `theological`, `moral` and `narrative`, `CLARIFY_MODEL`, `MAX_QUESTION_COST`, `--no-clarify` and `--plan`; the `COVERAGE` line format; the route text `suggested by the model for` followed by the part id; that code sets an uncited part to `not-found`; every number marked proposal.
