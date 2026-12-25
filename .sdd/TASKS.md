# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-038 are complete and recorded there; their task text stays in the git history.

## WI-040 — Church answering pipeline: split the question, gather per sub-question, structured answer

- [ ] **WI-040** (parent FR-027; design `docs/design/grag-church.md`, confirmed with the owner's decisions of 2026-12-25 in TASK-161; `adr-039` amendment of 2026-12-25; acceptance criteria `AC-FR027-08` (amended) and `AC-FR027-12` to `AC-FR027-26`; depends on WI-038)

WI-039 (the unread-citation rule, the fact cap of question 4 and the question 8 gather) was folded into WI-040 by the owner on 2026-12-25; its items are TASK-160, TASK-165 and TASK-166. The acceptance criteria were written in TASK-161 before any code task (the WI-039 outline had none); each task names the criteria it implements. The owner decided all 20 decisions of the design section 17 on 2026-12-25; the one item that still blocks is the owner's explicit acceptance of the Proposed amendment of `adr-037` (decision 20), a gate of TASK-172, TASK-175 and TASK-177 (section 17.1). Shared rules: one pull request per task with at least two review rounds (`adr-031`, `adr-033`); test-first with pytest on invented data (a small invented index and CSV, fake retriever, fake chat transports), no network, no real model, no key, no real Bible text; no question, theme or item of `validation/` is copied into the repository; every number of the design is a proposal; any real run needs the owner's new explicit approval. No task depends on a later one, except TASK-171 (the real run), which also waits for the subgraph route tasks TASK-172 to TASK-177 added on 2026-12-25 (decision 12), so that one run measures them; the order has no cycle.

- [x] **TASK-159** (WI-040) Read-only subgraph audit (`docs/design/grag-church.md` section 3). No dependency.
  - Read the code of the eight `adr-038` tools and of `thinking_gather`, and count on the local index opened with `mode=ro`, printing counts, predicates and references only: for every subgraph and source (TIPNR persons, places, groups, forms, family edges and tribes; Nave's topics; OpenBible search topics, cross-references and geocoding; `NameMatch`; `PlaceMatch`; TVTMS `AlignmentClaim`; the retriever classes) which tool or gather step reaches it, and which question kinds and theme kinds it serves; whether the topic subgraphs hold labels for theme kinds such as sin, judgment, repentance and obedience (label counts only).
  - Done when: section 3 of the design holds the verified table, the list of unreached subgraphs with a proposal for each, and a "not verified" list; no code changes; nothing guessed.

- [x] **TASK-160** (WI-040; folded from WI-039) Read-only offline diagnosis of the gather miss of question 8 (MAT 26:14-15, JHN 12:6). Depends on TASK-159.
  - Replay the gather on the local data with the network blocked and no DeepSeek call (`gather_replay`, with and without the saved understanding file), and trace which routes come near the two passages (text hits, bridge counts, seeds, topics and cross-references), printing references, ids, scores and counts only; no question text.
  - Done when: a diagnosis subsection in `docs/design/grag-church.md` names the cause, verified, and a proposed route (or states that no route was found); no code changes.

- [x] **TASK-161** (WI-040) Design confirmation and acceptance criteria. Depends on TASK-159 and TASK-160.
  - The owner answers the decisions of `docs/design/grag-church.md` section 17 (1 to 20, answered on 2026-12-25); the design is updated with the answers and the audit; the acceptance criteria of WI-040 are added to `FR-027` in `.sdd/SPEC.md`, including the amendment or replacement of `AC-FR027-08` and `AC-FR027-11`; the format of the owner's theme file in `validation/` is agreed; the owner edits the `CLAUDE.md` sentence on what goes to DeepSeek.
  - Done when: decisions 1 to 20 are answered and recorded, the amendment of `adr-037` that decision 20 requires is written in `adr.md` as Proposed (its acceptance is a gate of TASK-172, not of this task), the acceptance criteria are in the SPEC and the SDD validation passes.

- [ ] **TASK-162** (WI-040; `AC-FR027-16`) The language name of the pipeline prompt and the remaining citation parser cases (design sections 10.2 and 10.3). Depends on TASK-161.
  - Tests first: the pipeline prompt says "Answer in Spanish" for the code `es` (today "Answer in es"); `1.º Juan 5:16` reads as `1JN 5:16`; `tengo 3 Juan 5:16` reads as `JHN 5:16` because `3JN` has one chapter; `compré 2 Juan 3 libros` reads as no reference; the WI-038 case `vimos 1 Juan 5:16` stays `1JN 5:16`; invented book names only.
  - Done when: the tests pass and no other reading changes on the existing parser tests.

- [ ] **TASK-163** (WI-040; `AC-FR027-12`, `AC-FR027-24`) The plan call (design section 4). Depends on TASK-161.
  - Replace the understanding call by the plan call with the schema, caps, validation and fallback of sections 4.3 to 4.5, and the model the owner chose on 2026-12-25 (decision 2, section 4.6): `deepseek-flash` with thinking enabled, `reasoning_effort` `high`, no temperature, `max_tokens` 8,000, with thinking disabled kept as a constant switch for the comparison run; the fallback plan has an empty `kind`; the request holds only the fixed prompt and the question; with thinking enabled the `reasoning_content` is dropped and never stored.
  - Tests first: every item and part rule (layers, kinds, reasons, caps, references, fence marks, no literal part); each fallback reason gives one literal part equal to the question and the code evidence; a part's `text` and `reason` never reach `lookup_name`, `search_text` or `semantic_search`; a `text` or `reason` with a line break, a control character, the fence marks, a reference or too many characters is rejected and its part dropped, and with no literal part left the fallback applies; the trace and run file hold counts, layers and kinds, never the prompt, the reply or the key.
  - Done when: the tests pass and `ask --agent thinking --no-understanding` gives the same evidence as before.

- [ ] **TASK-164** (WI-040; `AC-FR027-13`) The gather per part: the plan phase (design section 5) and `gather_replay --plan`. Depends on TASK-163.
  - The WI-038 model phase becomes one plan phase per part after round 2, literal parts first, with the per-part budgets, the 40 verse and 12 fact slots, the literal guaranteed share, the routes `suggested by the model for L1` (or `T1` and so on), and the replay option reading validated plan files from outside the repository.
  - Tests first: with an `ok` plan the code verses, facts and routes equal those with no plan; the literal share holds when every theme has more candidates than its share; a verse reachable only from a theme's topic is in the evidence with its route; one part never spends another's budget; a part's `text` and `reason` never reach `lookup_name`, `search_text` or `semantic_search` (a fake store and Bible record every query); with no theme the literal parts take all 40 verses and 12 facts; each cap stops; two runs give the same evidence.
  - Before building the same-label seed of the design section 3.4 (question 8), measure it offline: `gather_replay` on all 13 questions, with and without the saved items, with and without the seed (a patched or flagged bridge step used only in the replay), comparing the evidence (verse, fact and seed counts, the seeds that gave way) and the must-reach coverage; counts, ids and references only, no question text. The owner decided on 2026-12-25 (decision 16) to build it, counted with the reserved seed slots, only if no must-reach item is lost; JHN 12:6 is left to the per-part share and the weight of two routes is not built.
  - Done when: the tests pass and the offline replay of the 13 questions without a plan gives today's evidence.

- [ ] **TASK-165** (WI-040; folded from WI-039; `AC-FR027-14`) The evidence filtering stage (design section 6), with the fact cap of question 4. Depends on TASK-164.
  - A pure function over the gather result and the plan: part tags, unrouted reverse-topic facts dropped first (decided on 2026-12-25, decision 3), theme chunks dropped before literal and code chunks down to their quota, the `filter` trace row with counts, ids and references only.
  - Tests first: each drop rule and its order; a theme never pushes out a literal or code chunk; the trace holds no text.
  - Done when: the tests pass and the offline replay reports whether `TYPES#3` is in the facts of question 4.

- [ ] **TASK-166** (WI-040; folded from WI-039; `AC-FR027-15`) Citation by evidence id and the genuine-violation rule (design section 10.1). Depends on TASK-161 and TASK-162.
  - Code maps `[V..]` and `[F..]` ids to references; an id not in the evidence fails; a `direct` point whose only support is an unread plain reference fails; other plain references outside the evidence are notes that do not fail; the evaluator applies the same rule.
  - Tests first: each case with scripted answers on invented evidence.
  - Done when: the tests pass and the existing `uncited` and unread-citation tests are updated to the new rule.

- [ ] **TASK-167** (WI-040; `AC-FR027-17`, `AC-FR027-23`) The structured thinking prompt and the answer rendering (design sections 7 and 7.1). Depends on TASK-165 and TASK-166.
  - The part list and `serves:` headers in the user message, without the theme reasons; the section contract (premise correction, direct answer first, then one section per theme, the not-covered line, readings side by side, the missing section); the `COVERAGE` line parsed and removed; any part, literal or underlying, whose section cites no evidence id set to `not-found` (decision 15); the fixed label table of section 7.1 in `answer_labels.py`, Spanish by default and English for `en` (decision 13).
  - Tests first: the prompt holds the contract and no verse text outside the fence; scripted replies with and without a valid coverage line; the order of the rendered sections; the readings block kept; every printed heading and coverage value comes from the table, whatever the reply writes.
  - Done when: the tests pass and the request is still the one thinking call with no tools and no temperature.

- [ ] **TASK-168** (WI-040; `AC-FR027-18`, `AC-FR027-19`) The code-built evidence section and the related topics (design sections 8 and 9). Depends on TASK-167.
  - Tests first: the section is built from the ledger and the fact lines only, by part, cited ids first; verse text only in the console; at most 8 related topics in the order of section 9, cited nodes left out, the store queries counted.
  - Done when: the tests pass and the trace file and the run file hold the structure without verse text.

- [ ] **TASK-169** (WI-040; `AC-FR027-20`, `AC-FR027-21`, `AC-FR027-22`, `AC-FR027-24`) The clarification call, its fallback and the cost guard (design sections 11 and 12). Depends on TASK-168.
  - The call only on an empty gather (no thinking call) or a literal part marked `not-found`; the request of section 11.2; validation of section 11.3; the code-built fallback; `--no-clarify`; the console warning for three calls; the cost guard before every call at 0.08 US dollars, with the stop reason `error` when it blocks the thinking call (decision 5).
  - Tests first: the trigger cases, at most three requests per question in every path, no verse text in the request, `focus` only from the given labels, each fallback reason, a scripted large request not sent, the key never shown.
  - Done when: the tests pass and the README documents the new flag if its command table lists the `ask` flags.

- [ ] **TASK-170** (WI-040; `AC-FR027-26`) The evaluator extension and the offline measures (design sections 14 and 15). Depends on TASK-169. The owner's theme file is `validation/themes.json`, untracked (decision 17): JSON keyed by question number, each question with its themes, each theme with `id`, `label` and `items` (verse references or graph node ids); the evaluator parses it and refuses a malformed file with a message.
  - The deep-theme report from the owner's theme file in `validation/` (theme recall, theme evidence coverage, literal safety, stated gaps) separate from the pass rule; the precision check of section 15.3 offline with hand-written plan files and with saved ones; the saved plan and clarification files (`plan/<number>.json`, `clarify/<number>.json`) in `--out`, outside the repository; the cost estimate of the three calls; the precision threshold 0.5 reported as a review rule, never a gate (decision 9).
  - Tests first: an invented theme file and invented runs; the pass rule unchanged; no question or theme text in the repository.
  - Done when: the tests pass and the offline report of the 13 questions with hand-written plan files is given to the owner.

- [ ] **TASK-171** (WI-040; every criterion of WI-040) One owner-approved real run. Depends on TASK-170 and on TASK-172 to TASK-177 (the one exception to the order rule above).
  - **Gate: do not start until the owner approves the run explicitly**, naming how the plan call with thinking enabled is compared with thinking disabled on the same questions (decision 2) and how many plan calls per question the run makes, and until the owner has edited the `CLAUDE.md` sentence on what goes to DeepSeek (decision 14, wording in the design section 13).
  - Done when: the run is reported (pass rule, deep-theme report, precision, calls and cost against the estimate), the results are recorded in the design and the CHANGELOG, and the owner decides on the default. Follow-up questions in a session are deferred to a later Work Item with its own ADR line (decision 11).

Subgraph route tasks, added on 2026-12-25 with the owner's decision 12 ("reach all of them", design sections 3.2, 3.5 and 5.1). No route adds a DeepSeek call, a verse slot or a fact slot; a route fills the share of the part that ran it; the routes add at most 26 local store queries to the plan phase (`GATHER_MAX_CALLS` 333 to 359) and 10 after the answer. Each task replays the 13 questions offline when done and must lose no must-reach item.

- [ ] **TASK-172** (WI-040; `AC-FR027-25`) The index keeps the coordinates and the description links (design section 3.5). Depends on TASK-161. **Gate: do not start until the owner accepts the Proposed amendment of `adr-037` in `adr.md` (decision 20).**
  - `graph_store` keeps, from the same shard parse, the `bo:Location` nodes with `bo:latitude`, `bo:longitude`, `bo:confidence` and `bo:tipnrTag`, and the `bo:describes` link of the `bo:AiDescription` nodes, never `bo:descriptionText`; the index version changes so the local index is rebuilt, shard by shard, resumable, with its progress bar; two new read-only queries return the location of a node and the node a description describes.
  - Tests first: invented shards with TIPNR and geocoded locations and invented descriptions; the new rows are indexed and the description text is in no table; a stopped rebuild resumes; every existing store query returns what it returned before on the existing fixtures.
  - Done when: the tests pass and a local rebuild reports the counts of locations and description links (counts only).

- [ ] **TASK-173** (WI-040; `AC-FR027-25`) The person, family and passage routes (design section 5.1). Depends on TASK-165.
  - In the plan phase of a `person` or `group` part: the tribe (`memberOfTribe`, both directions, at most 10 members), the parents read as the reverse of `parentOf`, and the passages of the node through `hasForm` and `occursIn` (at most 3 forms, verses ranked by the forms that reach them, then Bible order); for a `place` part the passages route only; at most 10 route queries per literal part, at most 2 facts per route per part, ranked before the part's topic facts; every chunk with its route text.
  - Tests first: on an invented index each route runs only for its kinds, stops at its caps and fills only its part's share; a literal share holds when a theme has more candidates; the fallback plan runs no route; no route adds a request; the trace holds counts and ids only.
  - Done when: the tests pass and the offline replay of the 13 questions loses no must-reach item.

- [ ] **TASK-174** (WI-040; `AC-FR027-19`, `AC-FR027-25`) The sub-topic route and the `TBox` route hints (design sections 5.1 and 9). Depends on TASK-168 and TASK-173.
  - The sub-topics read as the reverse of `parentTopic` (`claims_to_node`) for the topic seeds of a `topic` or `event` part and of every underlying theme, at most 2 queries per part: the sub-topics whose labels share a token with the part's items become candidate seeds inside the part's seed cap, the others go to the related topics, which also show the parents and the tribe of a person seed; a `TBox` hit of the part's own `semantic_search` on a property or class of a route turns that route on for the part (a fixed table in code), and is never evidence and never sent. `describe_node` is not changed.
  - Tests first: invented topics with a parent claim; the sub-topic appears as a seed or a related topic, never past the caps; a theme's sub-topic never takes a literal slot; an invented `TBox` hit turns on its route and is in no request.
  - Done when: the tests pass and the offline replay of the 13 questions loses no must-reach item.

- [ ] **TASK-175** (WI-040; `AC-FR027-25`) The location route with the geocoding and the place matches (design sections 3.5 and 5.1). Depends on TASK-172 (and so waits for the acceptance of the `adr-037` amendment) and TASK-173.
  - For a `place` part: the coordinates of the TIPNR location (`hasLocation`), else the geocoded locations whose TIPNR tag equals the place's, with their confidence, else the coordinates of the geocoded place its `PlaceMatch` claims name, marked "matched by the same name only"; at most 3 queries and 2 facts per part. The `PlaceMatch` claims come only from the locally built `place-match` source (decision 19): the maintainer runs `uv run python -m bible_ontology.run_all --only place-match` on the local machine, then a command that writes `build/place-match.triples.json` (the size estimate), then the index rebuild; no DeepSeek call, no network, nothing uploaded; `place-match-ai` is never read by the agent.
  - Tests first: invented places with each of the three cases and one with none; the order of the steps; with 0 `PlaceMatch` claims the step is skipped and the trace says so; the facts carry the source.
  - Done when: the tests pass, the offline replay of the 13 questions loses no must-reach item, and the number of `PlaceMatch` claims in the local index is reported.

- [ ] **TASK-176** (WI-040; `AC-FR027-18`, `AC-FR027-25`) The TVTMS alignment fact and note (design sections 5.1 and 8). Depends on TASK-168 and TASK-173.
  - For a reference of the question (a `passage` part), the `alignsTo` claims of the passages it covers as one fact "numbered X in other Bibles", at most 2 queries per part; after the answer, the same for each cited verse run as a note of the code-built evidence section, at most 10 queries per question, never sent to the model.
  - Tests first: invented alignment claims; the fact for the reference; the note in the evidence section and in no request; the caps.
  - Done when: the tests pass and the offline replay of the 13 questions loses no must-reach item.

- [ ] **TASK-177** (WI-040; `AC-FR027-25`) The description hits as seeds (design sections 3.5 and 5.1). Depends on TASK-172 (and so waits for the acceptance of the `adr-037` amendment) and TASK-173.
  - A `semantic_search` hit of class `AiDescription` in a literal part's own calls becomes a seed of the node it describes (the query of TASK-172), which then runs the routes of its kind, at most 2 per part; the description text is never read, kept or sent (decision 18).
  - Tests first: an invented description hit seeds its node; the node's routes run inside the part's caps; no request and no trace holds description text.
  - Done when: the tests pass and the offline replay of the 13 questions loses no must-reach item.
