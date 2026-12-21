# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-008 (FR-001 to FR-003) are complete and recorded there; their task text stays in the git history.

## WI-009 — SHACL shapes

- [ ] **Done** (checked only when every task below is checked)

The shapes mirror the ontology files. The plan is in [`docs/design/shacl-shape-plan.md`](../docs/design/shacl-shape-plan.md) and the tasks below follow it until the owner agrees it. Owner choices so far: closed shapes, SHACL-SPARQL for cross rules, Violation for structure and Warning for source gaps.

### TASK-029 — Amend the file layout for `topics.ttl`

- [x] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-028
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `adr-015`, which adds `topics.ttl` (and its shapes file) to the layout of `adr-009`, and obtain the owner's decision on it.

### TASK-030 — Test helper and `core` shapes

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-029
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write the pySHACL test helper, the `tests/fixtures/shapes/` folder and `ontology/shapes/core.ttl` for `Claim`, test first.

### TASK-031 — Provenance shapes

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-030
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `ontology/shapes/provenance.ttl` for `Source` and the provenance fields, test first.

### TASK-032 — Passage shapes

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-030
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `ontology/shapes/passage.ttl`: books, passages, the ordinal rule and alignment, test first.

### TASK-033 — Entity shapes

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-030
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `ontology/shapes/entities.ttl`, test first.

### TASK-034 — Topic shapes

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-030
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `ontology/shapes/topics.ttl`, test first.

### TASK-035 — Edge shapes

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-030
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `ontology/shapes/edges.ttl`: relations, `NameMatch` and the shortcut-has-claim rule, test first.

### TASK-036 — Check every term has a shape and close WI-009

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-031 to TASK-035
- **Acceptance criteria:** AC-FR004-01
- **Action:** Test that every class and property declared in `ontology/*.ttl` is covered by a shape; then check WI-009.
