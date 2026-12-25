# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-038 are complete and recorded there; their task text stays in the git history.

## WI-040 — Church answering pipeline: split the question, gather per sub-question, structured answer

- [ ] **WI-040** (parent FR-027; outline with a task list, not developed; design `docs/design/grag-church.md`; `adr-039` amendment of 2026-12-25; depends on WI-038)

WI-039 (the unread-citation rule, the fact cap of question 4 and the question 8 gather) was folded into WI-040 by the owner on 2026-12-25; its items are TASK-160, TASK-165 and TASK-166. Acceptance criteria are written in TASK-161 before any code task (the WI-039 outline had none). Shared rules: one pull request per task with at least two review rounds (`adr-031`, `adr-033`); test-first with pytest on invented data (a small invented index and CSV, fake retriever, fake chat transports), no network, no real model, no key, no real Bible text; no question, theme or item of `validation/` is copied into the repository; every number of the design is a proposal; any real run needs the owner's new explicit approval. No task depends on a later one.

- [x] **TASK-159** (WI-040) Read-only subgraph audit (`docs/design/grag-church.md` section 3). No dependency.
  - Read the code of the eight `adr-038` tools and of `thinking_gather`, and count on the local index opened with `mode=ro`, printing counts, predicates and references only: for every subgraph and source (TIPNR persons, places, groups, forms, family edges and tribes; Nave's topics; OpenBible search topics, cross-references and geocoding; `NameMatch`; `PlaceMatch`; TVTMS `AlignmentClaim`; the retriever classes) which tool or gather step reaches it, and which question kinds and theme kinds it serves; whether the topic subgraphs hold labels for theme kinds such as sin, judgment, repentance and obedience (label counts only).
  - Done when: section 3 of the design holds the verified table, the list of unreached subgraphs with a proposal for each, and a "not verified" list; no code changes; nothing guessed.

- [x] **TASK-160** (WI-040; folded from WI-039) Read-only offline diagnosis of the gather miss of question 8 (MAT 26:14-15, JHN 12:6). Depends on TASK-159.
  - Replay the gather on the local data with the network blocked and no DeepSeek call (`gather_replay`, with and without the saved understanding file), and trace which routes come near the two passages (text hits, bridge counts, seeds, topics and cross-references), printing references, ids, scores and counts only; no question text.
  - Done when: a diagnosis subsection in `docs/design/grag-church.md` names the cause, verified, and a proposed route (or states that no route was found); no code changes.

- [ ] **TASK-161** (WI-040) Design confirmation and acceptance criteria. Depends on TASK-159 and TASK-160.
  - The owner answers the open decisions of `docs/design/grag-church.md` section 17 (at least 1 to 8); the design is updated with the answers and the audit; the acceptance criteria of WI-040 are added to `FR-027` in `.sdd/SPEC.md`, including the amendment or replacement of `AC-FR027-08` and `AC-FR027-11`; the format of the owner's theme file in `validation/` is agreed; the owner edits the `CLAUDE.md` sentence on what goes to DeepSeek.
  - Done when: no open decision blocks TASK-162 to TASK-170, the acceptance criteria are in the SPEC and the SDD validation passes.

- [ ] **TASK-162** (WI-040) The language name of the pipeline prompt and the remaining citation parser cases (design sections 10.2 and 10.3). Depends on TASK-161.
  - Tests first: the pipeline prompt says "Answer in Spanish" for the code `es` (today "Answer in es"); `1.º Juan 5:16` reads as `1JN 5:16`; `tengo 3 Juan 5:16` reads as `JHN 5:16` because `3JN` has one chapter; `compré 2 Juan 3 libros` reads as no reference; the WI-038 case `vimos 1 Juan 5:16` stays `1JN 5:16`; invented book names only.
  - Done when: the tests pass and no other reading changes on the existing parser tests.

- [ ] **TASK-163** (WI-040) The plan call (design section 4). Depends on TASK-161.
  - Replace the understanding call by the plan call with the schema, caps, validation and fallback of sections 4.3 to 4.5, and the model and thinking field the owner chose in TASK-161 (section 4.6); the request holds only the fixed prompt and the question; with thinking enabled the `reasoning_content` is dropped and never stored.
  - Tests first: every item and part rule (layers, kinds, reasons, caps, references, fence marks, no literal part); each fallback reason gives one literal part equal to the question and the code evidence; a part's `text` and `reason` never reach `lookup_name`, `search_text` or `semantic_search`; a `text` or `reason` with a line break, a control character, the fence marks, a reference or too many characters is rejected and its part dropped, and with no literal part left the fallback applies; the trace and run file hold counts, layers and kinds, never the prompt, the reply or the key.
  - Done when: the tests pass and `ask --agent thinking --no-understanding` gives the same evidence as before.

- [ ] **TASK-164** (WI-040) The gather per part: the plan phase (design section 5) and `gather_replay --plan`. Depends on TASK-163.
  - The WI-038 model phase becomes one plan phase per part after round 2, literal parts first, with the per-part budgets, the 40 verse and 12 fact slots, the literal guaranteed share, the routes `suggested by the model for L1` (or `T1` and so on), and the replay option reading validated plan files from outside the repository.
  - Tests first: with an `ok` plan the code verses, facts and routes equal those with no plan; the literal share holds when every theme has more candidates than its share; a verse reachable only from a theme's topic is in the evidence with its route; one part never spends another's budget; a part's `text` and `reason` never reach `lookup_name`, `search_text` or `semantic_search` (a fake store and Bible record every query); with no theme the literal parts take all 40 verses and 12 facts; each cap stops; two runs give the same evidence.
  - Before building the same-label seed of the design section 3.4 (question 8), measure it offline: `gather_replay` on all 13 questions, with and without the saved items, with and without the seed (a patched or flagged bridge step used only in the replay), comparing the evidence (verse, fact and seed counts, the seeds that gave way) and the must-reach coverage; counts, ids and references only, no question text. Build it only if no must-reach item is lost.
  - Done when: the tests pass and the offline replay of the 13 questions without a plan gives today's evidence.

- [ ] **TASK-165** (WI-040; folded from WI-039) The evidence filtering stage (design section 6), with the fact cap of question 4. Depends on TASK-164.
  - A pure function over the gather result and the plan: part tags, unrouted reverse-topic facts dropped first (or the owner's other choice of TASK-161), theme chunks dropped before literal and code chunks down to their quota, the `filter` trace row with counts, ids and references only.
  - Tests first: each drop rule and its order; a theme never pushes out a literal or code chunk; the trace holds no text.
  - Done when: the tests pass and the offline replay reports whether `TYPES#3` is in the facts of question 4.

- [ ] **TASK-166** (WI-040; folded from WI-039) Citation by evidence id and the genuine-violation rule (design section 10.1). Depends on TASK-161 and TASK-162.
  - Code maps `[V..]` and `[F..]` ids to references; an id not in the evidence fails; a `direct` point whose only support is an unread plain reference fails; other plain references outside the evidence are notes that do not fail; the evaluator applies the same rule.
  - Tests first: each case with scripted answers on invented evidence.
  - Done when: the tests pass and the existing `uncited` and unread-citation tests are updated to the new rule.

- [ ] **TASK-167** (WI-040) The structured thinking prompt and the answer rendering (design section 7). Depends on TASK-165 and TASK-166.
  - The part list and `serves:` headers in the user message; the section contract (premise correction, direct answer first, then one section per theme, the not-covered line, readings side by side, the missing section); the `COVERAGE` line parsed and removed; an uncited theme set to `not-found`.
  - Tests first: the prompt holds the contract and no verse text outside the fence; scripted replies with and without a valid coverage line; the order of the rendered sections; the readings block kept.
  - Done when: the tests pass and the request is still the one thinking call with no tools and no temperature.

- [ ] **TASK-168** (WI-040) The code-built evidence section and the related topics (design sections 8 and 9). Depends on TASK-167.
  - Tests first: the section is built from the ledger and the fact lines only, by part, cited ids first; verse text only in the console; at most 8 related topics in the order of section 9, cited nodes left out, the store queries counted.
  - Done when: the tests pass and the trace file and the run file hold the structure without verse text.

- [ ] **TASK-169** (WI-040) The clarification call, its fallback and the cost guard (design sections 11 and 12). Depends on TASK-168.
  - The call only on an empty gather (no thinking call) or a literal part marked `not-found`; the request of section 11.2; validation of section 11.3; the code-built fallback; `--no-clarify`; the console warning for three calls; the cost guard before every call.
  - Tests first: the trigger cases, at most three requests per question in every path, no verse text in the request, `focus` only from the given labels, each fallback reason, a scripted large request not sent, the key never shown.
  - Done when: the tests pass and the README documents the new flag if its command table lists the `ask` flags.

- [ ] **TASK-170** (WI-040) The evaluator extension and the offline measures (design sections 14 and 15). Depends on TASK-169.
  - The deep-theme report from the owner's theme file in `validation/` (theme recall, theme evidence coverage, literal safety, stated gaps) separate from the pass rule; the precision check of section 15.3 offline with hand-written plan files and with saved ones; the saved plan and clarification files in `--out`, outside the repository; the cost estimate of the three calls.
  - Tests first: an invented theme file and invented runs; the pass rule unchanged; no question or theme text in the repository.
  - Done when: the tests pass and the offline report of the 13 questions with hand-written plan files is given to the owner.

- [ ] **TASK-171** (WI-040) One owner-approved real run. Depends on TASK-170.
  - **Gate: do not start until the owner approves the run explicitly**, naming the plan option and how many plan calls per question it makes.
  - Done when: the run is reported (pass rule, deep-theme report, precision, calls and cost against the estimate), the results are recorded in the design and the CHANGELOG, and the owner decides on the default and on the follow-up questions proposal.
