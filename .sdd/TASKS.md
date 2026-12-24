# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is open and `[x]` means done. A Work Item is checked only when every task under it is checked, in the same change as its last task. Work Items added here carry the same boxes and follow the same rule.

Finished Work Items are moved to [`CHANGELOG.md`](./CHANGELOG.md) once they are complete and merged, so this file lists only active work. WI-001 to WI-032 are complete and recorded there; their task text stays in the git history.

WI-033 is the only active Work Item: the owner asked on 2026-12-24 for a very simple console chat that uses the retrieval dataset to answer Bible questions. Its tests use a small invented sample dataset and a fake encoder; the real model is never loaded by a test.

## WI-033 - Console chat over the retrieval dataset

- [ ] **Done** (checked only when every task below is checked)

This Work Item implements `FR-026`: a console chat that finds, for a typed question, the closest rows of the local retrieval dataset. It reads `.cache/retrieval` only and writes and uploads nothing.

### TASK-128 - Search the retrieval dataset

- [x] **Done**
- **Work Item:** WI-033
- **Depends on:** TASK-124 (complete, see `CHANGELOG.md`)
- **Acceptance criteria:** AC-FR026-01
- **Tier:** medium (a small module over files that exist, tested with a fake encoder)
- **Action:** Test first, with a small invented retrieval folder (a few rows per class in Parquet files with the columns `id`, `iri`, `text` and `vector`, a fixed list of 768 int8 values mostly zero, next to a `ranges.json` with the keys `dimension`, `min` and `max`; a tiny SQLite index built with `retrieval_index.write_index(target, merged, books, fingerprint)`, where `merged["names"]` maps an IRI to its kind and label) and a fake encoder that returns 768-dimension vectors and records the texts it receives. `src/bible_ontology/retrieval_search.py` defines `Retriever(folder, encoder)`: it loads each class file that exists (a class with no file is skipped), dequantises the int8 vectors with `ranges.json`, and `search(question, top)` encodes `query: ` plus the question (the prefix is added in `Retriever`, not in the encoder), returns for each class the `top` rows with the highest cosine similarity (score, id, IRI, text), highest first, and `names(question, limit)` returns the rows of the full-text index that match the words of the question (a word with a quote or an FTS operator never breaks the query; an empty question gives nothing). A missing folder, a missing `ranges.json` or a folder with no Parquet file raises a clear error. Report each open choice.
- **Test:** the fake encoder receives `query: ` plus the question; a zero vector row does not divide by zero; the nearest row of a fake class is returned first with its score; `top` limits the rows; an empty class is skipped; two classes are searched separately; a question with `"`, `*`, `AND` or `NEAR(` gives no error; an unknown name gives no row; a missing folder raises.

### TASK-129 - The console chat

- [ ] **Done**
- **Work Item:** WI-033
- **Depends on:** TASK-128
- **Acceptance criteria:** AC-FR026-01
- **Tier:** medium
- **Action:** Test first. `src/bible_ontology/chat.py` has `main(argv=None, encoder=None, input_fn=input, out=sys.stdout)`: `--retrieval` (default `.cache/retrieval`), `--top` (default 3), `--gpu` (default is the CPU), `--model-dir`. It prints a short banner (how many rows per class, that the dataset holds no verse text, how to leave), then reads questions in a loop and prints for each class the closest rows (score, the tail of the IRI, the text cut to 240 characters with `<BR>` replaced by a space) and the matching names; an empty line, `/quit` or the end of input leaves with exit code 0; a missing dataset prints one line saying which command builds it and exits 1. `OnnxEncoder` gets a `cpu` flag (no CUDA requirement, CPU provider only) and the chat adds the `retrieval` group hint when a package is missing. The README "Commands" table gets one row, and `docs/design/retrieval-dataset.md` a short "Ask the dataset" section. The last task of the work item moves WI-033 to `CHANGELOG.md`.
- **Test:** a scripted session with a fake encoder prints the rows of each class and the names, and ends on `/quit`, on an empty line and on end of input; a missing folder gives exit 1 and one line; `--top` is honoured; a long text is cut and `<BR>` removed; `--gpu` and `--model-dir` are parsed and passed to the encoder factory; the README row exists (the markdown tests).
