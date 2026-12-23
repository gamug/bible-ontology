# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-021, WI-027, WI-028, WI-029 and WI-030 are complete and recorded there; their task text stays in the git history.

WI-023 to WI-026 have no tasks yet.

## WI-022 - AI-labelled TIPNR descriptions

- [ ] **Done** (checked only when every task below is checked)

This Work Item writes the AI-written TIPNR descriptions (`@Brief`, `@Short`, `@Article`, `@Briefest`) as `AiDescription` nodes in their own shard of the `tipnr` source (`adr-013`), and proves they can be removed without touching any arc. The ontology term, its shape and the parser already exist; the converter does not write them yet. Owner decision (2026-12-23, question tool): the shard kind is `description` (files `description-NNNN.ttl`); the model and date are the text the pinned TIPNR header states for `@Brief`, `@Short` and `@Article`, and `unknown` for `@Briefest` and anything the header does not state.

### TASK-109 - Write the TIPNR descriptions as their own shard

- [x] **Done**
- **Work Item:** WI-022
- **Depends on:** none
- **Acceptance criteria:** AC-FR017-01
- **Action:** Test first (fixture in `tests/tipnr_text.py`): extend the `tipnr` converter with a `description` kind. Each non-empty `@Brief`, `@Short`, `@Article` and `@Briefest` becomes one `AiDescription` node with `aiGenerated true`, `aiField`, `aiModel`, `generatedOn`, `descriptionText` and `describes` to the entity, with a stable node name. Read the model and date from the header of the pinned file, with `unknown` where it states none. Empty fields are reported with a reason. Remove the "planned for WI-022" line from the not-imported list and add a read, written and left out count. Update the `tipnr` `change_note` in `sources.toml` so it says the description shard is AI-written.

### TASK-110 - Prove the descriptions can be removed and close WI-022

- [ ] **Done**
- **Work Item:** WI-022
- **Depends on:** TASK-109
- **Acceptance criteria:** AC-FR017-01
- **Action:** Test first: with the description shard deleted every other shard is byte-identical and the rest of the graph passes every shape (checked on the real output as well as fixtures); no arc or shape refers to an `AiDescription` except `describes` from it; shape fixtures cover a description without model, without date and with `aiGenerated false`. Update `docs/design/ontology-terms.md`, run the real conversion, commit the report and move WI-022 to `CHANGELOG.md`. The release manifest stays with WI-023.
