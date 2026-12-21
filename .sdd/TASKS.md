# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is the template value and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. This register is immutable, so progress is not tracked before TASK-010: TASK-010 carries it into `.sdd/TASKS.md`, checks TASK-001 through TASK-009 and the Work Items they complete (WI-001 and WI-002), and WI-003 is checked when TASK-010 is. Progress is tracked there from then on. Work Items and tasks added to `.sdd/TASKS.md` carry the same boxes and follow the same rule.

## WI-001 — Run the discovery skill and create PRODUCT.md

- [x] **Done** (checked only when every task below is checked)

### TASK-001 — Execute the discovery workflow

- [x] **Done**
- **Work Item:** WI-001
- **Depends on:** none
- **Acceptance criteria:** AC-FR001-01
- **Action:** Run all six phases of `$SKILL_DIR/SKILL.md`, including the Governance & Workflow checklist, except that writing `docs/PRODUCT.md` and seeding `adr.md` are TASK-003, and approving PRODUCT.md and accepting the seeded ADRs are TASK-004. Nothing else in FR-001 may start before this task.

### TASK-002 — Collect discovery outputs

- [x] **Done**
- **Work Item:** WI-001
- **Depends on:** TASK-001
- **Acceptance criteria:** AC-FR001-01
- **Action:** Assemble use cases, requirements, user stories, stack evaluation, ADRs (seeded into the root `adr.md` in TASK-003), environment and governance decisions, risks, and roadmap.

### TASK-003 — Write PRODUCT.md

- [x] **Done**
- **Work Item:** WI-001
- **Depends on:** TASK-002
- **Acceptance criteria:** AC-FR001-01
- **Action:** Write `docs/PRODUCT.md` from `$SKILL_DIR/templates/product-template.md`, filling each numbered section from its phase fragment. Seed the root `adr.md` from the ADRs in section 5 as Phase 4 step 5 of `$SKILL_DIR/SKILL.md` describes, and keep it in sync while iterating. Use three-digit IDs, each defined once and every reference resolving; give each FR an EARS pattern that matches its statement and one MoSCoW priority; score risks as Impact × Probability. Mark every open decision with `UNRESOLVED:`, and run `python "$SKILL_DIR/scripts/validate_discovery.py" --draft docs/PRODUCT.md` until it passes. Draft mode lists the template placeholders still to replace; approval fails while any remain.

### TASK-004 — Resolve open decisions and record approval

- [x] **Done**
- **Work Item:** WI-001
- **Depends on:** TASK-003
- **Acceptance criteria:** AC-FR001-01
- **Action:** Ask the user about every `UNRESOLVED:` item and update `docs/PRODUCT.md`, applying any change to a section 5 ADR to its `adr.md` block in the same step. Present the document for approval and record it in its `## Approval` section (`Approved by:`, `First approved on: YYYY-MM-DD`, `Approved on: YYYY-MM-DD`, and `Approved content:` with the hash printed by `validate_discovery.py --hash docs/PRODUCT.md` once the user has approved). Run the validator without `--draft`; it must pass. Any later edit outside the Approval and Configuration Decisions sections invalidates the approval until the user approves again. This is the entry gate of WI-002, enforced by `validate_config.py`. Then accept the seeded ADRs as Phase 6 step 5 of `$SKILL_DIR/SKILL.md` describes (reconcile with section 5, accept, re-read). `validate_config.py` does not check the ADR acceptance; it is a manual gate. This task is not done, and TASK-005 does not start, until every seeded ADR in `adr.md` is `Accepted` with `Approved by` and `Approved on` filled.

## WI-002 — Create config.yaml

- [x] **Done** (checked only when every task below is checked)

### TASK-005 — Scaffold config.yaml and fill stated values

- [x] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-004
- **Acceptance criteria:** AC-FR001-02
- **Action:** Run `validate_config.py scaffold`. It writes the `config.yaml` skeleton, with the PRODUCT.md section each key usually comes from, and appends the `Configuration Decisions` table to `docs/PRODUCT.md`. Fill only values that `docs/PRODUCT.md` states explicitly, and record each one in the table with source `PRODUCT.md § <section>`; `check` verifies that the section exists, has no subsections, and contains the value (every item, for lists and maps) as a whole token, so `3.1` is not evidence for "3.12.2". The Approval and Configuration Decisions sections are never evidence. Record lists and maps as compact JSON and escape `|` in values as `\|`.

### TASK-006 — Define domain sections

- [x] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-005
- **Acceptance criteria:** AC-FR001-02
- **Action:** From the use cases, functional requirements, ADRs, and risks in `docs/PRODUCT.md`, propose the domain-specific constitution sections (for example models, services, storage, AI behavior, evaluation) as `domain_sections` entries with a `title` and `rules`. Confirm them with the user, write them to `config.yaml`, and record the `domain_sections` row as compact JSON with source `user, YYYY-MM-DD` (`check` rejects a `PRODUCT.md §` source here) so `check` detects any later change. An empty list is valid only when the user confirms the project needs none.

### TASK-007 — Ask the user for every remaining value

- [x] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-006
- **Acceptance criteria:** AC-FR001-02
- **Action:** This task is the only place configuration questions are asked. For every value `docs/PRODUCT.md` does not state, ask a context-rich question. A value the document only implies is proposed to the user and confirmed, never written silently. Record each answer in the table with source `user, YYYY-MM-DD`. Propose `.github/workflows/validators.yml` as `quality.ci_file`: the project's quality gates replace the template's maintenance steps in that workflow, so it stays the single CI file.

### TASK-008 — Validate config.yaml

- [x] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-007
- **Acceptance criteria:** AC-FR001-02
- **Action:** Run `validate_config.py check`. It fails on missing or empty keys, keys without a valid recorded source, and recorded values that differ from `config.yaml`. Return to TASK-007 for every reported key.

## WI-003 — Render constitution.md and synchronize SDD objects

- [x] **Done** (checked only when every task below is checked)

### TASK-009 — Render constitution.md

- [x] **Done**
- **Work Item:** WI-003
- **Depends on:** TASK-008
- **Acceptance criteria:** AC-FR001-03
- **Action:** Run `validate_config.py render` to create `.sdd/constitution.md` from root `config.yaml` and the immutable `$SKILL_DIR/memory/constitution.md`. Rendering re-runs `check` and fails on any missing value or leftover placeholder. Do not edit the rendered file by hand; re-run `render` after any `config.yaml` change.

### TASK-010 — Synchronize all SDD objects

- [x] **Done**
- **Work Item:** WI-003
- **Depends on:** TASK-009
- **Acceptance criteria:** AC-FR001-03
- **Action:** Create or update `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, and `.sdd/CHANGELOG.md` to match the approved `docs/PRODUCT.md` and preserve traceability. Keep `FR-001` and its Work Items as the initialization requirement and add the product requirements from `docs/PRODUCT.md`, which are numbered from `FR-002`. Carry this task register into `.sdd/TASKS.md` with TASK-001 through TASK-009, WI-001, and WI-002 checked; progress is tracked there from now on. Finish with `validate_config.py render --verify`.

## WI-004 — Create folders and non-programmatic dependencies

- [x] **Done** (checked only when every task below is checked)

### TASK-011 — Create the approved project structure

- [x] **Done**
- **Work Item:** WI-004
- **Depends on:** TASK-010
- **Acceptance criteria:** AC-FR001-04
- **Action:** Create approved folders, configuration locations, documentation paths, environment templates, and other non-programmatic dependencies.

### TASK-012 — Verify non-programmatic dependencies

- [x] **Done**
- **Work Item:** WI-004
- **Depends on:** TASK-011
- **Acceptance criteria:** AC-FR001-04
- **Action:** Check that the structure matches PRODUCT.md and constitution.md without adding application source code.

## WI-005 — Set up the system environment

- [x] **Done** (checked only when every task below is checked)

### TASK-013 — Implement the selected environment setup

- [x] **Done**
- **Work Item:** WI-005
- **Depends on:** TASK-012
- **Acceptance criteria:** AC-FR001-05
- **Action:** Configure the approved devcontainer, Docker, host-only, or explicitly no-container environment.

### TASK-014 — Run baseline environment checks

- [x] **Done**
- **Work Item:** WI-005
- **Depends on:** TASK-013
- **Acceptance criteria:** AC-FR001-05
- **Action:** Create the environment and run the documented baseline checks without committing secrets.

## WI-006 — Automate environment reproduction

- [x] **Done** (checked only when every task below is checked)

### TASK-015 — Create initialization automation

- [x] **Done**
- **Work Item:** WI-006
- **Depends on:** TASK-014
- **Acceptance criteria:** AC-FR001-06
- **Action:** Create `scripts/init.sh` or the approved equivalent to reproduce the environment from a clean checkout. Configure the project's pre-commit hook (the configured `quality.commit_hook`, which also enforces the commit convention) and its CI workflow with the project's own quality gates. The discovery and configuration validators serve initialization only; they are run during WI-001 to WI-003 and are not part of the project's hook or CI.

### TASK-016 — Verify reproducibility and document recovery

- [x] **Done**
- **Work Item:** WI-006
- **Depends on:** TASK-015
- **Acceptance criteria:** AC-FR001-06
- **Action:** Re-run initialization, verify actionable failures, and document the recovery/reproduction procedure for contributors.

## Product Work Items (WI-007 onward)

Tasks for the product Work Items are decomposed here when each Work Item starts (see `.sdd/PLAN.md`, "Product Work Items"), each with one parent Work Item, the acceptance-criteria IDs it implements, and its dependencies. WI-007 and WI-008 are complete; the other Work Items have not started.

## WI-007 — Audit the design draft against the research notes

- [x] **Done** (checked only when every task below is checked)

### TASK-017 — Record the discrepancy register

- [x] **Done**
- **Work Item:** WI-007
- **Depends on:** none
- **Acceptance criteria:** AC-FR002-01
- **Action:** Compare each class, edge, count, bridge, and guardrail of `bible-ontology-design.md` with the matching research note and write every discrepancy, with evidence and a proposed resolution, in `docs/audit/design-audit.md`.

### TASK-018 — Owner decisions on the register

- [x] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-017
- **Acceptance criteria:** AC-FR002-01
- **Action:** Put each open question of the register (owner questions DA-029 to DA-033 and the modelling choices behind the ADR-needed entries) to the owner, and record every answer in the register.

### TASK-019 — Move the research notes and re-approve PRODUCT.md

- [x] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-018
- **Acceptance criteria:** AC-FR002-01
- **Action:** Move the notes from `ontology/` to `docs/research/`, update every reference (including `docs/PRODUCT.md`, `adr.md`, `config.yaml`, and `README.md`), fix the index-builder persona line to match adr-006, and obtain the owner's re-approval of `docs/PRODUCT.md` keeping `First approved on`.

### TASK-020 — Draft the ADRs

- [x] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-018
- **Acceptance criteria:** AC-FR002-01
- **Action:** Draft as Proposed in `adr.md` the seven records listed in the register summary (passage model, entity and topic model, edge representation, IRI scheme, Turtle file layout and size, TIPNR-to-Nave's matching, AI descriptions), each citing the register entries it resolves.

### TASK-021 — Accept the ADRs and amend the specification

- [x] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-019, TASK-020
- **Acceptance criteria:** AC-FR002-01
- **Action:** Obtain the owner's acceptance of each ADR, apply the spec amendments of the register to `bible-ontology-design.md` or mark it superseded, set every register entry to its final status, and update the SDD artifacts.


## WI-008 — Ontology classes and properties in Turtle

- [x] **Done** (checked only when every task below is checked)

The tasks below were decomposed after the owner approved the class and property list in `docs/design/ontology-terms.md` (2026-12-21).

### TASK-022 — Record the dataset id and refresh the constitution

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-021
- **Acceptance criteria:** none (housekeeping before the ontology is written)
- **Action:** Record the Hugging Face dataset `gamug/bible-ontology-graph` (created private by the owner's request on 2026-12-21, nothing uploaded) in `config.yaml` and `docs/PRODUCT.md` Configuration Decisions, replace the stale design-draft constraint, and re-render `.sdd/constitution.md`.

### TASK-023 — Draft the class and property list

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-022
- **Acceptance criteria:** AC-FR003-01
- **Action:** Draft `docs/design/ontology-terms.md` from `adr-007` to `adr-014` for the owner's approval. The Turtle tasks TASK-024 to TASK-028 listed in that document are added here once the owner approves the list.

### TASK-024 — Write core and provenance Turtle

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-023
- **Acceptance criteria:** AC-FR003-01
- **Action:** Write `ontology/core.ttl` and `ontology/provenance.ttl` from `docs/design/ontology-terms.md`, with a test that parses them with `rdflib`, written first and watched failing.

### TASK-025 — Write passage Turtle

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-024
- **Acceptance criteria:** AC-FR003-01
- **Action:** Write `ontology/passage.ttl` (`Book`, `Passage`, alignment) and document the ordinal rule of `adr-007`, test first.

### TASK-026 — Write entity Turtle

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-024
- **Acceptance criteria:** AC-FR003-01
- **Action:** Write `ontology/entities.ttl` with no disjointness between `Person`, `Group` and `Place`, test first.

### TASK-027 — Write topic and edge Turtle

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-025, TASK-026
- **Acceptance criteria:** AC-FR003-01
- **Action:** Write `ontology/topics.ttl` and `ontology/edges.ttl`, with the `chainable` and `suggestedMaxDepth` annotations, test first.

### TASK-028 — Check every term and close WI-008

- [x] **Done**
- **Work Item:** WI-008
- **Depends on:** TASK-027
- **Acceptance criteria:** AC-FR003-01
- **Action:** Test that every term is declared once with a label and a comment, that the file set matches `adr-009`, and that no `owl:sameAs` appears; then check WI-008.

## WI-009 — SHACL shapes

- [ ] **Done** (checked only when every task below is checked)

The shapes mirror the ontology files, so the file layout is settled first. The remaining tasks of this Work Item are decomposed when the owner agrees the shape plan.

### TASK-029 — Amend the file layout for `topics.ttl`

- [ ] **Done**
- **Work Item:** WI-009
- **Depends on:** TASK-028
- **Acceptance criteria:** AC-FR004-01
- **Action:** Write `adr-015`, which adds `topics.ttl` (and its shapes file) to the layout of `adr-009`, and obtain the owner's decision on it.
