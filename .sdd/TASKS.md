# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-024, WI-027, WI-028, WI-029 and WI-030 are complete and recorded there; their task text stays in the git history.

WI-025, WI-031 and WI-032 have no tasks yet.

## WI-026 - No secrets in the repository

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-021` (Must Have): the repository holds no secret value, the Hugging Face token lives only in the ignored local `.env` and in the CI secret store, and `.env.example` carries placeholders. Most of it exists already: `.gitignore` ignores `.env`, `.env.example` is tracked with the names `HF_TOKEN` and `LLM_API_KEY`, and gitleaks runs in `.pre-commit-config.yaml` and in `.github/workflows/validators.yml`. What is missing is a test that keeps it true, so this Work Item adds that test and changes no behaviour. The test never reads `.env` and prints no value. It depends on WI-006, which is complete. The CI side of the token (a repository secret used by the publish job) belongs to WI-025.

### TASK-118 - Test that no secret is in the repository

- [ ] **Done**
- **Work Item:** WI-026
- **Depends on:** none
- **Acceptance criteria:** AC-FR021-01
- **Tier:** medium (a test with patterns, no design choice left)
- **Action:** Test first, `tests/test_no_secrets.py`, using git commands only (`git ls-files`, `git check-ignore`) and never opening `.env`: `.env`, `.env.local` and `.envrc` are ignored by Git and `.env` is not tracked; the folders that hold cached DeepSeek answers and downloads (`build/disambiguate`, the `CACHE` of `disambiguate.py`, and `.cache/sources`) are ignored; `.env.example` is tracked and names `HF_TOKEN` and `LLM_API_KEY`, each with a value that is empty or an obvious placeholder (the test's rule: the value is empty, or contains `your`, `placeholder` or `<`, and does not match the shape of a real key); no tracked text file matches the shape of a Hugging Face token (`hf_` followed by 30 or more letters and digits) or of a DeepSeek-style key (`sk-` followed by 20 or more letters and digits), the scan skips binary files and files that do not decode as UTF-8, the test builds its patterns so that the test file does not match itself, and the failure message names the file and never the match; gitleaks is configured in `.pre-commit-config.yaml` and in `.github/workflows/validators.yml`; and no workflow file writes a literal `HF_TOKEN` value (it may only read `secrets.HF_TOKEN`). Add a short "Secrets" paragraph to `README.md` saying where each token lives and that `.env.example` is the template. Tick the task and move WI-026 to `CHANGELOG.md`.
