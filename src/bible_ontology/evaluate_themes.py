"""The owner's theme file, the deep-theme report and the precision check (FR-027, TASK-170, design `grag-church.md` 15).

The owner keeps, outside git, `validation/themes.json`: JSON keyed by question number, each question with its `themes`,
each theme with an `id`, a `label` and its `items` (a verse reference, Spanish or English form, or a graph node id).
This module parses it (a malformed file is refused with a message that names the question, the field and the theme id,
and never echoes a label or an item), measures a run against it and prints the report. The report is APART from the
pass rule of `evaluate_navigator` (the must-reach items, the stop reason, the citations), which it never changes; the
precision threshold 0.5 is a REVIEW RULE line, never a gate: nothing here changes an exit status.

Four measures per question and in total (ids and counts only, never a label, an item or any text):

- recall: an owner theme is matched by a plan theme when the chunks tagged with that plan theme reach at least one of
  its items (a verse item is reached when every verse of it is in those chunks, the range rule of the pass rule; a node
  id is reached when a tagged chunk is that node);
- evidence coverage: per owner theme, how many items are in the evidence and how many are cited in a theme section;
- literal safety: every must-reach item that the plan-less gather reaches is still in the evidence with the plan;
- stated gaps: the plan themes the answer marks `not-found`, and whether some owner theme is matched by that theme.

Precision (design 15.3): the share of the plan's underlying themes that match some owner theme, and for information the
share of theme-tagged verses that are items of any owner theme.

`python -m bible_ontology.evaluate_themes --plans <folder> --out <folder>` is the offline entry point: it reads
hand-written plan files `<folder>/plan/<number>.json` (the format the evaluator saves), runs the gather per question
with the plan and without it, and reports; no model is called and nothing is sent. `--runs <folder>` reports from the
run files an evaluator run saved instead.
"""

import argparse
import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from bible_ontology import ask, thinking_answer, thinking_gather
from bible_ontology import progress as bars
from bible_ontology.bible_text import DEFAULT_PATH as DEFAULT_BIBLE
from bible_ontology.bible_text import BibleTextError, load_bible
from bible_ontology.evaluate_navigator import (
    DEFAULT_QUERIES,
    DEFAULT_THEMES,
    MUST_REACH,
    _inside_repository,
    _parse_only,
    _read_questions,
    check_must_reach,
    write_atomic,
)
from bible_ontology.gather_replay import read_plan
from bible_ontology.grag_agent import parse_references
from bible_ontology.graph_store import DEFAULT_DB, DEFAULT_ONTOLOGY, GraphStore, GraphStoreError, build_index
from bible_ontology.retrieval_rows import DEFAULT_OUT
from bible_ontology.retrieval_search import Retriever, SearchError
from bible_ontology.retrieval_vectors import DEFAULT_MODEL_DIR, OnnxEncoder, VectorError

PRECISION_REVIEW_THRESHOLD = 0.5  # a review rule (decision 9), never a gate
MAX_ID_CHARS = 24
MAX_FILE_BYTES = 4 * 1024 * 1024
TOKEN = "THEMES"  # the fence token of the evidence text; only the references and the tags are kept
_SAFE_ID = re.compile(rf"[A-Za-z0-9_.-]{{1,{MAX_ID_CHARS}}}\Z")
_SAFE_FIELD = re.compile(r"[A-Za-z_]{1,24}\Z")
THEME_KEYS = frozenset({"id", "label", "items"})


class ThemeFileError(Exception):
    """A malformed theme file; the message names the problem, the question number and the field, never a label or item."""


@dataclass(frozen=True)
class OwnerTheme:
    id: str
    items: tuple[str, ...]


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    keys = [key for key, _ in pairs]
    for key in keys:
        if keys.count(key) > 1:
            named = f"question {key}" if key.isdigit() and len(key) <= 4 else "a key"
            raise ThemeFileError(f"the theme file repeats {named}")
    return dict(pairs)


def _name(value: object) -> str:
    """A field name in a message only when it is a plain word: an unknown key could be text."""
    return f"'{value}'" if isinstance(value, str) and _SAFE_FIELD.match(value) else "an unexpected field"


def _theme(raw: object, where: str, position: int, seen: set[str], books: Mapping[str, int]) -> OwnerTheme:
    label = f"{where}: theme #{position}"
    if not isinstance(raw, dict):
        raise ThemeFileError(f"{label} must be an object with id, label and items")
    for key in raw:
        if key not in THEME_KEYS:
            raise ThemeFileError(f"{label} has {_name(key)}; only id, label and items are allowed")
    for field in ("id", "label", "items"):
        if field not in raw:
            raise ThemeFileError(f"{label} has no field '{field}'")
    identifier = raw["id"]
    if not isinstance(identifier, str) or not _SAFE_ID.match(identifier):
        raise ThemeFileError(f"{label}: field 'id' must be a short string of letters, digits, '_', '-' or '.'")
    label = f"{where}: theme {identifier}"
    if identifier in seen:
        raise ThemeFileError(f"{label}: field 'id' is repeated in this question")
    seen.add(identifier)
    if not isinstance(raw["label"], str) or not raw["label"].strip():
        raise ThemeFileError(f"{label}: field 'label' must be a non-empty string")
    items = raw["items"]
    if not isinstance(items, list) or not items:
        raise ThemeFileError(f"{label}: field 'items' must be a non-empty list")
    kept = []
    for number, item in enumerate(items, 1):
        if not isinstance(item, str) or not item.strip():
            raise ThemeFileError(f"{label}: field 'items', item #{number} must be a non-empty string")
        item = item.strip()
        if not parse_references(item, books) and (not item.isprintable() or re.search(r"\s", item)):
            raise ThemeFileError(
                f"{label}: field 'items', item #{number} is neither a verse reference nor a node id (no spaces)"
            )
        kept.append(item)
    return OwnerTheme(identifier, tuple(kept))


def load_themes_from_data(data: object, books: Mapping[str, int], count: int | None = None) -> dict[int, tuple]:
    if not isinstance(data, dict) or not data:
        raise ThemeFileError("the theme file must be a JSON object keyed by question number")
    parsed: dict[int, tuple[OwnerTheme, ...]] = {}
    for key, question in data.items():
        if not (isinstance(key, str) and key.isdigit() and len(key) <= 4 and int(key) >= 1):
            raise ThemeFileError("a key of the theme file is not a question number (1, 2, 3, ...)")
        number = int(key)
        if count is not None and number > count:
            raise ThemeFileError(f"question {number}: there are only {count} questions")
        where = f"question {number}"
        if not isinstance(question, dict):
            raise ThemeFileError(f"{where} must be an object with the field 'themes'")
        for field in question:
            if field != "themes":
                raise ThemeFileError(f"{where} has {_name(field)}; only 'themes' is allowed")
        themes = question.get("themes")
        if not isinstance(themes, list) or not themes:
            raise ThemeFileError(f"{where}: field 'themes' must be a non-empty list")
        seen: set[str] = set()
        parsed[number] = tuple(_theme(raw, where, position, seen, books) for position, raw in enumerate(themes, 1))
    return parsed


def load_themes(path: Path, books: Mapping[str, int], count: int | None = None) -> dict[int, tuple] | None:
    """The owner themes by question number; None when the file does not exist; `ThemeFileError` when it is malformed."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ThemeFileError("the theme file is too large")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ThemeFileError(f"the theme file cannot be read ({type(error).__name__})") from None
    try:
        data = json.loads(text, object_pairs_hook=_pairs)
    except json.JSONDecodeError as error:
        raise ThemeFileError(f"the theme file is not valid JSON (line {error.lineno}, column {error.colno})") from None
    except RecursionError:
        raise ThemeFileError("the theme file is nested too deeply") from None
    return load_themes_from_data(data, books, count)


# --- what one run gives the measures


@dataclass(frozen=True)
class ChunkView:
    id: str
    references: tuple[str, ...]  # verse references of a run, or the node id of a fact
    serves: tuple[str, ...]  # the plan part ids the chunk is tagged with


@dataclass(frozen=True)
class RunView:
    """One question's evidence and answer structure, as ids and references only."""

    number: int
    plan: tuple[tuple[str, str], ...]  # (part id, layer) of an `ok` plan; empty with no plan
    chunks: tuple[ChunkView, ...]
    evidence_references: tuple[str, ...]  # the verse references of the evidence
    plain_references: tuple[str, ...] | None = None  # the evidence of the plan-less gather; None when not measured
    cited: Mapping[str, tuple[str, ...]] | None = None  # theme part id -> chunk ids cited there; None offline
    coverage: Mapping[str, str] | None = None  # part id -> supported | partial | not-found | unknown; None offline


def view_from_record(record: Mapping) -> RunView:
    """A view from a saved run file; a file of an older format gives a view with the missing fields None or empty."""
    evidence = record.get("evidence") or {}
    tags = evidence.get("chunk_parts") or {}
    chunks = tuple(
        ChunkView(str(c["id"]), tuple(c.get("references", ())), tuple(tags.get(c["id"], ())))
        for c in evidence.get("chunks", ())
    )
    parts = (record.get("understanding") or {}).get("parts") or ()
    plan = tuple((str(p["id"]), str(p["layer"])) for p in parts)
    section = record.get("evidence_section")
    cited = (
        {str(p["part"]): tuple(p.get("cited", ())) for p in section.get("parts", ()) if p.get("layer") == "underlying"}
        if isinstance(section, dict)
        else None
    )
    coverage = record.get("coverage")
    plain = record.get("plain_references")
    return RunView(
        int(record.get("question_number", 0)),
        plan,
        chunks,
        tuple(evidence.get("references", ())),
        tuple(plain) if plain is not None else None,
        cited,
        {str(k): str(v) for k, v in coverage} if coverage is not None else None,
    )


def view_from_evidence(number: int, plan: object, evidence, plain=None) -> RunView:
    """A view from an offline gather: the evidence with the plan (`build_evidence`) and the one without it."""
    refs = {row["id"]: tuple(row["references"]) for row in evidence.trace}
    chunks = tuple(ChunkView(c.id, refs.get(c.id, ()), tuple(c.serves)) for c in evidence.chunks)
    parts = thinking_answer.plan_parts(plan)
    return RunView(
        number,
        tuple((str(p.id), str(p.layer)) for p in parts),
        chunks,
        tuple(evidence.verse_refs),
        tuple(plain.verse_refs) if plain is not None else None,
    )


# --- the measures


class _Reach:
    """What a set of references reaches: the verse range rule of the pass rule, and exact node ids."""

    def __init__(self, references: Sequence[str], books: Mapping[str, int]) -> None:
        self.books = books
        self.verses = [r for r in references if parse_references(r, books)]
        self.nodes = {r for r in references if r not in self.verses}

    def has(self, item: str) -> bool:
        if parse_references(item, self.books):
            return not ask.check_citations(item, self.verses, self.books)
        return item in self.nodes


def _verse_ordinals(references: Sequence[str], books: Mapping[str, int]) -> set[int]:
    return {first for ref in references for first, last in parse_references(ref, books) if first == last}


def must_reach_reacher(number: int, table, books) -> Callable[[Sequence[str]], set[int]]:
    """The numbers (1-based, in table order) of the must-reach items that a list of references reaches."""

    def reached(references: Sequence[str]) -> set[int]:
        verdict = check_must_reach(number, "", references, (), stop_reason="answer", books=books, table=table)
        return {number for number, row in enumerate(verdict["items"], 1) if row.get("in_evidence")}

    return reached


def question_report(
    view: RunView,
    owner: Sequence[OwnerTheme],
    books: Mapping[str, int],
    reached: Callable[[Sequence[str]], set[int]] | None = None,
) -> dict:
    themes = [pid for pid, layer in view.plan if layer == "underlying"]
    by_id = {c.id: c for c in view.chunks}
    tagged = {pid: [r for c in view.chunks if pid in c.serves for r in c.references] for pid in themes}
    reach = {pid: _Reach(refs, books) for pid, refs in tagged.items()}
    match = {pid: {t.id for t in owner if any(reach[pid].has(i) for i in t.items)} for pid in themes}
    matched_owner = [t.id for t in owner if any(t.id in found for found in match.values())]
    matched_plan = [pid for pid in themes if match[pid]]
    in_evidence = _Reach([*view.evidence_references, *(r for c in view.chunks for r in c.references)], books)
    cited_ids = {i for ids in (view.cited or {}).values() for i in ids}
    in_cited = _Reach([r for i in cited_ids if i in by_id for r in by_id[i].references], books)
    coverage = [
        {
            "theme": t.id,
            "items": len(t.items),
            "in_evidence": sum(in_evidence.has(i) for i in t.items),
            "cited": None if view.cited is None else sum(in_cited.has(i) for i in t.items),
        }
        for t in owner
    ]
    safety = None
    if reached is not None and view.plain_references is not None:
        base = reached(view.plain_references)
        kept = base & reached(view.evidence_references)
        safety = {"reached_without_plan": len(base), "kept": len(kept), "lost": sorted(base - kept)}
    gaps = None
    if view.coverage is not None:
        gaps = [
            {"theme": pid, "owner_theme": pid in matched_plan}
            for pid in themes
            if view.coverage.get(pid) == "not-found"
        ]
    spans = [span for t in owner for item in t.items for span in parse_references(item, books)]
    verses = _verse_ordinals([r for pid in themes for r in tagged[pid]], books)
    return {
        "question_number": view.number,
        "owner_themes": len(owner),
        "plan_themes": themes,
        "recall": {"matched": matched_owner, "of": len(owner)},
        "coverage": coverage,
        "literal_safety": safety,
        "stated_gaps": gaps,
        "precision": {
            "themes": len(themes),
            "matched": len(matched_plan),
            "tagged_verses": len(verses),
            "tagged_verses_in_items": sum(any(a <= o <= b for a, b in spans) for o in verses),
        },
    }


def build_deep_report(rows: Sequence[dict]) -> dict:
    cited_rows = [c for r in rows for c in r["coverage"] if c["cited"] is not None]
    safety = [r["literal_safety"] for r in rows if r["literal_safety"] is not None]
    gaps = [g for r in rows if r["stated_gaps"] is not None for g in r["stated_gaps"]]
    themes = sum(r["precision"]["themes"] for r in rows)
    matched = sum(r["precision"]["matched"] for r in rows)
    precision = matched / themes if themes else None
    return {
        "questions": list(rows),
        "totals": {
            "questions": len(rows),
            "owner_themes": sum(r["owner_themes"] for r in rows),
            "matched_owner_themes": sum(len(r["recall"]["matched"]) for r in rows),
            "items": sum(c["items"] for r in rows for c in r["coverage"]),
            "items_in_evidence": sum(c["in_evidence"] for r in rows for c in r["coverage"]),
            "items_cited": sum(c["cited"] for c in cited_rows),
            "items_cited_of": sum(c["items"] for c in cited_rows),
            "literal_reached_without_plan": sum(s["reached_without_plan"] for s in safety),
            "literal_kept": sum(s["kept"] for s in safety),
            "stated_gaps": len(gaps),
            "stated_gaps_owner_theme": sum(g["owner_theme"] for g in gaps),
            "plan_themes": themes,
            "matched_plan_themes": matched,
            "precision": precision,
            "tagged_verses": sum(r["precision"]["tagged_verses"] for r in rows),
            "tagged_verses_in_items": sum(r["precision"]["tagged_verses_in_items"] for r in rows),
        },
        "review_rule": {
            "threshold": PRECISION_REVIEW_THRESHOLD,
            "precision": precision,
            "review": precision is not None and precision < PRECISION_REVIEW_THRESHOLD,
        },
    }


def _row_line(row: dict) -> str:
    cover = row["coverage"]
    items = sum(c["items"] for c in cover)
    line = f"Q{row['question_number']:02d}  recall {len(row['recall']['matched'])}/{row['recall']['of']}"
    if row["recall"]["matched"]:
        line += " [" + ",".join(row["recall"]["matched"]) + "]"
    cited = [c["cited"] for c in cover if c["cited"] is not None]
    line += f"  evidence {sum(c['in_evidence'] for c in cover)}/{items}"
    line += f" cited {sum(cited)}/{items}" if cited else " cited n/a"
    safety = row["literal_safety"]
    line += (
        f"  literal {safety['kept']}/{safety['reached_without_plan']}"
        + (f" lost {','.join(map(str, safety['lost']))}" if safety["lost"] else "")
        if safety
        else "  literal n/a"
    )
    gaps = row["stated_gaps"]
    line += (
        f"  gaps {len(gaps)} (owner theme {sum(g['owner_theme'] for g in gaps)})" if gaps is not None else "  gaps n/a"
    )
    p = row["precision"]
    line += f"  precision {p['matched']}/{p['themes']}"
    return line + (f"  [{row['plan']}]" if row.get("plan") else "")


def format_deep_report(report: dict) -> str:
    lines = ["Deep-theme report (apart from the pass rule; ids and counts only):"]
    lines += [_row_line(row) for row in report["questions"]]
    t = report["totals"]
    cited = f"cited {t['items_cited']}/{t['items_cited_of']}" if t["items_cited_of"] else "cited n/a"
    safety = (
        f"literal {t['literal_kept']}/{t['literal_reached_without_plan']}"
        if t["literal_reached_without_plan"] or t["literal_kept"]
        else "literal n/a"
    )
    lines.append(
        f"total  recall {t['matched_owner_themes']}/{t['owner_themes']}  evidence {t['items_in_evidence']}/{t['items']} "
        f"{cited}  {safety}  gaps {t['stated_gaps']} (owner theme {t['stated_gaps_owner_theme']})  "
        f"precision {t['matched_plan_themes']}/{t['plan_themes']}"
    )
    lines.append(
        f"theme-tagged verses that are items of an owner theme (for information): "
        f"{t['tagged_verses_in_items']}/{t['tagged_verses']}"
    )
    rule = report["review_rule"]
    if rule["precision"] is None:
        lines.append(
            "REVIEW RULE (precision of the model's themes, threshold 0.5, never a gate): no plan theme to measure"
        )
    elif rule["review"]:
        lines.append(
            f"REVIEW RULE: precision {rule['precision']:.2f} is under 0.5: review before any default switch (lower the "
            "theme cap to 2 and tighten the prompt, design 4.7); a review rule, not a gate of the pass rule"
        )
    else:
        lines.append(
            f"REVIEW RULE (precision of the model's themes, threshold 0.5, never a gate): {rule['precision']:.2f}, "
            "at or above the threshold"
        )
    return "\n".join(lines)


def skipped_line(path: object) -> str:
    return f"Deep-theme report skipped: no theme file at {path} (the pass rule is reported as usual)"


def report_for(views: Sequence[RunView], themes: Mapping[int, tuple], books, table, labels=None) -> dict:
    """The deep report of the views whose question has owner themes; `labels` adds a short tag per question."""
    rows = []
    for view in views:
        if view.number not in themes:
            continue
        row = question_report(view, themes[view.number], books, must_reach_reacher(view.number, table, books))
        if labels and labels.get(view.number):
            row["plan"] = labels[view.number]
        rows.append(row)
    return build_deep_report(rows)


# --- the offline entry point


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.evaluate_themes",
        description="The deep-theme report offline: hand-written plan files or saved run files, no model call (FR-027).",
    )
    parser.add_argument("--queries", default=str(DEFAULT_QUERIES), help="the questions, one per line (never committed)")
    parser.add_argument("--themes", default=str(DEFAULT_THEMES), help="the owner's theme file (never committed)")
    parser.add_argument("--out", required=True, help="the report folder; it must be outside the repository")
    parser.add_argument("--plans", help="a folder (outside the repository) holding plan/<number>.json plan files")
    parser.add_argument(
        "--runs", help="a folder (outside the repository) of the run files q<number>.json of an evaluator run"
    )
    parser.add_argument("--only", help="1-based question numbers to report, for example 2,5")
    parser.add_argument("--retrieval", default=str(DEFAULT_OUT), help="the folder of the retrieval dataset")
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--index", default=str(DEFAULT_DB), help="the SQLite graph index (written here)")
    parser.add_argument("--bible", default=str(DEFAULT_BIBLE), help="the local Bible CSV file (never committed)")
    parser.add_argument("--gpu", action="store_true", help="encode the questions on CUDA (default: CPU)")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="the folder of the model files")
    parser.add_argument("--no-progress", action="store_true", help="no progress bar")
    return parser


def _fail(message: str, code: int = 2) -> int:
    print(f"themes: {message}", file=sys.stderr)
    return code


def main(argv=None, *, retriever=None, make_encoder=None, out=None, table=None) -> int:
    args = _parser().parse_args(argv)
    out = out if out is not None else sys.stdout
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    table = table if table is not None else MUST_REACH
    if bool(args.plans) == bool(args.runs):
        return _fail("pass exactly one of --plans (hand-written plan files) or --runs (saved run files)")
    out_dir = Path(args.out)
    folder = Path(args.plans or args.runs)
    for name, path in (("--out", out_dir), ("--plans" if args.plans else "--runs", folder)):
        if _inside_repository(path):
            return _fail(f"{name} {path} is inside the repository; use a folder outside the repository")
    if not folder.is_dir():
        return _fail(f"the folder {folder} does not exist")
    try:
        numbers = _parse_only(args.only, len(table))
    except ValueError as error:
        return _fail(str(error))
    try:
        bible = load_bible(Path(args.bible))
    except BibleTextError as error:
        return _fail(f"{error}; put the Bible CSV there or pass --bible")
    books = ask.default_books(bible)
    try:
        themes = load_themes(Path(args.themes), books, len(table))
    except ThemeFileError as error:
        return _fail(str(error))
    if themes is None:
        print(skipped_line(args.themes), file=out)
        return 0
    print("Offline: no model call, nothing is sent.", file=out)
    if args.runs:
        views, labels = _views_from_runs(folder, numbers)
    else:
        result = _views_from_plans(args, folder / "plan", numbers, bible, books, retriever, make_encoder, out)
        if isinstance(result, int):
            return result
        views, labels = result
    report = report_for(views, themes, books, table, labels)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_atomic(out_dir / "deep_themes.json", report)
    print(format_deep_report(report), file=out)
    return 0


def _views_from_runs(folder: Path, numbers: Sequence[int]):
    views, labels = [], {}
    for number in numbers:
        path = folder / f"q{number:02d}.json"
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            labels[number] = "no run file"
            continue
        if isinstance(record, dict) and record.get("agent") == "thinking" and record.get("complete") is True:
            views.append(view_from_record(record))
    return views, labels


def _views_from_plans(args, plans: Path, numbers, bible, books, retriever, make_encoder, out):
    try:
        questions = _read_questions(Path(args.queries))
    except (OSError, UnicodeDecodeError) as error:
        return _fail(f"the queries file {args.queries} cannot be read ({type(error).__name__})")
    load_model = retriever is None
    if retriever is None:
        try:
            retriever = Retriever(args.retrieval, None)
        except SearchError as error:
            return _fail(f"{error}; {ask.BUILD_HINT}")
    index = Path(args.index)
    bars.enable(sys.stderr.isatty() and not args.no_progress)
    try:
        parsed = build_index(Path(args.build), index, Path(args.ontology), progress=not args.no_progress)
        store = GraphStore(index)
    except (GraphStoreError, OSError) as error:
        return _fail(str(error))
    except KeyboardInterrupt:
        return _fail("interrupted; run it again", 130)
    try:
        if load_model:
            make_encoder = make_encoder or (lambda model_dir, cpu: OnnxEncoder(model_dir, cpu=cpu))
            try:
                retriever.encoder = make_encoder(args.model_dir, not args.gpu)
            except VectorError as error:
                return _fail(str(error), 1)
        print(f"Graph index: {index}: {parsed} shards parsed; {len(bible)} verses loaded.", file=out)
        views, labels = [], {}
        try:
            for number in bars.track(numbers, "questions", "question"):
                question = questions[number - 1]
                found = thinking_gather.question_pivots(question, books)
                plan, label = read_plan(plans, number, books)
                labels[number] = f"plan {label}"
                gathered = thinking_gather.gather(
                    found, thinking_gather.gather_session(store, bible, retriever), retriever,
                    question=question, understanding=plan,
                )  # fmt: skip
                evidence = thinking_answer.build_evidence(gathered, TOKEN, thinking_answer.plan_layers(plan))
                plain = thinking_gather.gather(
                    found, thinking_gather.gather_session(store, bible, retriever), retriever, question=question
                )
                views.append(
                    view_from_evidence(number, plan, evidence, thinking_answer.build_evidence(plain, TOKEN, None))
                )
        except KeyboardInterrupt:
            return _fail("interrupted; nothing was written, run it again", 130)
        return views, labels
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
