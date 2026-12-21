# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-008 (FR-001 to FR-003) are complete and recorded there; their task text stays in the git history.

## WI-009 — SHACL shapes

- [ ] **Done** (checked only when every task below is checked)

The shapes mirror the ontology files, so the file layout is settled first. The remaining tasks of this Work Item are decomposed when the owner agrees the shape plan.

### TASK-029 — Amend the file layout for `topics.ttl`

- [x] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-028
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `adr-015`, which adds `topics.ttl` (and its shapes file) to the layout of `adr-009`, and obtain the owner's decision on it.
