# Release publishing

How a release reaches the Hugging Face repositories (`adr-036`, `FR-020`). Nothing is uploaded unless the owner pushes the files to the `staging` branches and then pushes the release tag.

## The owner's steps

1. Build the graph and the retrieval dataset locally (`run_all`, then the `retrieval_*` commands).
2. Write the manifest: `uv run python -m bible_ontology.manifest --tag <tag> --build build --retrieval .cache/retrieval --out releases`. Commit `releases/<tag>.json` through a pull request and merge it. The tag must be a version tag starting with `v`, for example `v0.1.0`.
3. Stage the files on the `staging` branch of each repository with the owner's own token (a manual upload, each one approved by the owner): the shards to `gamug/bible-ontology-graph`, the retrieval files to `gamug/bible-ontology-retrieval`. For example, with the Hugging Face CLI: one `hf upload` per shard the manifest lists, so shards of unfinished sources never go up (`for p in $(python -c "import json; print(*[s['path'] for s in json.load(open('releases/<tag>.json'))['shards']])"); do hf upload gamug/bible-ontology-graph "build/$p" "$p" --repo-type dataset --revision staging; done`) and `hf upload gamug/bible-ontology-retrieval .cache/retrieval . --repo-type dataset --revision staging --include "*.parquet" "index.sqlite" "ranges.json"`. Upload only the files the manifest lists: `.cache/retrieval` also holds the row files and the `vectors/` cache, and the verification refuses any file the manifest does not list. Run the dry run (`python -m bible_ontology.publish --tag <tag> --manifest releases/<tag>.json`) on your machine with `HF_TOKEN` set before you push the tag. Create the `staging` branch first if it does not exist.
4. Optional dry run on the owner's machine, with `HF_TOKEN` set in the environment: `uv run --group publish python -m bible_ontology.publish --tag <tag> --manifest releases/<tag>.json`. It changes nothing.
5. Push the tag from the merged `master`: `git tag <tag>` and `git push origin <tag>`. The push is the approval.

## What pushing the tag does

The workflow `.github/workflows/release.yml` runs only on a pushed tag matching `v*`, never on a pull request. It has the permission `contents: write` and uses the secret `HF_TOKEN` only in the two steps that talk to Hugging Face.

1. Install with `uv sync --locked --group publish` (never the GPU packages of the `retrieval` group).
2. Dry run: the publish command without `--promote` and with `--download staged` verifies every staged file of both repositories against the manifest (bytes, SHA-256, the manifest checks) and keeps the files.
3. SHACL: `uv run python -m bible_ontology.validate_ttl --graph staged/graph` validates the whole graph of the downloaded shards, with the ontology, against the shapes.
4. Promote: the publish command with `--promote` verifies again, on purpose (the promotion never trusts an earlier step), then merges `staging` into `main` of both repositories, and uploads `manifest.json` with the revisions filled in. It writes the filled copy to `build/release-<tag>.json`.
5. The filled manifest is attached to the GitHub release of the tag with the built-in `GITHUB_TOKEN` (`gh release upload`); the release is created if it does not exist.

Both repositories are verified before either is promoted, so a refusal changes nothing.

## After a failed run

Read the refusal lines in the log: they name the file and the reason (missing, not listed, wrong bytes or SHA-256, a shape violation). Fix the staged files or the manifest, then run the workflow again: when the manifest changed, merge a new pull request and push a new tag; when only the staged files changed, rerun the failed workflow run from GitHub. A rerun is idempotent: it promotes only what is not yet promoted. If a failure happens after one repository was promoted, the rerun finds its merge commit and continues with the other. The log never shows the token.
