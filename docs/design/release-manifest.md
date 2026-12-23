# The release manifest

This note describes the release manifest that `FR-018` requires, as ADR-034 decided it. The manifest is a JSON file, `releases/<tag>.json`, built by `python -m bible_ontology.manifest --tag <tag> --build build --out releases`. The upload to Hugging Face and the dataset revision belong to WI-025, not to this command.

## Layout

The file is written with sorted keys, one space of indent and a final newline, so a rerun on the same inputs is byte-identical. It holds these keys:

- `tag`: the tag given on the command line.
- `datasetId`, `consumerAdvice` and `numbering`: taken from `releases/metadata.toml`, which is kept by hand. `numbering` has one note per source of `sources.toml`.
- `datasetRevision`: always `null` for now. The key is present on purpose, so a consumer never reads a missing key as a published revision. WI-025 decides how the revision is recorded after the upload.
- `risks`: the accepted risks of `releases/metadata.toml`, each naming a source or `all`.
- `sources`: one record per source of `sources.toml` (name, version, licence, attribution, source URL, change note, input file hashes) and `triples`, the sum of the triple counts of its shards. A source with no shard has `0` and passes `check`: `adr-034` refuses a source missing from the manifest, not one without shards, so a release of a partial build is possible and its source records show `0`.
- `shards`: one record per `<source>/<kind>-<NNNN>.ttl` of the build folder, with path, bytes, SHA-256, triple count and whether an AI wrote it.
- `totalTriples`: the sum of all shard counts.

## The count sidecar

Counting triples parses every shard, which takes minutes on the real build. The counts are kept in `<build>/<source>.triples.json`, one entry per shard with its SHA-256, the rdflib version and the count. A count is reused while the hash and the rdflib version are unchanged, so a rerun or a resumed run only parses the shards that changed. The sidecar is written through a temporary file that is renamed at the end. The build folder is not committed.

## The check

`check(manifest, build)` raises `ManifestError` when any of these holds:

- a source of `sources.toml` is missing from the manifest;
- a source has no licence or no attribution;
- a shard hash does not match its file under the build folder (skipped when no build folder is given, which is how the committed manifests are checked);
- a source count or the total is not the sum of its shards;
- the `datasetRevision` key is absent. A `null` value is allowed.

The command runs the check before it writes, so a refused manifest leaves no file. The file is written to a temporary name and renamed, so a stop leaves no half file.

## Tags

A tag becomes a file name, so it may hold only letters, digits, `.`, `_` and `-`, and may not start with a dot. No other format is imposed.

## Tests

`tests/test_manifest_build.py` builds small invented build folders. Another test checks that every manifest committed under `releases/` passes `check`; it passes with no file committed.
