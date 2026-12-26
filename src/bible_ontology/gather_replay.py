"""The offline replay of the gather (FR-027, WI-037): the evidence of the 13 questions with no model and no DeepSeek call (a first run may download the embedding model files; set HF_HUB_OFFLINE=1 to forbid it).

`python -m bible_ontology.gather_replay --out <folder>` runs stages 1 to 3 of the thinking agent (the pivots, the gather,
the selection and the reads, then the evidence formatting) for each question of `validation/queries.txt` on the local
data only: the graph index, the local Bible CSV and the retrieval model. It never loads the key, never calls DeepSeek and
never opens a network connection. For each question it checks every `read` and `any_read` item of the must-reach table of
`evaluate_navigator` against the evidence (the range rule of the evaluator) and counts verses, fact chunks and the size
of the evidence in characters, so a change of the gather is measured before any real run.

With `--understanding <folder>` the gather also gets, for each question that has a `<number>.json` there (the format of
the evaluator's saved items: `about`, `names`, `topics`, `phrases` and `status`), the items of that file, validated like
a model reply (`thinking_understand.validate_items`); a bad file, or one saved after a fallback, gives the code pivots
alone. The report then holds the coverage with and without the items and says "routes measured with the supplied
items": a hand-written file measures the routes, not the model. Nothing is sent anywhere.

With `--plan <folder>` the gather gets, for each question that has a `<number>.json` there (the saved plan: `{"parts": [...]}`
and an optional `status`), the plan validated by the rules of the plan call (`thinking_plan.validate_plan`), so the plan
phase runs once per part; a bad file, or one saved after a fallback, gives the code pivots alone. The folder holds part
texts and reasons, so it must be outside the repository; the report holds only the ids and the count of plan verses of
each part. It is not combined with `--understanding`. Nothing is sent anywhere.

Where things go. `replay.json` in `--out` holds, per question, only its number, the counts, the size and, per item, the
table entry and whether it is in the evidence. The question text and the verse text are never written or printed.
`--out` must be OUTSIDE the repository, as for the evaluator. The run is cheap and deterministic: a rerun overwrites.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote

from bible_ontology import ask, thinking_answer, thinking_gather
from bible_ontology import progress as bars
from bible_ontology.bible_text import DEFAULT_PATH as DEFAULT_BIBLE
from bible_ontology.bible_text import BibleTextError, load_bible
from bible_ontology.evaluate_navigator import (
    DEFAULT_QUERIES,
    MUST_REACH,
    _inside_repository,
    _parse_only,
    _read_questions,
    check_must_reach,
    write_atomic,
)
from bible_ontology.graph_store import DEFAULT_DB, DEFAULT_ONTOLOGY, GraphStore, GraphStoreError, build_index
from bible_ontology.retrieval_rows import DEFAULT_OUT
from bible_ontology.retrieval_search import Retriever, SearchError
from bible_ontology.retrieval_vectors import DEFAULT_MODEL_DIR, OnnxEncoder, VectorError
from bible_ontology.thinking_plan import Plan, validate_plan
from bible_ontology.thinking_understand import Understanding, validate_items

ROOT = Path(__file__).resolve().parents[2]
MAX_FILE_BYTES = 64 * 1024  # a saved understanding is far smaller: four lists of at most 6 short items
MAX_PLAN_BYTES = 128 * 1024  # a saved plan holds at most 5 parts of short texts
TOKEN = "REPLAY"  # the fence token of the evidence text; only the size of the text is kept


def topics_in_facts(evidence, items) -> list[dict]:
    """For each word with a `#` of a `text` item (a graph topic id), whether it is in the fact lines of the evidence.

    Only the fact lines (`[F..]`) count: they are what the model sees of the graph. The report holds the id, no text.
    """
    facts = unquote("\n".join(line for line in evidence.text.splitlines() if line.startswith("[F")))
    return [
        {
            "item": item.describe(),
            "id": word,
            "in_facts": re.search(rf"(?<![\w#]){re.escape(word)}(?!\w)", facts) is not None,
        }
        for item in items
        if item.kind == "text"
        for word in item.values
        if "#" in word
    ]


def read_understanding(folder: Path, number: int, books) -> tuple[Understanding | None, str]:
    """The items of `<number>.json` and a label: `used`, `none` (no file), `fallback` or `rejected:<reason>`.

    The file is a saved `Understanding`: the four lists and the `status`. The lists go through the item validation of a
    model reply; a status that is not `ok` is the fallback of that run. No file text is kept in the label.
    """
    path = folder / f"{number}.json"
    if not path.is_file():
        return None, "none"
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None, "rejected:size"  # never read whole
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None, "rejected:json"
    if not isinstance(data, dict):
        return None, "rejected:json"
    status = data.pop("status", "ok")
    if not isinstance(status, str) or status.startswith("fallback"):
        return None, "fallback"
    checked = validate_items(data, books)
    if checked.status != "ok":
        return None, f"rejected:{checked.status.removeprefix('fallback:')}"
    return checked, "used"


def read_plan(folder: Path, number: int, books) -> tuple[Plan | None, str]:
    """The plan of `<number>.json` and a label: `used`, `none`, `fallback` or `rejected:<reason>` (as `read_understanding`).

    The file is a saved plan: the `parts` list and an optional `status`; the parts go through the validation of a plan
    reply. A status that is not `ok` is the fallback of that run. No file text is kept in the label.
    """
    path = folder / f"{number}.json"
    if not path.is_file():
        return None, "none"
    try:
        if path.stat().st_size > MAX_PLAN_BYTES:
            return None, "rejected:size"
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None, "rejected:json"
    if not isinstance(data, dict):
        return None, "rejected:json"
    status = data.pop("status", "ok")
    if not isinstance(status, str) or status.startswith("fallback"):
        return None, "fallback"
    checked = validate_plan(data, books)
    if checked.status != "ok":
        return None, f"rejected:{checked.status.removeprefix('fallback:')}"
    return checked, "used"


def plan_parts(gathered) -> dict[str, int]:
    """The plan verses of each part (the part id of the first route) by count: ids and numbers only."""
    parts: dict[str, int] = {}
    for verse in gathered.verses:
        if verse.model and verse.routes:
            part = verse.routes[0].partition(":")[0].rpartition(" ")[2]
            parts[part] = parts.get(part, 0) + 1
    return dict(sorted(parts.items()))


def _items(evidence, number: int, books, table) -> list[dict]:
    verdict = check_must_reach(number, "", evidence.verse_refs, (), stop_reason="answer", books=books, table=table)
    return [
        {"item": row["item"], "in_evidence": row["in_evidence"]} for row in verdict["items"] if "in_evidence" in row
    ]


def question_row(number: int, gathered, evidence, books, table, layers=None) -> dict:
    """One report row: counts, size and, per read or any_read item, whether it is in the evidence. No text.

    `in_evidence` is the evidence with round 2; `in_round_one` is the same check on the round 1 verses alone.
    """
    verdict = check_must_reach(number, "", evidence.verse_refs, (), stop_reason="answer", books=books, table=table)
    first = tuple(v.reference for v in gathered.verses if not v.round_two and not v.model)
    before = check_must_reach(number, "", first, (), stop_reason="answer", books=books, table=table)
    reached = {row["item"]: row["in_evidence"] for row in before["items"] if "in_evidence" in row}
    items = [
        {"item": row["item"], "in_evidence": row["in_evidence"], "in_round_one": reached.get(row["item"], False)}
        for row in verdict["items"]
        if "in_evidence" in row
    ]
    bare = thinking_answer.build_evidence(gathered, TOKEN, layers, unrouted_first=False)  # without rule 2 (design 6)
    return {
        "question_number": number,
        "verses": evidence.verse_count,
        "round_two_verses": sum(v.round_two for v in gathered.verses),
        "model_verses": sum(v.model for v in gathered.verses),
        "facts": evidence.fact_count,
        "evidence_chars": len(evidence.text),
        "read_calls": dict(gathered.counts).get("read_verses", 0),
        "notes": len(gathered.notes),
        "items": items,
        "topics": topics_in_facts(evidence, table[number]),
        "unrouted_dropped": evidence.filter_row["reasons"]["unrouted"]["count"],
        "facts_without_rule2": bare.fact_count,
        "items_without_rule2": _items(bare, number, books, table),
        "topics_without_rule2": topics_in_facts(bare, table[number]),
    }


def format_table(rows: list[dict]) -> str:
    lines = ["Q    verses  facts   chars  reach  round1  missing"]
    for row in rows:
        met = sum(item["in_evidence"] for item in row["items"])
        missing = "; ".join(item["item"].removeprefix("read ") for item in row["items"] if not item["in_evidence"])
        first = sum(item["in_round_one"] for item in row["items"])
        line = (
            f"Q{row['question_number']:02d}  {row['verses']:6d}  {row['facts']:5d}  {row['evidence_chars']:6d}  "
            f"reach {met}/{len(row['items'])}  r1 {first}/{len(row['items'])}  {missing or '-'}"
        )
        lost = "; ".join(f"topic {t['id']} not in the facts" for t in row.get("topics", ()) if not t["in_facts"])
        if row.get("understanding") == "used":
            without = sum(item["in_evidence"] for item in row["items_without"])
            line += f"  [items used; reach {without}/{len(row['items'])} without]"
        elif row.get("understanding", "none") != "none":
            line += f"  [{row['understanding']}]"
        lines.append(f"{line}  {lost}" if lost else line)
    return "\n".join(lines)


def build_report(rows: list[dict]) -> dict:
    items = [item for row in rows for item in row["items"]]
    report = {
        "questions": rows,
        "totals": {
            "questions": len(rows),
            "items": len(items),
            "items_in_evidence": sum(item["in_evidence"] for item in items),
            "items_in_round_one": sum(item["in_round_one"] for item in items),
            "largest_evidence_chars": max((row["evidence_chars"] for row in rows), default=0),
            "unrouted_dropped": sum(row["unrouted_dropped"] for row in rows),
            "items_in_evidence_without_rule2": sum(
                item["in_evidence"] for row in rows for item in row["items_without_rule2"]
            ),
        },
    }
    if any("understanding" in row for row in rows):
        report["totals"]["items_in_evidence_without"] = sum(
            item["in_evidence"] for row in rows for item in row.get("items_without", row["items"])
        )
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.gather_replay",
        description="Replay the gather of the thinking agent for the 13 questions: no model, no DeepSeek call.",
    )
    parser.add_argument("--queries", default=str(DEFAULT_QUERIES), help="the questions, one per line (never committed)")
    parser.add_argument("--out", required=True, help="the report folder; it must be outside the repository")
    parser.add_argument("--only", help="1-based question numbers to replay, for example 2,5")
    parser.add_argument("--retrieval", default=str(DEFAULT_OUT), help="the folder of the retrieval dataset")
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--index", default=str(DEFAULT_DB), help="the SQLite graph index (written here)")
    parser.add_argument("--bible", default=str(DEFAULT_BIBLE), help="the local Bible CSV file (never committed)")
    parser.add_argument("--gpu", action="store_true", help="encode the questions on CUDA (default: CPU)")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="the folder of the model files")
    parser.add_argument(
        "--understanding",
        help="a folder of <number>.json files of saved model items; adds them to the gather (no model call)",
    )
    parser.add_argument(
        "--plan",
        help="a folder (outside the repository) of <number>.json saved plans; runs the plan phase per part (no model call)",
    )
    parser.add_argument(
        "--same-label-seed",
        action="store_true",
        help="measure only: also seed the search topic of the same label as a bridged person (design section 3.4)",
    )
    parser.add_argument("--no-progress", action="store_true", help="no progress bar")
    return parser


def main(argv=None, *, retriever=None, make_encoder=None, out=None, table=None) -> int:
    args = _parser().parse_args(argv)
    out = out if out is not None else sys.stdout
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not hold Hebrew or Greek labels
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    table = table if table is not None else MUST_REACH
    out_dir = Path(args.out)
    if _inside_repository(out_dir):
        print(
            f"replay: --out {args.out} is inside the repository; use a folder outside the repository", file=sys.stderr
        )
        return 2
    try:
        questions = _read_questions(Path(args.queries))
    except (OSError, UnicodeDecodeError) as error:
        print(f"replay: the queries file {args.queries} cannot be read ({type(error).__name__})", file=sys.stderr)
        return 2
    if len(questions) != len(table):
        print(
            f"replay: the file holds {len(questions)} questions and the must-reach table {len(table)}", file=sys.stderr
        )
        return 2
    try:
        numbers = _parse_only(args.only, len(questions))
    except ValueError as error:
        print(f"replay: {error}", file=sys.stderr)
        return 2
    supplied = Path(args.understanding) if args.understanding else None
    if supplied is not None and not supplied.is_dir():
        print(f"replay: the understanding folder {args.understanding} does not exist", file=sys.stderr)
        return 2
    planned = Path(args.plan) if args.plan else None
    if planned is not None and supplied is not None:
        print("replay: pass --plan or --understanding, not both", file=sys.stderr)
        return 2
    if planned is not None and _inside_repository(planned):
        print(
            f"replay: --plan {args.plan} is inside the repository; use a folder outside the repository", file=sys.stderr
        )
        return 2
    if planned is not None and not planned.is_dir():
        print(f"replay: the plan folder {args.plan} does not exist", file=sys.stderr)
        return 2
    load_model = retriever is None
    if retriever is None:
        try:
            retriever = Retriever(args.retrieval, None)
        except SearchError as error:
            print(f"replay: {error}; {ask.BUILD_HINT}", file=sys.stderr)
            return 2
    index = Path(args.index)
    bars.enable(sys.stderr.isatty() and not args.no_progress)
    try:
        parsed = build_index(Path(args.build), index, Path(args.ontology), progress=not args.no_progress)
        store = GraphStore(index)
    except (GraphStoreError, OSError) as error:
        print(f"replay: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("replay: interrupted; run it again", file=sys.stderr)
        return 130
    try:
        thinking_gather.SAME_LABEL_SEED = args.same_label_seed  # the replay's own switch, reset when it ends
        try:
            bible = load_bible(Path(args.bible))
        except BibleTextError as error:
            print(f"replay: {error}; put the Bible CSV there or pass --bible", file=sys.stderr)
            return 2
        if load_model:
            make_encoder = make_encoder or (lambda model_dir, cpu: OnnxEncoder(model_dir, cpu=cpu))
            try:
                retriever.encoder = make_encoder(args.model_dir, not args.gpu)
            except VectorError as error:
                print(f"replay: {error}", file=sys.stderr)
                return 1
        out_dir.mkdir(parents=True, exist_ok=True)
        print(
            f"Graph index: {index}: {parsed} shards parsed; {len(bible)} verses loaded. Offline: no model call.",
            file=out,
        )
        books = ask.default_books(bible)
        rows = []
        started = time.monotonic()
        try:
            for number in bars.track(numbers, "questions", "question"):
                question = questions[number - 1]
                found = thinking_gather.question_pivots(question, books)
                session = thinking_gather.gather_session(store, bible, retriever)
                if planned is not None:
                    items, label = read_plan(planned, number, books)
                else:
                    items, label = read_understanding(supplied, number, books) if supplied else (None, "")
                gathered = thinking_gather.gather(found, session, retriever, question=question, understanding=items)
                layers = thinking_answer.plan_layers(items)
                evidence = thinking_answer.build_evidence(gathered, TOKEN, layers)
                row = question_row(number, gathered, evidence, books, table, layers)
                if supplied is not None or planned is not None:
                    row["understanding"] = label
                if items is not None and planned is not None:
                    row["parts"] = plan_parts(gathered)
                if items is not None:  # the same question on the code pivots alone, for the coverage without the items
                    plain = thinking_gather.gather(
                        found, thinking_gather.gather_session(store, bible, retriever), retriever, question=question
                    )
                    row["items_without"] = question_row(
                        number, plain, thinking_answer.build_evidence(plain, TOKEN), books, table
                    )["items"]
                rows.append(row)
        except KeyboardInterrupt:
            print("replay: interrupted; nothing was written, run it again", file=sys.stderr)
            return 130
        report = build_report(rows)
        report["elapsed_seconds"] = round(time.monotonic() - started, 1)
        write_atomic(out_dir / "replay.json", report)
        totals = report["totals"]
        print(format_table(rows), file=out)
        if supplied is not None or planned is not None:
            what = "the supplied plan" if planned is not None else "the supplied items"
            print(
                f"{totals['items_in_evidence']} of {totals['items']} must-reach items in the evidence with {what}, "
                f"{totals['items_in_evidence_without']} without it: routes measured with {what} (no model was called)",
                file=out,
            )
        print(
            f"{totals['unrouted_dropped']} unrouted facts dropped; {totals['items_in_evidence_without_rule2']} of "
            f"{totals['items']} must-reach items in the evidence without that rule",
            file=out,
        )
        print(
            f"{totals['items_in_evidence']} of {totals['items']} must-reach items in the evidence "
            f"({totals['items_in_round_one']} after round 1); "
            f"largest evidence {totals['largest_evidence_chars']} characters; report in {out_dir / 'replay.json'}",
            file=out,
        )
        return 0
    finally:
        thinking_gather.SAME_LABEL_SEED = False
        store.close()


if __name__ == "__main__":
    sys.exit(main())
