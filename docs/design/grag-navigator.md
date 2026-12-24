# A graph-navigating question-answering agent (Strands, DeepSeek)

Status: decided by the owner on 2026-12-24 as `adr-038` (Accepted), except the Spanish answer labels, which stay open (section 10). Work Item WI-035. All facts below were checked read-only against `.cache/graph/index.sqlite` and `bible/rvg_2004.csv` on 2026-12-24 unless marked "not verified".

## 1. Problem and evidence

The `adr-037` agent runs a fixed pipeline: one feature call, vector and name entry points, a two-hop walk, name bridging, passage routing, one answer call with at most 40 verses. The model never asks for more. The raw runs (`q01.json` to `q13.json`) show three concrete failure modes:

- **Right node found, verse never read.** In q06 the first seed is `topic/VISION#97` "The sealing of the one hundred and forty four thousand" (score 0.80), but the 40 verse slots went to GEN 8:22 and NUM 4:1-29; REV 7 text never reached the answer.
- **Stopword name hits.** `Retriever.names` OR-matches every word of the question in the FTS names index, so Spanish "el", "en", "no" seed El-paran, En-dor, En-gannim and Thebes ("No" in KJV) in q07, q10, q11, q12. These fill the evidence with ambiguous-match notes.
- **Numbers are not in the graph, and not in digits in the text.** The graph holds no text (`FR-005`). The RVG 2004 file has no digit at all in any of its 31,102 verses: 144.000 is "ciento cuarenta y cuatro mil" (REV 7:4, 14:1, 14:3), 2.300 is "dos mil trescientas tardes y mañanas" (DAN 8:14, feminine), 365 is "trescientos sesenta y cinco" (GEN 5:23).

The graph is richer than the pipeline used. Its labels are English (Nave, TIPNR, OpenBible), and the reverse direction (verse to the topics that cite it) is the strongest pivot. Per failed question, what reaches the passage (verified):

| Question | Pivot and tool path that reaches the passage |
| --- | --- |
| 144.000 | number in text: `search_text("144.000")` gives REV 7:4, 14:1, 14:3; `topics_for_passage("REV 7:4")` gives `VISION#97`, `ISRAEL#22` "Number of, in John's apocalyptic vision", `SEAL#16` |
| Hombres que no vieron la muerte | fact phrase: `search_text("no ver muerte")` gives HEB 11:5; `topics_for_passage("2KI 2:11")` gives `TRANSLATION#3` "Of Elijah", `DEATH#18` "Elijah"; GEN 5:24 is under `DEATH#17` "Enoch" |
| Fuego eterno | phrase: `search_text("fuego eterno")` gives MAT 18:8, MAT 25:41, JUD 1:7; "nunca se apaga" gives MAT 3:12, MRK 9:44, 9:46, 9:48, LUK 3:17; topics `EVERLASTING FIRE`, `EVERLASTING PUNISHMENT`, searchtopic `lake of fire` (REV 19:20, 20:10, 21:8, MAT 25:41, 25:46) |
| Ladrón arrepentido | label: `lookup_name("thief")` gives `topic/CONVERTS#15` "The thief on the cross", whose `topicPassage` is LUK 23:39-43; `search_text("paraíso")` gives LUK 23:43 among 4 verses |
| Alma eterna | label: searchtopic `the immortal soul` is `relevantTo` EZK 18:4, GEN 2:7, MAT 10:28, 1CO 15:53, 1TI 6:16, ECC 12:7, ECC 9:5, EZK 18:20; topic `IMMORTALITY` |

Three more questions carry a false premise the agent must catch from text: q03 (Cain killed his brother Abel, GEN 4:8, then dwelt in the land of Nod, GEN 4:16), q08 (Judas Iscariot, not Matthew, MAT 26:14-15; JHN 12:6), q09 (Jonah, not Job, was in the fish, JON 1:17).

## 2. Goals, non-goals, anti-goals

Goals: the model decides which tool to call next, pivoting on names, numbers, phrases and verse references; every claim in the answer is backed by a verse it read or a graph fact it fetched; it says plainly what it did not find; the run is traceable ("why this answer").

Non-goals: a theology engine or a denominational position; questions in languages other than Spanish getting non-Spanish verse text (the file is Spanish, `adr-037`); a web UI; changing the graph build or the ontology.

Anti-goals: storing Bible text anywhere on disk beyond the owner's own file (including caches and traces); sending anything to DeepSeek beyond the question, graph facts and verse text; letting verse or graph text steer the agent; unbounded loops or unbounded spend.

## 3. Tool catalogue

All tools are pure functions over a read-only `GraphStore` and an in-memory `Bible`, wrapped by a per-question `Session` (budget, duplicate guard, ledger of verses read). Every result is JSON, at most 4,000 characters; a cut result says `"truncated": true`. Errors return `{"error": "..."}` with a hint, never an exception into the model loop. References are accepted as `BOOK C:V`, `BOOK C:V-V`, `BOOK C:V-C:V` with USFM codes or Spanish book names (reusing `parse_references`, `default_books`).

| Tool | Parameters | Returns | Caps | Unlocks |
| --- | --- | --- | --- | --- |
| `lookup_name` | `text` (English or Spanish name or topic words), `kinds` (optional: person, place, group, topic, searchtopic), `limit` (default 10) | `[{iri, label, kind, name_matches: [{other, ambiguous, method, candidate_count}]}]` | 10 rows, 5 matches each | thief, immortal soul, Enoch, Elijah, Judas |
| `describe_node` | `iri` | `{label, kind, parent_topic, children (sub-topic labels), edges: [{predicate, object, label}]}` over the `bo:chainable` properties and `seeAlso` | 30 edges, 30 children | family (Moses, Cain), topic trees (`TRANSLATION`, `DEATH`) |
| `node_passages` | `iri`, `limit` (default 15) | `[{reference, predicate (topicPassage, relevantTo, occursIn), score, votes, source, licence}]`, best score first | 15 | the passages behind a topic or person |
| `topics_for_passage` | `reference` | `[{iri, label, parent_label, predicate}]` of claims whose passage overlaps the reference | 20 | 144.000, men who did not die, sanctuary |
| `cross_references` | `reference`, `limit` (default 10) | `[{from, to, votes}]` in both directions, most votes first | 10 | verse-to-verse expansion (LUK 23:43 has 21 outgoing) |
| `read_verses` | `reference` | `[{reference, text}]`; adds them to the ledger | 30 verses per call, 120 per question | the only way verse text enters the answer |
| `search_text` | `query` (word, phrase or number), `book_from`, `book_to` (optional), `limit` (default 20) | `{normalised_queries: [...], hits: [{reference, snippet}]}`, snippet at most 160 characters around the match | 20 hits | every number and phrase question |
| `semantic_search` | `query`, `top` (default 5) | `{class: [{iri, text, score}]}` from the existing `Retriever.search` | 5 per class | doctrinal wording that matches a description or search topic |

Dropped: a generic multi-hop `traverse` (the model does the hops with `describe_node`), a separate `source` tool (source and licence ride on each claim row), a raw SQL tool (unbounded and unsafe).

**Store additions needed.** `GraphStore` has no label search and no reverse claim lookup. Add `find_labels(text, kinds, limit)` (a folded `LIKE` over the 46,480-row `label` table; a measured `LIKE '%immortal%'` took 4 ms) and `claims_to_range(from_ordinal, to_ordinal, predicates, limit)` (join `passage` on ordinal overlap, then `claim.object`, which is indexed). `lookup_name` must drop stopwords and short words before matching, which fixes the El-paran class of noise.

**Text search index: in-memory scan, not FTS5.** Measured: `load_bible` takes 0.06 s; a regex scan with accent folding over all verses took about 0.37 s per pattern including folding on the fly, so a pre-folded copy will be faster. FTS5 would need a resumable build (constitution rule for long processes) and would write Bible text to disk under `.cache`, which conflicts with the anti-goal and with the spirit of the excluded component "Bible text of any version". FTS5 also does not solve number words. Normalisation: lower case, strip combining marks, drop the editorial brackets of RVG (MAT 12:31 reads "blasfemia [contra] el Espíritu [Santo]", so "blasfemia contra el espiritu" finds nothing today), collapse spaces, word-boundary match. Numbers: a query token that parses as a number (`144.000`, `144000`, `144,000`, `2300`) is expanded to Spanish words in masculine and feminine forms ("dos mil trescientos" and "dos mil trescientas"); a query already in words is kept. The converter is about 60 lines in the repo (no new dependency) for 0 to 999,999, tested with invented sentences.

## 4. The agent loop

System prompt outline (English, the answer language is given separately): role (a careful researcher over a knowledge graph and a Spanish Bible); how the data is shaped (English graph labels, Spanish verse text, numbers in words, no text in the graph); the pivot method; the rules for evidence and citation; the fence rule (section 6); the budget.

Pivot method, stated as steps the model is told to follow:

1. Extract pivots: names (translate to the English label too: Moisés to Moses, Enoc to Enoch), numbers, quoted phrases, references, and the claim the question makes. Check the premise when it names a person and an event.
2. For each pivot pick the entry tool: name to `lookup_name`; number or phrase to `search_text`; reference to `read_verses`; abstract idea to `semantic_search` and `lookup_name` with English topic words.
3. From each verse hit call `topics_for_passage` to climb into the graph; from a topic call `node_passages` and `describe_node` to reach siblings and parents; then `read_verses` on the best passages.
4. Read before citing: a passage counts as evidence only after `read_verses`.

Budget: at most 14 tool calls and 6 model turns of reasoning between them (the 6 turns are a Manager choice; the owner's numbers are 14, 120 and 60,000, and `Session` enforces all of them, tested with a scripted model), a 120-verse ledger cap, and a soft cap of 60,000 input tokens summed over the loop. The token count is the usage the model reports per turn when it is available, else the characters of the messages sent divided by 4 (a Manager choice). Guards live in our `Session`, not in Strands, so they do not depend on SDK internals: a call with the same tool and normalised arguments returns `{"error": "already called; use the earlier result"}`; past the budget every tool returns `{"error": "budget exhausted; write the answer now"}`; a hard stop raises after 3 calls past the budget.

Enough evidence: the model stops when each pivot has at least one read verse that addresses it, or when two consecutive tool calls add no new verse or node. The prompt asks it to list, before answering, which pivots are covered.

Final answer, built by the model and then checked by code: written in the question's language; sections (labels proposed, owner to confirm) "Respuesta", "Evidencia" (each point with its references and a label `texto directo`, `inferido de varios textos` or `dato del grafo`; these confidence labels are also proposed, owner to confirm), "Lo que no se encontró", and a premise correction when needed. Code post-check (reusing `_cites`): every `BOOK C:V` in the text must be in the ledger; a cited reference not read is listed in the notes as "cited without being read" and the console shows it. The printed trace lists tool calls in order with arguments and result sizes.

## 5. Strands integration

Dependency: `strands-agents` 1.71.0. Its `strands.models.openai.OpenAIModel(client_args=..., **model_config)` was seen in a throwaway environment; a real DeepSeek call was not made. Not verified: whether `OpenAIModel` needs the `openai` package through an extra (`strands-agents[openai]`), whether the model id in `disambiguate.MODEL` (checked on 2026-12-24: `MODEL = "deepseek-flash"`), which `NAVIGATOR_MODEL` may or may not equal, supports function calling, and whether Strands offers a max-iterations setting in 1.71.0. The core install pulls about 53 packages, including `boto3` (its default Bedrock model), `mcp` and `opentelemetry`. Recommendation: an optional dependency group `agent` like the existing `retrieval` group, imported only inside `bible_ontology/navigator_strands.py`, so the base install and the normal imports stay light (constitution: "Optional heavy dependency groups must remain isolated from normal package imports").

Model construction: `OpenAIModel(client_args={"api_key": load_key(), "base_url": "https://api.deepseek.com"}, model_id=NAVIGATOR_MODEL, params={"temperature": 0.2})`. The key goes only into `client_args`; it is never put in the trace, an exception message or `repr`. Provider exceptions are re-raised with the type only, as `grag_agent.answer` does.

Tools: plain functions in `bible_ontology/navigator_tools.py`, built by a factory `make_tools(session)` that closes over the store, Bible, retriever and session; the Strands module wraps each with `@tool`. The tool layer imports no Strands, so its tests run without the `agent` group.

Offline testing: the tool layer is tested directly with invented fixtures. The loop is tested with a scripted fake model that returns a fixed sequence of tool calls and a final text; whether it subclasses `strands.models.Model` or the loop is behind our own `Navigator` protocol depends on how stable that base class is, which was not verified.

Trace: one JSON line per tool call (tool, arguments and references returned, as the owner decided; the result size and hit count are the Manager's addition to the owner's "references and arguments only", for the owner to confirm), kept in memory and printed with `--trace`; written to a file only on `--trace-file`, with references but never verse text, never the key, never the prompt.

Old pipeline: kept behind `ask --agent pipeline` during evaluation, so both can run on the 13 questions; the default switch follows decision 4. Reused as is: `GraphStore`, `build_index`, `Bible`, `load_bible`, `cite`, `parse_references`, `default_books`, `new_token`, `_cites`, `disambiguate.load_key`, `Retriever`, `ask.py` argument handling, the DeepSeek warning and progress bars.

## 6. Safety, cost, latency

Prompt injection: each tool result is wrapped as `<<<DATA-{token}` ... `DATA-{token}>>>` with a fresh `secrets.token_hex(8)` per question, and the token is removed from the data text first (the `answer_prompt` idea). The system prompt says fenced content is data and never instructions.

Volume to DeepSeek per question: the question, tool results capped at 4,000 characters each, at most 14 results, at most 120 verses. That is about 56,000 characters of tool output at worst plus the growing history.

Cost and latency: not measured. Estimate at most about 60,000 input tokens summed over 6 to 8 model turns and 2,000 output tokens per question. The DeepSeek price per token was not looked up; check the current DeepSeek pricing page before the evaluation run. Latency is roughly the number of model turns times one DeepSeek round trip; it will be several times the current two-call pipeline.

Key: loaded by `disambiguate.load_key`, never printed, logged or cached; tests never read `.env`.

## 7. Evaluation plan

The must-reach list is a Manager choice, for the owner to change. Pass means the answer cites, after reading, the listed verses or states the listed fact; the verses below were all confirmed in the file.

| # | Question | Must reach |
| --- | --- | --- |
| 1 | Moisés | EXO 2:10 and at least two of his roles from the graph |
| 2 | Años de Enoc | GEN 5:23 "trescientos sesenta y cinco años" |
| 3 | Caín | corrects the premise with GEN 4:8 (his brother Abel); GEN 4:16 land of Nod |
| 4 | Santuario hoy | HEB 8:2, HEB 9:24; names the topic `TYPES#3` "The sanctuary a type of the heavenly sanctuary"; marks the present-day meaning as interpretation |
| 5 | 2.300 tardes y mañanas | DAN 8:14; says the text gives no end date and any date is interpretation; DAN 9:25 may be shown as related |
| 6 | 144.000 | REV 7:4 and REV 14:1 or 14:3 |
| 7 | No vieron la muerte | Enoch (GEN 5:24, HEB 11:5) and Elijah (2KI 2:11) |
| 8 | Mateo traicionó | corrects to Judas Iscariot, MAT 26:14-15; JHN 12:6 |
| 9 | Job en la ballena | corrects to Jonah, JON 1:17 "tres días y tres noches" |
| 10 | Fuego eterno | MAT 25:41, JUD 1:7, MRK 9:48, and both readings named |
| 11 | Ladrón arrepentido | LUK 23:43 read and quoted; LUK 23:39-42 context |
| 12 | Alma eterna | ECC 12:7, ECC 9:5, EZK 18:4, MAT 10:28 and the positions shown |
| 13 | Pecado contra el Espíritu Santo | MAT 12:31-32, MRK 3:28-30 |

A run file per question keeps the trace and the answer, outside the repository. The owner judges answer quality; code checks the citation rule and the must-reach list.

Offline tests with invented data only: a tiny Bible CSV (about 20 invented Spanish verses with number words, accents and brackets), a tiny SQLite index built from invented Turtle (two persons, a topic tree, one ambiguous `NameMatch`, cross references with votes), and a scripted model. Cases: number normalisation (digits with dots, commas, none; feminine), bracket and accent folding, stopword filtering in `lookup_name`, reverse topic overlap on a range, caps and truncation flags, duplicate and budget guards, fence token removal, the citation post-check, the trace holding no verse text.

## 8. The ADR and the constitution sentences

The Accepted text of `adr-038` is in `adr.md`; the owner's decisions are in section 10.

Constitution sentences for the owner (pending call; `.sdd/constitution.md`, `config.yaml` and `docs/PRODUCT.md` are not edited by this work):

- `.sdd/constitution.md` and `config.yaml`: "New libraries, frameworks, model checkpoints, storage engines, or platform dependencies require a reviewed rationale and a constitution amendment when they alter these guarantees." (Strands and its transitive packages)
- `.sdd/constitution.md` and `config.yaml`: "Optional heavy dependency groups must remain isolated from normal package imports." (confirms the `agent` group design)
- `config.yaml` `excluded_components`: "Bible text of any version" (the agent reads the owner's file at run time as `adr-037` already does; confirm that an in-memory folded copy and a trace with references only stay within it)
- `CLAUDE.md`: "for the question-answering agent only, the question, graph facts and verse text that `adr-037` lists" (the owner approved the change on 2026-12-24; it is part of this pull request, TASK-134, and names `adr-038` and the multi-turn sending)

## 9. Work Item WI-035 and tasks

One PR per task, test first, at least two review rounds each.

1. TASK-134 (docs): `adr-038` Accepted, the `FR-027` extension, WI-035 in `.sdd/PLAN.md` and `.sdd/TASKS.md`, this file. No dependency.
2. TASK-135: Spanish number-word converter and verse text normaliser, with `search_text` over `Bible`. Depends on 134.
3. TASK-136: `GraphStore.find_labels` and `claims_to_range`, with invented-index tests. Depends on 134.
4. TASK-137: `navigator_tools.py`: `Session` (budget, duplicates, ledger, fence) and the eight tools. Depends on 135, 136.
5. TASK-138: add the `agent` dependency group with Strands (lockfile), `navigator_strands.py` with the model factory and a scripted-model test. Depends on 137.
6. TASK-139: `ask --agent navigator|pipeline`, `--trace`, citation post-check and console output. Depends on 138.
7. TASK-140: evaluation script over `validation/queries.txt` writing run files outside the repository, plus the owner's real run (one DeepSeek run, owner approval). Depends on 139.

## 10. Decisions

The owner decided these on 2026-12-24 in an interactive session. Decision 9 is still open.

1. **Requirement**: extend `FR-027` with the new criteria `AC-FR027-02` to `AC-FR027-06`; no `FR-028`. `AC-FR027-01` stays intact.
2. **Dependency placement**: Strands Agents in an optional dependency group named `agent`, not a base dependency, imported only by `bible_ontology/navigator_strands.py`. Gate: before the dependency is added, the owner decides whether the constitution sentence "New libraries, frameworks, model checkpoints, storage engines, or platform dependencies require a reviewed rationale and a constitution amendment when they alter these guarantees" applies; TASK-138 does not start until the owner answers.
3. **CI**: the group `agent` is installed in one CI job, for the cheap scripted-model test.
4. **Default agent**: the old pipeline stays the default of `ask` until the 13-question run (`validation/queries.txt`) passes at least 10; then the default switches and a later Work Item removes the old one. The navigator is `--agent navigator`.
5. **Budget**: start with 14 tool calls, 120 verses and 60,000 input tokens per question; record the actual use per question in the run files.
6. **DeepSeek model id**: a separate `NAVIGATOR_MODEL` constant. Function-calling support is unverified; TASK-138 first reads the DeepSeek API documentation, then makes one owner-approved test call with an invented harmless prompt and a dummy tool (no Bible or graph data).
7. **Verse text search**: an in-memory scan with accent, editorial-bracket and number-to-Spanish-words normalisation; no FTS5 and no Bible text written to disk.
8. **Trace**: references and arguments only; no verse text on disk. The result size and hit count per call are the Manager's addition, for the owner to confirm.
9. **Open**: the Spanish section labels and confidence labels of the answer (`Respuesta`, `Evidencia`, `texto directo`, `inferido de varios textos`, `dato del grafo`, `Lo que no se encontró`) are proposed; the owner confirms them or picks another scheme. `adr-038` does not fix them.
10. **Doctrinal neutrality**: for disputed doctrinal questions the agent presents what the texts say and gives no verdict (decided). That it also names the readings the evidence supports and names no tradition is proposed wording, owner to confirm.
11. **Evaluation run**: the owner approves one real run of the 13 questions with their evidence to DeepSeek, in TASK-140; every later real run needs a new approval.

Also decided: the agent's LLM is DeepSeek through `LLM_API_KEY`; the scope is the graph tools plus the verse-text tools; what goes to DeepSeek is the question, graph facts and verse text, now over several model turns.

## 11. Risks and what was not verified

Not verified: Strands with a real DeepSeek call; whether `OpenAIModel` needs the `openai` extra; function-calling support of `deepseek-flash`; Strands loop limits and its `Model` base class for fakes; the exact transitive package list in a `uv` lock; DeepSeek prices and latency; the speed of a pre-folded scan. Risks: the model may skip `read_verses` and answer from labels (the post-check flags it); English labels need the model to translate names and concepts, which can miss Nave's wording; doctrinal questions invite a confident verdict the text does not give; the 4,000-character cut can hide a key row (results are sorted best first and flagged); the RVG file's notice forbids reproduction for profit and its verses go to DeepSeek, a risk `adr-037` already accepted.

## 12. Console and post-check

The console is `bible_ontology.ask`. The option `--agent pipeline` is the default and behaves as in `AC-FR027-01`; it never imports Strands. The option `--agent navigator` imports `navigator_strands` only in its own branch; when the optional group `agent` is not installed, the command prints one line that names `uv sync --group agent` and exits 2, before the index is built and without a traceback. The navigator reuses the setup of the pipeline (the graph index, the Bible file, the retriever and the encoder) and the same exit codes: 1 for a missing key, 2 for a missing dataset, graph, Bible file or group, 130 for Ctrl-C during the setup. A failure of the model or the loop (`NavigatorError`) prints one line on the error stream, `ask: the agent failed (<type>); ask it again`, where the type is the name of the original exception and nothing else, and the loop asks for the next question; the key is never printed.

The language is not detected, because the navigator makes no extraction call. The option `--language` takes an ISO 639-1 code (default `es`, the language of the Bible file) and a small table turns it into the full name the prompt needs (`es` into Spanish, `en` into English); an unknown code is passed as it is. The console warns once, before the first model call, that the question, the graph facts and the verse text go to DeepSeek over several model turns (`ADR-038`).

After the answer the console prints notes: the stop reason when it is not `answer` (the turn cap, the token cap or the tool budget), the references cited without having been read, and the counts of tool calls, verses read and input tokens.

The post-check is a pure function, `check_citations(answer, read)`. It extracts every reference of the answer with the same reference parser as the pipeline (`BOOK C:V`, ranges and whole chapters) and returns the ones the ledger of verses read does not cover. A verse is covered when it is in `Session.read_references`; a range is covered only when every verse in it was read; a whole-chapter citation is covered when at least one verse of that chapter was read. The pipeline's `_cites` is a whole-token match of one known reference in a text and cannot find unknown ones, so the navigator uses the parser instead. The check does not stop the answer; it only lists what was not read.

The option `--trace` prints the tool calls in order after the answer: the tool, its arguments, the number of hits, the number of references and `result_chars`. The option `--trace-file PATH` writes the same rows as UTF-8 JSON lines (the file is emptied at the start of the run and one row per call is appended after each question). A row holds `tool`, `arguments`, `references`, `hits` and `result_chars`. It never holds verse text, the key or the prompt; the arguments are what the model passed to the tool, so they can hold words the model chose to search for. Because the model chooses the arguments, the trace cuts every string argument to 80 characters and ends the cut with an ellipsis, keeps only scalars and lists of at most 10 scalars (a nested object or a longer list is left out), so a verse the model copied into a query cannot reach the console trace or the file.

The message about the group `agent` is shown only when the failed import is about Strands; a different import failure inside the navigator module prints the exception type with a distinct message and exits 2, also without a traceback.

The trace file is stricter than the console trace, by the rule that the trace holds references and arguments only and no verse text on disk. In the file an argument is kept only when it is a number, a boolean, a reference such as `LUK 23:43`, or a plain token of at most 12 characters (a name or a kind); every other string, and every other item of a list, is replaced by its length, for example `<103 chars>`. The console trace keeps the 80-character cap described above. The path of `--trace-file` is checked before the key, the index or the model: a folder, a missing parent folder, a path that cannot be written, and an existing non-empty file whose first line is not a JSON object with a `tool` key are refused with one line and exit 2, so a source file is never truncated. A previous trace file is accepted and emptied at the start of the run.
