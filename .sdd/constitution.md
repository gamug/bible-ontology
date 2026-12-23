# Project Constitution

Governing principles for **bible-ontology** under a specification-driven development workflow. Specifications and plans precede implementation and may not silently contradict this constitution.

## Governance framework and rendering

- Project-specific parameters and operational variables are defined exclusively in the root `config.yaml`; informal task notes and prompts cannot replace configuration.
- Initialization created the canonical project artifacts under `.sdd/`, including `.sdd/constitution.md`. It is the generated governance contract and is not an independent source of project decisions.
- Renderers, build scripts, CLI harnesses, and AI context generators must validate the configuration before execution. Missing required configuration keys, mandatory environment variables, or schema parameters must fail immediately with an explicit, actionable error.
- This constitution and its approved SDD artifacts have precedence over informal prompts, ephemeral task notes, or developer preferences.

## Technological foundation

- **Runtime**: Python 3.12, managed by `uv` using `uv.lock` and `pyproject.toml`.
- The configured runtime, language version, and package manager are locked. Lockfiles must be versioned and enforced by CI for every dependency installation or build.
- **Service type**: Ontology and graph-content tooling repository (Turtle ontology, SHACL shapes, Python conversion and publishing scripts). Excluded components: 
  - graph database 
  - vector store 
  - SQLite build and index-builder 
  - Android application 
  - Bible text of any version 
  - raw third-party source files 
  - graph content in Git 
- Where the project has core business logic, it remains independent from web frameworks, UI libraries, and ORMs. Dependencies point inward toward stable domain abstractions rather than outward toward volatile concrete tools.
- Optional heavy dependency groups must remain isolated from normal package imports.
- New libraries, frameworks, model checkpoints, storage engines, or platform dependencies require a reviewed rationale and a constitution amendment when they alter these guarantees.
- Public API contracts, storage schemas, security boundaries, and architectural layer boundaries are stable guarantees across minor releases unless an approved amendment explicitly changes them.
- Changes to runtime versions, core frameworks, breaking API contracts, or zero-trust security boundaries require constitutional review and a MAJOR version change.
- Where the project has layered domain logic, every Work Item architecture decision must preserve its Clean Architecture boundaries. An exception requires explicit rationale, impact analysis, human approval, and a constitutional amendment.

## Project structure

- Source: `src/`; tests: `tests/`; docs: `docs/`; SDD artifacts: `.sdd/` (fixed template conventions).
- Tests follow this layout and hermetic fixture policy: 
  - layout: tests 
  - fixtures: small invented fixtures, never raw source data or Bible text 
- Each tool has one canonical configuration: 
  - ruff: pyproject.toml 
  - pytest: pyproject.toml 
- Application settings must be injected through validated environment variables or the configured equivalent; secrets must never be hardcoded or committed to Git history.
- Naming follows these mappings; do not create a new term for an established stage or storage concept: 
  - Segment: a book-chapter-verse passage reference 
  - Topic: a Nave's heading 
  - SearchTopic: an OpenBible search topic 
  - Claim: a reified arc with provenance 
  - graph content: the published nodes and arcs in the Hugging Face dataset repository 
  - ontology: the Turtle classes, properties, and shapes in this repository 

## Specification-driven development

- `.sdd/SPEC.md` defines required behavior.
- `.sdd/PLAN.md` translates requirements into architecture, risks, verification, rollout, and rollback.
- `.sdd/TASKS.md` contains active, traceable work with stable identifiers.
- The planning hierarchy is strict: functional requirements contain Work Items (WI), and each WI contains implementation tasks.
- Every Work Item in `.sdd/PLAN.md` must reference its parent functional requirement, and every task in `.sdd/TASKS.md` must reference exactly one parent WI. Missing links are invalid and must not be started.
- Product functional requirements define business intent and testable acceptance criteria without technical implementation details. Repository initialization and governance requirements may name the concrete artifacts and workflow steps needed to enforce this constitution. Work Items define architecture, contracts, schemas, and boundaries. Tasks define ordered, dependency-aware execution.
- Every production code commit must reference its Task ID, WI, and FR, in the commit format defined under Code and Git.
- Acceptance criteria use stable identifiers such as `AC-FR001-01`; every task must reference the acceptance-criteria IDs it implements.
- Work Item status and task status must remain synchronized: a Work Item is marked done only when every one of its tasks is.
- Project-specific decisions are collected and approved in `docs/PRODUCT.md` during discovery, normalized into root `config.yaml` with the source of every value recorded in the `Configuration Decisions` table of `docs/PRODUCT.md`, and rendered into `.sdd/constitution.md`. `.sdd/SPEC.md`, `.sdd/PLAN.md`, and `.sdd/TASKS.md` are then derived from `docs/PRODUCT.md`. `FR-001` is the initialization requirement; product requirements are numbered from `FR-002`.
- `docs/PRODUCT.md` is the decision source; `config.yaml` is the authoritative normalized configuration. Any edit to `config.yaml` must update its `Configuration Decisions` row, be synchronized to the affected SDD artifacts and to `.sdd/constitution.md`.
- Missing or ambiguous inputs must be presented as explicit, context-rich questions that identify the decision, explain its impact, and provide concrete options or an expected answer format. Agents must not guess or silently preserve example values.
- Completed work moves to `.sdd/CHANGELOG.md`, and status references are updated in the same change.
- Material ambiguity and scope changes are resolved in the SDD artifacts before implementation relies on them.
- SDD acceptance criteria should use a consistent executable form such as GIVEN-WHEN-THEN where applicable.

## Architecture decisions

- `adr.md` in the project root is the live record of architecture decisions. It was seeded from `docs/PRODUCT.md` section 5, which is a frozen discovery snapshot and is not edited after approval. If `adr.md` does not exist, create it before adding the first ADR: a title, then one `###` block per ADR, headed `adr-001`, `adr-002`, and so on, with `Status`, `Proposed on`, `Approved by`, `Approved on`, `Rejected by`, `Rejected on`, `Rejection reason`, `Deprecated by`, `Deprecated on`, `Deprecation reason`, `Supersedes`, `Superseded By`, `Context`, `Decision`, `Consequences (Positive)`, `Consequences (Trade-offs)`, and `Traceability` (fields that do not apply hold `N/A`).
- An architecture change is adding, upgrading, replacing, or removing a library, framework, model checkpoint, storage engine, or platform dependency, or a change to the runtime or language version, a core framework, a public API contract, a storage schema, a security boundary, an architectural layer boundary, or environment isolation.
- Before implementing an architecture change, add a new ADR to `adr.md` with `Status: Proposed`, present it to the user, and stop until the user decides. Do not implement the change, or work that depends on it, while the ADR is `Proposed`. If a `Proposed` ADR already exists for the same change, resume it instead of adding another. If a `Proposed` ADR's decision content changes after it was presented, present it again before accepting.
- The decision must be an explicit instruction from the user (for example in chat or a review comment). If the user approves, set `Status: Accepted`, record the name or role the user gave in `Approved by` and the date in `Approved on`, and only then implement the change. If the user rejects, set `Status: Rejected` and record `Rejected by`, `Rejected on`, and `Rejection reason`; the change is not implemented. `Approved by` and `Rejected by` never name the agent.
- One explicit user decision may satisfy both this rule and a scope-expansion approval under Coding-agent conduct when it names both.
- ADR statuses move only from `Proposed` to `Accepted` or `Rejected`, and from `Accepted` to `Deprecated` or `Superseded`. Moving an `Accepted` ADR to `Deprecated` also needs an explicit user decision, recorded in `Deprecated by`, `Deprecated on`, and `Deprecation reason`. A `Rejected` ADR is never reopened: revisiting the idea requires a new `Proposed` ADR with a new ID.
- A decision that replaces an earlier one names it in `Supersedes`; once the new ADR is `Accepted`, the earlier ADR becomes `Superseded` and records the new ID in `Superseded By`. Both updates are made in the same change, and an ADR that is already `Superseded` is not superseded again.
- ADR IDs have three digits, continue after the highest existing ID, and are never reused.
- An ADR does not replace a constitution amendment: a change that alters the guarantees under Technological foundation also follows Governance, and its implementation waits for both an `Accepted` ADR and the approved amendment. ADR changes after approval are recorded in `adr.md` only and do not require re-approving `docs/PRODUCT.md`.

## Coding-agent conduct

- Read this constitution and `.sdd/SPEC.md` before planning or editing.
- Match existing placement, naming, imports, and bootstrap conventions before introducing structure.
- Prefer the smallest complete change; avoid unrelated refactors and abstractions.
- `CLAUDE.md` cannot override version-controlled SDD artifacts. Must exist: yes; tracked in Git: yes; created with `/init` when missing. It must reference: 
  - `.sdd/constitution.md` 
  - `.sdd/SPEC.md` 
- Respect this destructive-history boundary before checkout or reset operations: 
  - pushed_history: never rewrite history already pushed to `master` 
- Obtain approval for every item below: 
  - changes to the ontology's namespace, classes, or shapes after acceptance 
  - new sources or licences 
  - new dependencies 
  - any use of the Hugging Face token or any upload to Hugging Face 
  - scope expansion 
- Update all affected product, SDD, configuration, constitution, template, automation, CI, and contributor artifacts when implementation changes their documented state.
- Never fabricate repository state, and never weaken, disable, or delete tests, static-analysis rules, checks, or SDD artifacts to obtain a passing result.

## Interfaces, data, and reliability

- Public contracts define inputs, outputs, errors, versions, compatibility, and ownership.
- Validate external inputs at trust boundaries.
- Schema changes are migration-driven and require explicit scope approval.
- Time, ordering, retries, idempotency, and data provenance are explicit where applicable.
- Failures are observable and are never silently converted to successful results.
- Where the project makes external network calls, database queries, or system-process calls, each uses explicit timeouts, resource limits, circuit breakers, and bounded retries with exponential backoff.
- Where the project exposes external or inter-service interfaces, they use strict, versioned schemas such as OpenAPI, gRPC/Protobuf, or JSON Schema before implementation.
- Where the project has persistence, domain logic accesses it through repositories or gateways; direct SQL or storage calls do not belong in business or presentation layers.
- Failures must be logged with structured context, error codes, and tracing identifiers where available. Silent exception handling and empty catch blocks are prohibited.

## Executable commands

```text
uv sync --locked     # base dependencies
uv run pytest                   # full test suite
uv run pytest -q -n auto                # CI tests
uv run ruff check .                   # lint
uv run ruff format --check .           # format verification
none (no type checker is configured)             # type analysis
uv run pre-commit run --all-files             # all local gates
```

- CI configuration: `.github/workflows/validators.yml`; ordered gates: 
  - ruff check 
  - ruff format --check 
  - pytest -q 
  - SHACL validation of the ontology, shapes, and fixtures 
  - gitleaks 
- Commands must use the configured package manager and locked environment.
- All canonical validation commands must run in isolated, deterministic CI before integration.

## Code and Git

- Commit subjects use imperative Conventional Commits syntax with the full FR/WI/Task traceability suffix, enforced by `commitizen` through the `pre-commit` framework: `type(scope): imperative summary [FR-002][WI-003][TASK-007]`.
- Integration branch: `master`; direct commits allowed: no.
- Verify branch freshness before editing.
- Feature branches are short-lived and pull requests contain isolated, self-contained functional changes.
- Unrelated development on an in-flight PR: goes to a new branch after asking the user.
- Required hooks and CI checks must pass before merge.
- Pre-commit and pre-push hooks must run the configured fast quality checks, including secret scanning with `gitleaks`. CI must reject detected secrets.
- Secrets must not be committed; example environment files contain placeholders only.
- Leave the working tree on the pushed PR branch: yes. Include the complete PR URL in the final handoff.

 
## Ontology and graph model

- The ontology is RDFS and OWL 2 in Turtle with SHACL shapes that constrain every class, edge, and provenance field; no ontology or graph content is accepted unless it passes the shapes. - Passages are referenced only as book-chapter-verse Segments, with ranges stored as from-to bounds; no Bible text of any version is stored in the repository or the graph content. - Identity is never inferred: no owl:sameAs, name matches are labelled arcs, and SearchTopic is never merged with Topic. - Every arc carries its source, pinned source version, licence, and attribution. 


## Source conversion

- Conversion scripts fetch pinned source versions; raw third-party files are never committed anywhere. - Re-running a conversion on the same pinned source yields byte-identical Turtle. - A source record that cannot be converted is listed in the coverage report with its reason and is never dropped silently. - Test fixtures are small invented data only. 


## Publishing and secrets

- Graph content lives only in the Hugging Face dataset repository, never in Git; the ontology, shapes, scripts, fixtures, coverage reports, and release manifests live in this repository. - Only CI publishes, from a tagged release on the integration branch after the whole graph validates, using the HF_TOKEN repository secret; the release manifest pins the published dataset revision. - The .env file is ignored by Git; agents never read, print, or commit it or any secret value, and any upload to Hugging Face needs the owner's explicit approval. 


## Licensing and attribution

- Scripts are MIT; the ontology and graph content are CC BY 4.0. - Attribution for STEPBible and Tyndale House, Nave's via Brady Stephenson's BibleData, and OpenBible.info (with OpenStreetMap contributors where geocoding is used) is kept in the release manifest, and accepted licence risks are recorded there. 


## Agent workflow

- Every task is its own branch and pull request, and every pull request gets at least two commented review-and-fix rounds; it merges only when CI is green and the last round reports no blockers. Another round is added whenever round 2 or a later round finds a blocker. The coordinator (the main session) merges once those conditions hold, unless the owner says they will merge. - Four agent roles, plus the main session as coordinator. The Reader is read-only and does all reading of requirements, ADRs and code. The Manager runs the Design step and uses agents as tools. Agents write files only through the Developer (the coordinator and planner edit the task and changelog text), works test first, leaves changes unstaged and is resumable. The Reviewer is read-only and runs mutation checks within the limits of the review-rounds rule. The coordinator commits, opens the pull request, posts the review comments and merges; hand-backs from agents are reports and carry no approval. - Agents are assigned by tier, never by provider: cheap (Reader, Reviewer round 1), medium (Developer by default, Reviewer round 2 and later) and strong (Manager and any critical design subtask). Tier mapping for this repository: cheap is Haiku 5.5, medium is Sonnet 5.5, strong is Opus 5.5. When two designs meet the requirements, the cheaper one wins; quality is not traded for cost. - The Manager splits the design of a Work Item into subtasks, picks a tier for each by complexity, and records the tier and a one-line reason on every task as `Tier:` (for a trivial task the planner records it). The Manager's design record is the task text in `.sdd/TASKS.md` plus the pull request description. The Manager reads the design record and the diff, not the sources, and does not write code. The main session makes the Manager's agent calls with the tiers it chose when the client does not let a subagent start agents. - A task the plan marks `Trivial: yes` (one file, a clear test, no new decision) skips the Manager and goes to a medium Developer, a cheap Reviewer in round 1 and a medium Reviewer in round 2. The Manager joins the last review round of every other task and checks the code against the design record. The user can overrule any mark or tier in the planning pull request. - Escalation: when the fix for the same finding or failing test fails twice, the next attempt runs one tier up and the pull request says so. Each pull request records one line per agent: role, tier, tokens, blockers and nits found. - Mandatory for any process that can run longer than a minute (this threshold adds to the rule of ADR 026 in `adr.md`, which already requires a progress bar in every conversion stage): it must be idempotent and resumable, not optionally. A rerun of the same command continues where it stopped, skips finished work and gives the same output. It never deletes a partial result unless that result is corrupt, and then it says so. It writes its state atomically per chunk, shows a progress bar and can be inspected through its state files and report. This applies now, including to WI-021 and WI-022. Existing converters and `run_all` resume per chunk and are believed compliant, which the Reviewer checks when it touches them. A long process without resume and idempotency is not accepted, and a pull request that adds one does not merge until it has both. - Decisions the documents do not state are asked of the owner in an interactive session with concrete options, and are never guessed. The agent may choose an implementation detail that the documents leave open and reports it; it must ask about scope, sources, licences, dependencies, secrets, ontology terms and anything hard to undo. - The pull request of the last task of a Work Item moves the Work Item from `.sdd/TASKS.md` to `.sdd/CHANGELOG.md` and updates the completed list in the `.sdd/TASKS.md` header. - The tier design (`Tier:` and `Trivial:` on tasks, the Manager) is tried from WI-023 planning; WI-021 and WI-022 keep the earlier single-agent pattern, and only that part is deferred. - Review rounds stay short. In each review round the Reviewer runs at most five mutation checks, aimed at the changed lines: it breaks the code on purpose, confirms that a test fails, and restores every file, confirming that the working tree is clean; a mutant that survives becomes a test. It mutates a copy of the code outside the repository, never the repository itself (the copy must import its own source, not the original through an editable install), and leaves no background process. For each mutant it runs only the tests that cover the changed code, and it runs the full suite at most once per round. It reads the pull request's diff, not the whole code base, aims to finish in a few minutes, runs no probe script beyond a one-line reproduction of a finding, and reports in about 200 words: blockers first, then nits, then what was checked. Each pull request gets a new Reviewer session with no context from earlier pull requests; later rounds of the same pull request may reuse it. The coordinator puts these limits in every review prompt and stops only the processes its own session started. The number of review rounds (first rule) and the tiers do not change. 

 
## Project-specific constraints

- ADRs for the RDF reification pattern, IRI scheme, Turtle file layout and size, TIPNR-to-Nave's matching rules, and the AI-description default must be Accepted before ontology Turtle or graph content is written. - bible-ontology-design.md is historical input, superseded by the SPEC, the Accepted ADRs, and the Turtle; where they differ the ADRs govern. - Labels are English only; there is no Spanish translation. - The Adventist lens and commentary-derived layers are out of scope until the owner supplies the bibliography and rights are checked, and they must be labelled and switchable. - The Hugging Face dataset is gamug/bible-ontology-graph (created private on 2026-12-21; the owner makes it public at the first release). 

## Governance

This constitution supersedes ad-hoc convention when the two conflict.

- Amendments identify the affected section, exact change, rationale, and migration impact.
- Amendments that change architecture or governance include an ADR in `adr.md` describing business rationale, technical impact, trade-offs, and migration steps.
- Amendments are reviewed through the normal pull-request path before being relied upon.
- Use semantic versioning: MAJOR for removed or redefined guarantees, MINOR for new or materially expanded principles, PATCH for non-semantic corrections.
- The highest applicable impact wins: MAJOR overrides MINOR, and MINOR overrides PATCH. Runtime, framework, breaking API, and security-boundary changes are MAJOR.
- When an amendment is approved, update every affected artifact together, including `docs/PRODUCT.md` (except ADR changes after approval, which are recorded in `adr.md` only), `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, root `config.yaml`, `.sdd/constitution.md`, templates, `adr.md`, automation, CI workflows, and contributor documentation.
- Reviewers cite the conflicting section when rejecting non-compliant work.
- The rendered constitution records its version, effective date, and governance status from the approved project configuration.

**Version**: 1.1.2  
**Ratified**: 2026-12-21  
**Last Amended**: 2026-12-23  

**Amendment log source**: .sdd/CHANGELOG.md
