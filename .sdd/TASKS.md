# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-024, WI-026, WI-027, WI-028, WI-029, WI-030, WI-031 and WI-032 are complete and recorded there; their task text stays in the git history.

WI-025 is the only active Work Item: the owner decided on 2026-12-23 (`adr-036`) that the owner stages the built files on a `staging` branch of each dataset repository and a pushed release tag makes CI verify and promote them. Its tests use a small invented sample dataset and a fake Hub client.

## WI-025 - CI publishing to Hugging Face

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-020` as `adr-036` describes: the owner stages the built files on the `staging` branch of each dataset repository, the committed manifest describes them, and pushing a release tag makes CI verify both repositories against the manifest and the shapes and then promote them to `main`. Tests use a small invented sample dataset and a fake Hub client; nothing in the tests or in this work item uploads to the real service, and the real upload happens only when the owner pushes a tag.

### TASK-125 - Verify the staged files against the manifest

- [x] **Done**
- **Work Item:** WI-025
- **Depends on:** TASK-124
- **Acceptance criteria:** AC-FR020-01
- **Tier:** medium (a small module over an interface, tested with a fake)
- **Action:** Test first, with an invented sample dataset (two tiny shards, a tiny retrieval folder, a manifest built from them) and a fake Hub client. `src/bible_ontology/publish.py` defines the Hub client interface (list files of a branch, download a file, upload a file, merge a branch, read a commit id, find the `main` commit that merged a given staging commit) and `verify_staging(manifest, graph_client, retrieval_client)`: it refuses a file that is missing, a file the manifest does not list (except the repository's own README and the manifest copy), a bytes or SHA-256 mismatch, and any failure of `manifest.check` with the retrieval record. It downloads to a temporary folder, never prints a token, and reports each refusal in one line. Add the dependency group `publish` (`huggingface_hub` only) to `pyproject.toml` and `uv.lock`, and a real client class over `huggingface_hub` that tests never build.

### TASK-126 - Promote the staged files and record the revision

- [x] **Done**
- **Work Item:** WI-025
- **Depends on:** TASK-125
- **Acceptance criteria:** AC-FR020-01
- **Tier:** medium
- **Action:** Test first with the fake client. `promote(...)` merges `staging` into `main` of both repositories only after both verified, returns the two commit ids (the `main` commits right after the merge, before the copy is uploaded, so each revision names the data and not the copy), writes the copy of the manifest with `datasetRevision` (graph repository) and the retrieval commit id filled in, and uploads that copy next to the data in each repository. It is idempotent and resumable: a rerun after a failure promotes only a repository whose `main` does not yet hold the staged commit, finds the merge commit of an already promoted repository with the client operation that locates the `main` commit holding the staged head (so the revision is recoverable even when the copy commit already sits on top of it), and uploads the copy only where it is missing or differs. A stricter release check refuses a `null` revision in the copy that is published; the committed manifest may keep `null`.

### TASK-127 - The publish command and the tag workflow

- [ ] **Done**
- **Work Item:** WI-025
- **Depends on:** TASK-126
- **Acceptance criteria:** AC-FR020-01
- **Tier:** medium
- **Action:** Test first. `python -m bible_ontology.publish --tag <tag> --manifest releases/<tag>.json` verifies and, only with `--promote`, promotes (without it, it is the dry run and changes nothing); `--download <folder>` leaves the verified files in that folder; the token is read from the environment variable `HF_TOKEN` and never printed or logged. `.github/workflows/release.yml` runs only on a pushed tag matching `v*` (never on a pull request), installs `uv sync --locked --group publish`, runs the command without `--promote` and with `--download` (the dry run), validates the whole graph in the downloaded folder against the SHACL shapes, and only then runs the command with `--promote` and the secret `HF_TOKEN` (the second verification is deliberate: the promotion never trusts an earlier step), and attaches the filled manifest to the GitHub release with the workflow permission `contents: write` and the built-in `GITHUB_TOKEN`. Action versions are pinned by SHA like the existing workflow. A test reads the workflow file and asserts the trigger (tags only, no `pull_request`), that the token comes only from `secrets`, that no step prints it, and that no other workflow mentions it. Add the README Commands row and `docs/design/release-publishing.md` (the owner's staging steps, with the exact commands, and what the tag does). Tick the task, move WI-025 to `CHANGELOG.md` and update the header list in this file. Nothing is uploaded by this task.
