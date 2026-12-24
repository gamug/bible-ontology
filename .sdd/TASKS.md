# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-024, WI-026, WI-027, WI-028, WI-029, WI-030, WI-031 and WI-032 are complete and recorded there; their task text stays in the git history.

WI-025 has no tasks yet; it uploads both datasets; WI-032 is complete (the owner's decision of 2026-12-23). The owner asked that its tests use a small invented sample dataset; how the tagged-release CI gets the real built files (it cannot build the graph or run the GPU) is still open and is asked when WI-025 is planned.
