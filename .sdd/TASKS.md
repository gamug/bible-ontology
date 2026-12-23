# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-020 (FR-001 to FR-015) are complete and recorded there; their task text stays in the git history.

WI-027 is in progress. WI-021 to WI-026 have no tasks yet.

## WI-027 — AI-suggested name-match disambiguation

- [ ] **Done** (checked only when every task below is checked)

This Work Item adds labelled DeepSeek suggestions for the 599 ambiguous Nave's headings (FR-022). The deterministic claims stay as they are.

Calls agreed with the tasks (the owner decided them on 2026-12-22; all are in `adr-028`):

- DeepSeek is used and its key is `LLM_API_KEY` in the local `.env`; `CLAUDE.md` now allows reading `.env` for it.
- What is sent per heading: the heading, the first lines of its Nave's entry without verse references, and each candidate's TIPNR tag, kind and short description.
- Each pick is a separate claim marked AI-suggested with model, date and reason; no identity is asserted.

### TASK-093 — Record `adr-028`, the requirement and the task list

- [x] **Done**
- **Work Item:** WI-027
- **Depends on:** TASK-092
- **Acceptance criteria:** AC-FR022-01
- **Action:** Add `adr-028` to `adr.md` (Accepted by the owner on 2026-12-22), FR-022 and WI-027 to `SPEC.md` and `PLAN.md`, `LLM_API_KEY` to `.env.example`, the `.env` allowance to `CLAUDE.md`, and these tasks to this file.

### TASK-094 — The suggestion claim and its shape

- [x] **Done**
- **Work Item:** WI-027
- **Depends on:** TASK-093
- **Acceptance criteria:** AC-FR022-01
- **Action:** Test first with invented fixtures (added to `fixture_cases.py`): a `NameMatch` claim with method `ai-suggested` passes only with `aiGenerated true`, a model, a date and a reason, and fails without any of them; the AI fields are refused on a match of any other method; the deterministic claims still pass unchanged. That a pick is one of the heading's candidates is checked by the answer parser (TASK-095), because a shape sees one shard and the candidates are in another. Then add the term and the shape to the ontology and shapes files.

### TASK-095 — The question and the answer

- [x] **Done**
- **Work Item:** WI-027
- **Depends on:** TASK-094
- **Acceptance criteria:** AC-FR022-01
- **Action:** Add `src/bible_ontology/disambiguate.py` with pure functions, test first with invented headings: the question holds the heading, the first lines of the Nave's entry with no verse reference, and each candidate's opaque id (c1, c2, never the TIPNR tag, which carries a verse reference), kind and descriptions; the answer parser accepts `{"picks": [...], "reason": ...}`, accepts an empty list, rejects a pick that is not a candidate, and rejects a reason over 300 characters and text that is not that JSON, each with a reason.

### TASK-096 — The resumable run

- [x] **Done**
- **Work Item:** WI-027
- **Depends on:** TASK-095
- **Acceptance criteria:** AC-FR022-01
- **Action:** Add the command `python -m bible_ontology.disambiguate [--limit N] [--dry-run] [--model NAME]`, test first with a fake transport and no network: it loads `LLM_API_KEY` from the environment or `.env` and never prints, logs or saves it (a test greps the output, the cache and the errors for the value); it saves one answer per heading, skips saved ones on a rerun, shows a bar, retries a failed call a few times and then stops with the heading named; `--dry-run` sends nothing; `--limit` stops after N headings.

### TASK-097 — Write the suggestions and the report

- [x] **Done**
- **Work Item:** WI-027
- **Depends on:** TASK-096
- **Acceptance criteria:** AC-FR022-01
- **Action:** Test first: the saved answers become `ai-suggested` claims in their own shard with a Source node that says AI-written, the model and the date, the deterministic shard is byte-identical before and after, and the shard passes every shapes file; a report lists the headings with no pick and the rejected picks with their reasons, and the counts reconcile (`adr-025`).

### TASK-098 — The real run and close

- [ ] **Done**
- **Work Item:** WI-027
- **Depends on:** TASK-097
- **Acceptance criteria:** AC-FR022-01
- **Action:** I run `--limit 20` and then the full run on the 599 headings, then `python -m bible_ontology.convert name-match-ai` (it is not in `run_all`, because it needs the saved answers) (the script loads the key, and I never print it; the owner allowed this on 2026-12-22); I check the shard against the shapes, commit the report, record the counts and the cost in `.sdd/CHANGELOG.md`, remove this section and close the Work Item. Nothing is uploaded to Hugging Face.
