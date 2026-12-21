# SDD Initialization of the Bible Ontology Repo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take the repo from "template files copied in" to an initialized SDD project (approved `docs/PRODUCT.md`, `adr.md`, `config.yaml`, rendered constitution, `.sdd/` objects, reproducible environment), ready to start the design-audit FR.

**Architecture:** This plan only executes the template's own initialization workflow (`skills/sdd-init/SKILL.md`, template FR-001 / WI-001 to WI-006). It builds no ontology and no graph content. Every decision comes from the user; the agent never invents answers.

**Tech Stack:** Python 3.10+ and `uv` on the host (both present: Python 3.12, `uv` in `~/.local/bin`). Template validators `validate_discovery.py` and `validate_config.py` (PyYAML pinned in `skills/sdd-init/scripts/requirements.txt`). Project stack (rdflib, pySHACL, package manager) is decided inside discovery Phase 3, not here.

**Spec:** `docs/superpowers/specs/2026-12-21-bible-ontology-repo-design.md`. Executors also read `bible-ontology-design.md` and `ontology/README.md` as discovery input.

## Global Constraints

- Scope: ontology + graph content in Turtle + Python processing scripts. No graph database, vector store, SQLite build, `index-builder`, or Android code.
- Formalism: RDFS/OWL 2 + SHACL shapes.
- Raw source files are never committed; TIPNR-derived Turtle is committed with attribution and pinned source versions.
- `bible-ontology-design.md` is a strong draft to be audited (becomes FR-002 after initialization), not an approved baseline.
- Delivery slicing is vertical by source; Segments use KJV-aligned `b-c-v`; TVTMS mapping is graph content.
- Do not create `config.yaml` or `.sdd/` files by hand; the skill and `validate_config.py` create them.
- Open decisions are marked `UNRESOLVED:` and resolved with the user; nothing is guessed.
- Markdown: one paragraph or list item per line, no hard wrapping. Write ADR in uppercase in prose and headings; keep `adr` lowercase in filenames and IDs.
- Run validators as `uv run --with-requirements skills/sdd-init/scripts/requirements.txt python skills/sdd-init/scripts/validate_config.py <mode>`; `validate_discovery.py` runs with plain `python`.
- Commits during template FR-001 use Conventional Commits with the `[FR-001][WI-00x][TASK-0xx]` suffix; task ids come from the task register the skill creates.
- The user is the decision authority and approves `docs/PRODUCT.md`, the seeded ADRs, and every config value the skill proposes.

## Review Focus

- Template tests passing now (67 OK) must keep passing once the repo's own Markdown (`bible-ontology-design.md`, `ontology/*.md`, the spec and this plan) is tracked, because `tests/test_markdown_format.py` flags hard-wrapped lines and lowercase `adr` in prose. Expected: any failure is fixed in the repo's file, never by weakening the test.
- `.github/CODEOWNERS` copied from the template names the template owner (`@gamug`); expected: it matches this repo's owner or is replaced, not silently left stale.
- `.github/dependabot.yml` and `validators.yml` copied from the template may reference template paths; expected: they still run on this repo after specialization.
- LICENSE is the template's MIT notice; expected: this repo adds its own copyright line per the template README, and the sources' CC BY attributions are not conflated with it.
- Line endings on Windows (`.gitattributes` copied): expected: validator hashes of `docs/PRODUCT.md` are identical on re-check after a fresh checkout.

---

### Task 1: Commit the imported template and baseline

**Files:**
- Modify: none (stages the already-copied template files, `bible-ontology-design.md`, `ontology/`, `docs/superpowers/`)
- Test: `tests/` (template suite)

**Interfaces:**
- Consumes: the working tree as left by the brainstorm (template copied, README untouched).
- Produces: a clean commit baseline on a working branch, so later tasks have reviewable diffs.

- [ ] **Step 1: Create a branch `chore/sdd-init` from `master`** (`git switch -c chore/sdd-init`).
- [ ] **Step 2: Run the template suite** with the command in Global Constraints (`python -m unittest discover -s tests` via `uv run --no-project --with-requirements ...`). Expected: `OK` (67 tests); if `test_markdown_format.py` fails on the repo's own files, fix those files (rewrap to one paragraph per line, uppercase ADR in prose) and rerun until `OK`.
- [ ] **Step 3: Decide CODEOWNERS and LICENSE with the user** (Review Focus items 2 and 4): show the copied `CODEOWNERS` (`* @gamug`) and ask whether it stays; ask for the copyright line to add to `LICENSE`. Apply the answers.
- [ ] **Step 4: Commit** with `git add` of the explicit paths (no `git add -A`) and message `chore: import sdd-template and design inputs` ending with the attribution line from the session reminder.

### Task 2: WI-001 discovery produces docs/PRODUCT.md and adr.md

**Files:**
- Create: `docs/PRODUCT.md`, `adr.md`
- Test: `skills/sdd-init/scripts/validate_discovery.py`

**Interfaces:**
- Consumes: `skills/sdd-init/SKILL.md` Phases 1 to 6; the spec's decisions table and open questions as pre-answered inputs (shown to the user as proposals, not assumed).
- Produces: an approved `docs/PRODUCT.md` with three-digit IDs (`UC-001`, `FR-002`, ...) and an `## Approval` section; `adr.md` seeded from section 5 of `docs/PRODUCT.md`.

- [ ] **Step 1: Read `skills/sdd-init/SKILL.md` and its `references/01` to `06`** and follow them in order; invoke the skill by its instruction text "Use the sdd-init skill (skills/sdd-init/SKILL.md) to initialize this project."
- [ ] **Step 2: Run Phases 1 to 6 interactively**, one question at a time. Carry the spec's FR order proposal into Phase 2 and its open questions (reification model, IRI scheme, Turtle file layout and size, TIPNR to Nave's matching rules, AI-description default, meaning of "release 2", CI specialization) into the phases that own them, marking unresolved ones `UNRESOLVED:`. Phase 3 decides the Python package manager and libraries; Phase 4 records an ADR for each architecture-level choice.
- [ ] **Step 3: Resolve every `UNRESOLVED:` marker with the user**, then record the approval (who, when).
- [ ] **Step 4: Compute and write the hash**: `python skills/sdd-init/scripts/validate_discovery.py --hash docs/PRODUCT.md`, paste it into the `## Approval` section.
- [ ] **Step 5: Verify**: `python skills/sdd-init/scripts/validate_discovery.py docs/PRODUCT.md`. Expected: exit 0, no errors.
- [ ] **Step 6: Accept the seeded ADRs** in `adr.md` with the user (manual step, Phase 6 step 5).
- [ ] **Step 7: Rerun the template suite** (Task 1 Step 2 command). Expected: `OK`.
- [ ] **Step 8: Commit** `docs: add approved product discovery and adr log [FR-001][WI-001][TASK-001]` (use the task id the template TASKS register assigns).

### Task 3: WI-002 create config.yaml

**Files:**
- Create: `config.yaml`; modify the `Configuration Decisions` table in `docs/PRODUCT.md`
- Test: `skills/sdd-init/scripts/validate_config.py`

**Interfaces:**
- Consumes: approved `docs/PRODUCT.md`; the constitution template's required keys.
- Produces: root `config.yaml` where every value records its source (`PRODUCT.md § <section>` or `user, YYYY-MM-DD`).

- [ ] **Step 1: Run `validate_config.py scaffold`**, then fill values with the user per the skill's WI-002 section; values only implied by PRODUCT.md are proposed and confirmed, never written silently.
- [ ] **Step 2: Run `validate_config.py check`.** Expected: exit 0.
- [ ] **Step 3: Commit** `chore: add project config [FR-001][WI-002][TASK-0xx]`.

### Task 4: WI-003 render the constitution and create the SDD objects

**Files:**
- Create: `.sdd/constitution.md` (rendered, never hand-edited), `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, `.sdd/CHANGELOG.md`
- Test: `validate_config.py render --verify`

**Interfaces:**
- Consumes: `config.yaml`, approved `docs/PRODUCT.md`.
- Produces: `.sdd/` objects with the FR > WI > Task hierarchy, including the audit FR and the per-source FRs from discovery.

- [ ] **Step 1: Run `validate_config.py render`**, then create the other four objects from `docs/PRODUCT.md` per the skill's WI-003 section.
- [ ] **Step 2: Run `validate_config.py render --verify`.** Expected: exit 0 (constitution up to date).
- [ ] **Step 3: Check every FR has WIs and every WI has tasks**, each task belonging to exactly one WI; fix gaps in the objects.
- [ ] **Step 4: Commit** `docs: render constitution and SDD objects [FR-001][WI-003][TASK-0xx]`.

### Task 5: WI-004 to WI-006 folders, environment, reproducibility

**Files:**
- Create: approved folders and non-programmatic dependencies; environment files (devcontainer/Docker/host-only per the approved decision); `scripts/init.sh` or the approved equivalent; pre-commit hook and CI additions for the initialization checks
- Test: a clean checkout reproduced from `scripts/init.sh`

**Interfaces:**
- Consumes: `.sdd/PLAN.md` WI-004 to WI-006 definitions; the environment decision from discovery.
- Produces: a reproducible environment on which FR-002 (design audit) can start.

- [ ] **Step 1: Execute WI-004** (folders, non-programmatic dependencies), then check its tasks in `.sdd/TASKS.md`.
- [ ] **Step 2: Execute WI-005** (approved environment setup) and run its verification from the plan. Expected: documented commands succeed.
- [ ] **Step 3: Execute WI-006**: write the init script and wire the initialization checks (`validate_discovery.py` on `docs/PRODUCT.md`, `validate_config.py check`, `render --verify`, the Markdown-format test) into pre-commit and CI.
- [ ] **Step 4: Prove reproducibility**: fresh `git clone` of the branch into an empty directory, run the init script, run the checks. Expected: all pass, with the PRODUCT.md hash unchanged (Review Focus item 5).
- [ ] **Step 5: Check the WI-001 to WI-006 boxes** in `.sdd/TASKS.md` and `.sdd/PLAN.md`, move completed work to `.sdd/CHANGELOG.md`, commit `chore: reproducible environment [FR-001][WI-006][TASK-0xx]`.
- [ ] **Step 6: Hand off**: report that FR-002 (audit of `bible-ontology-design.md`) is next, and stop for the user.

---

## Self-review notes

- Spec coverage: scope, template import, audit-first-as-FR, OWL 2 + SHACL, licence call, slicing, versification, FR order, and every open question each land in Task 2 (discovery) or Task 1 (CODEOWNERS/LICENSE/CI). The ontology, content and audit work are deliberately out of this plan; they are FR-002 onward and get their own plans after initialization.
- Task ids `TASK-0xx` are placeholders only until the template register assigns them; the executor must read them from `.sdd/TASKS.md`.
