# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-038 are complete and recorded there; their task text stays in the git history.

## WI-039 — Tune the unread-citation rule, the fact cap and the question 8 gather

- [ ] **WI-039** (parent FR-027; outline only, not developed; design `docs/design/grag-thinking.md` section 15.14.8; depends on WI-038)

Outline: relax the unread-citation rule as decided on 2026-12-25 (section 15.14.8), reshape the fact cap for question 4, and diagnose the gather miss of question 8 offline. Acceptance criteria, tasks and approvals are for the Manager and the owner to write before any development.
