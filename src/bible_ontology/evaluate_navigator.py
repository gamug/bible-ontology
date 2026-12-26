"""The evaluation run of the question-answering agents over the owner's 13 questions (FR-027, adr-038, adr-039, WI-036).

`python -m bible_ontology.evaluate_navigator --out <folder> --yes-send-to-deepseek` runs each question of
`validation/queries.txt` exactly as `ask --agent thinking` (the default here) or `ask --agent navigator` does and
writes ONE run file per question (JSON, UTF-8) into `--out`. Code checks the stop reason (only `answer` can pass), the
citation rule (every reference of the answer is in the evidence or was read) and the must-reach table of
`docs/design/grag-navigator.md` section 7 (each `read` item reports "in evidence" and "cited" apart: a gather miss is
not a thinking miss); the owner judges answer quality.

Where things go. The run files hold the question text and the model's ANSWER text, which may quote verses: they go
only to the run folder, which must be OUTSIDE the repository (checked by resolving the path, `..` and links). Otherwise
they hold references, counts, ids, routes, the usage and the elapsed time, and never the thinking text, the prompt, the verse text or the key. Everything the question, the graph
facts and the verse text of the agent send goes to DeepSeek (one call per question for `thinking`, adr-039; several
model turns for `navigator`, adr-038); the flag `--yes-send-to-deepseek` is required for any real call. The key is
loaded by `disambiguate.load_key` and never printed. The run is idempotent and resumable: a question whose run file
is complete is skipped unless `--force`, a failed question gets no run file, and every file is written atomically.
The thinking path imports no Strands; the navigator path imports it only when selected.
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from bible_ontology import (
    ask,
    clarify,
    cost_guard,
    disambiguate,
    evidence_section,
    thinking_answer,
    thinking_gather,
    thinking_plan,
)
from bible_ontology import progress as bars
from bible_ontology.bible_text import DEFAULT_PATH as DEFAULT_BIBLE
from bible_ontology.bible_text import BibleTextError, load_bible
from bible_ontology.grag_agent import parse_references
from bible_ontology.graph_store import DEFAULT_DB, DEFAULT_ONTOLOGY, GraphStore, GraphStoreError, build_index
from bible_ontology.navigator_tools import MAX_CALLS, MAX_INPUT_TOKENS, MAX_VERSES, Session
from bible_ontology.retrieval_rows import DEFAULT_OUT
from bible_ontology.retrieval_search import Retriever, SearchError
from bible_ontology.retrieval_vectors import DEFAULT_MODEL_DIR, OnnxEncoder, VectorError

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_QUERIES = ROOT / "validation" / "queries.txt"
DEFAULT_THEMES = ROOT / "validation" / "themes.json"  # the owner's theme file, untracked (design 15.1)
PASS_LINE = "at least 10 of 13 pass: propose the default switch as a later Work Item (not done here)"
EVAL_WARNINGS = {
    "thinking": (
        "Warning: every question is sent to DeepSeek in two calls (adr-039): first the question alone, then the "
        "question with the graph facts and the verse text found for it; a third small call (the part texts and up to "
        "12 graph topic labels, no verse text) is made only when nothing is found or a literal part is not found "
        "(--no-clarify skips it), and the cost guard allows at most three requests and 0.08 US dollars per question. "
        "The run files go to --out, outside the repository, and may quote verses; the saved understanding items, "
        "plans and clarifications go to --out/understanding, --out/plan and --out/clarify."
    ),
    "thinking-off": (
        "Warning: every question, the graph facts and the verse text found for it are sent to DeepSeek in one call per "
        "question, with no understanding call (--no-understanding, adr-039). The run files go to --out, outside the "
        "repository, and may quote verses."
    ),
    "navigator": (
        "Warning: every question, the graph facts and the verse text the agent reads are sent to DeepSeek over several "
        "model turns (adr-038). The run files go to --out, outside the repository, and may quote verses."
    ),
}
UNDERSTAND_INPUT_TOKENS = 800  # the fixed plan prompt and a question of up to 1,000 characters (design 4.6)
PROMPT_ALLOWANCE_TOKENS = 3_000  # the fixed system prompt and the question, on top of the evidence cap (a bound)
OUTPUT_TOKENS = 2_000  # per navigator question, for the estimate only
NAVIGATOR_PRICE_MODEL = "deepseek-flash"  # navigator_strands.NAVIGATOR_MODEL, not imported: it would load Strands
MODELS = {"thinking": (thinking_answer.THINKING_MODEL, "deepseek-v4-pro"), "navigator": (NAVIGATOR_PRICE_MODEL,)}

PRICE = cost_guard.PRICE  # the one price table (read on 2026-12-24; read the prices again before a run)


def estimate_cost(questions: int, agent: str = "thinking", understanding: bool = False) -> dict:
    """The upper bound of a run: every question at its budget with no cache hit, off-peak and at peak, per model.

    thinking: the evidence cap in characters, counted as tokens, plus `PROMPT_ALLOWANCE_TOKENS` (the cap is in characters; a token is at least one
    character in the worst case) and `THINKING_MAX_TOKENS` of output, for both candidate models. navigator: the token
    budget and a fixed output allowance, for the navigator's model. With `understanding` (thinking only) the understanding
    call is added: `UNDERSTAND_INPUT_TOKENS` in and `UNDERSTAND_MAX_TOKENS` out per question, at the flash prices, on top
    of the cost of each thinking model (the `understanding` entry holds its own tokens).
    """
    if agent == "thinking":
        per_input = thinking_answer.MAX_EVIDENCE_CHARS + PROMPT_ALLOWANCE_TOKENS
        per_output = thinking_answer.THINKING_MAX_TOKENS
    else:
        per_input, per_output = MAX_INPUT_TOKENS, OUTPUT_TOKENS
    input_tokens, output_tokens = questions * per_input, questions * per_output

    def cost(table: dict) -> float:
        return (input_tokens * table["input_miss"] + output_tokens * table["output"]) / 1_000_000

    models = {
        name: {"off_peak_usd": cost(PRICE[name]["off_peak"]), "peak_usd": cost(PRICE[name]["peak"])}
        for name in MODELS[agent]
    }
    result = {
        "questions": questions,
        "agent": agent,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "models": models,
    }
    if understanding and agent == "thinking":
        model = thinking_plan.PLAN_MODEL
        extra_in = questions * UNDERSTAND_INPUT_TOKENS
        extra_out = questions * thinking_plan.plan_max_tokens()
        for key, period in (("off_peak_usd", "off_peak"), ("peak_usd", "peak")):
            table = PRICE[model][period]
            added = (extra_in * table["input_miss"] + extra_out * table["output"]) / 1_000_000
            for entry in models.values():
                entry[key] += added
        result["understanding"] = {
            "questions": questions, "model": model, "input_tokens": extra_in, "output_tokens": extra_out,
        }  # fmt: skip
    return result


# --- the must-reach table (a Manager choice, docs/design/grag-navigator.md section 7), as data


@dataclass(frozen=True)
class Item:
    """One thing a question must reach. kind: read (all), any_read (one of), text (one of, in the answer), judge."""

    kind: str
    values: tuple[str, ...]

    def describe(self) -> str:
        joiner = {"read": " and ", "any_read": " or ", "text": " or "}.get(self.kind, "")
        label = {"read": "read ", "any_read": "read ", "text": "the answer names "}.get(self.kind, "")
        return label + joiner.join(self.values)


def read(*references: str) -> Item:
    return Item("read", references)


def any_read(*references: str) -> Item:
    return Item("any_read", references)


def text(*words: str) -> Item:
    return Item("text", words)


def judge(description: str) -> Item:
    return Item("judge", (description,))


MUST_REACH: dict[int, tuple[Item, ...]] = {
    1: (read("EXO 2:10"), judge("at least two of his roles from the graph")),
    2: (read("GEN 5:23"), text("365", "trescientos sesenta y cinco")),
    3: (read("GEN 4:8", "GEN 4:16"), judge("corrects the premise (his brother Abel)")),
    4: (
        read("HEB 8:2", "HEB 9:24"),
        text("TYPES#3"),
        judge("marks the present-day meaning as interpretation"),
    ),
    5: (read("DAN 8:14"), judge("says the text gives no end date and any date is interpretation")),
    6: (read("REV 7:4"), any_read("REV 14:1", "REV 14:3")),
    7: (read("GEN 5:24", "HEB 11:5", "2KI 2:11"),),
    8: (read("MAT 26:14-15", "JHN 12:6"), text("Judas"), judge("corrects the premise to Judas Iscariot")),
    9: (read("JON 1:17"), text("Jonás", "Jonas"), judge("corrects the premise to Jonah")),
    10: (read("MAT 25:41", "JUD 1:7", "MRK 9:48"), judge("both readings are named")),
    11: (read("LUK 23:43", "LUK 23:39-42"),),
    12: (read("ECC 12:7", "ECC 9:5", "EZK 18:4", "MAT 10:28"), judge("the positions are shown")),
    13: (read("MAT 12:31-32", "MRK 3:28-30"),),
}


def _fold(value: str) -> str:
    """Lower case without accents, so `Jonás` and `JONAS` are the same word."""
    decomposed = unicodedata.normalize("NFD", value.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _has_word(folded_answer: str, word: str) -> bool:
    """The word as a whole token: `365` is not found in `1365` or `3650`; letters and digits bound a token."""
    return re.search(rf"(?<!\w){re.escape(_fold(word))}(?!\w)", folded_answer) is not None


def check_must_reach(
    number: int,
    answer: str,
    evidence_references: Sequence[str],
    unread: Sequence[str],
    *,
    stop_reason: str,
    books: dict[str, int] | None = None,
    table: dict[int, tuple[Item, ...]] | None = None,
) -> dict:
    """The verdict of one question.

    `evidence_references` is the evidence ledger of the gather (thinking) or the verses read (navigator). A `read` item
    reports `in_evidence` and `cited` apart; it is met only when both hold, and a miss says `gather` (not in the
    evidence) or `thinking` (in the evidence, not cited). Pass = `stop_reason` is `answer`, no item missed and no
    citation outside the evidence: a question that stopped on a limit never passes, however its items came out.
    """
    lookup = books if books is not None else ask._TABLE
    cited_ordinals = {o for first, last in parse_references(answer, lookup) for o in range(first, last + 1)}

    def in_evidence(reference: str) -> bool:  # the range rule of ask.check_citations
        return not ask.check_citations(reference, evidence_references, books)

    def cited(reference: str) -> bool:
        spans = parse_references(reference, lookup)
        return bool(spans) and all(o in cited_ordinals for first, last in spans for o in range(first, last + 1))

    folded = _fold(answer)
    rows = []
    for item in (table if table is not None else MUST_REACH).get(number, ()):
        row = {"item": item.describe()}
        if item.kind == "judge":
            row["status"] = "needs_owner_judgement"
        elif item.kind in ("read", "any_read"):
            combine = all if item.kind == "read" else any
            row["in_evidence"] = combine(in_evidence(v) for v in item.values)
            row["cited"] = combine(cited(v) for v in item.values)
            row["status"] = "met" if row["in_evidence"] and row["cited"] else "missed"
            if row["status"] == "missed":
                row["miss"] = "thinking" if row["in_evidence"] else "gather"
        else:
            row["status"] = "met" if any(_has_word(folded, v) for v in item.values) else "missed"
        rows.append(row)
    judgement = [row["item"] for row in rows if row["status"] == "needs_owner_judgement"]
    passed = stop_reason == "answer" and not unread and all(row["status"] != "missed" for row in rows)
    return {
        "stop_reason": stop_reason,
        "items": rows,
        "needs_owner_judgement": judgement,
        "unread_citations": list(unread),
        "passed": passed,
    }


# --- the run files, the summary and the table


def run_path(out_dir: Path, number: int) -> Path:
    return out_dir / f"q{number:02d}.json"


def write_atomic(path: Path, data: dict) -> None:
    """Write the JSON to a temporary file in the same folder, then rename it: an interrupted run leaves no partial file."""
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _load(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_complete(path: Path, number: int, agent: str | None = None) -> bool:
    """A parsed run file of this question (and of this agent, when given); a cut or foreign file is asked again."""
    data = _load(path)
    if not data or data.get("complete") is not True or data.get("question_number") != number:
        return False
    return agent is None or data.get("agent") == agent


TOTALS = ("tool_calls", "verses", "input_tokens", "completion_tokens", "reasoning_tokens", "elapsed_seconds")


def build_summary(numbers: Sequence[int], out_dir: Path, agent: str | None = None) -> dict:
    """The summary of the selected questions from their run files; a question without a complete file is `not run`."""
    rows, totals, passes = [], dict.fromkeys(TOTALS, 0), 0
    for number in numbers:
        path = run_path(out_dir, number)
        data = _load(path) if is_complete(path, number, agent) else None
        if data is None:
            rows.append({"number": number, "status": "not run"})
            continue
        usage = data.get("usage", {})
        status = "pass" if data.get("must_reach", {}).get("passed") else "fail"
        passes += status == "pass"
        row = {
            "number": number,
            "status": status,
            "tool_calls": usage.get("tool_calls") or 0,
            "verses": usage.get("verses") or 0,
            "input_tokens": usage.get("input_tokens") or 0,
            "completion_tokens": usage.get("completion_tokens") or 0,
            "reasoning_tokens": usage.get("reasoning_tokens") or 0,
            "elapsed_seconds": data.get("elapsed_seconds") or 0,
            "stop_reason": data.get("stop_reason", ""),
        }
        for key in TOTALS:
            totals[key] += row[key]
        rows.append(row)
    totals["elapsed_seconds"] = round(totals["elapsed_seconds"], 1)
    return {"questions": rows, "passes": passes, "of": len(numbers), "totals": totals}


def format_summary(summary: dict) -> str:
    lines = [
        f"{'#':>3}  {'result':<8} {'calls':>5} {'verses':>6} {'input':>8} {'output':>7} {'seconds':>7}  stop reason"
    ]
    for row in summary["questions"]:
        if row["status"] == "not run":
            lines.append(f"{row['number']:>3}  {'not run':<8}")
            continue
        lines.append(
            f"{row['number']:>3}  {row['status']:<8} {row['tool_calls']:>5} {row['verses']:>6} "
            f"{row['input_tokens']:>8} {row['completion_tokens']:>7} {row['elapsed_seconds']:>7.1f}  {row['stop_reason']}"
        )
    totals = summary["totals"]
    lines.append(
        f"total: {totals['tool_calls']} tool calls, {totals['verses']} verses, {totals['input_tokens']} input and "
        f"{totals['completion_tokens']} output tokens ({totals['reasoning_tokens']} reasoning), "
        f"{totals['elapsed_seconds']:.1f} s"
    )
    lines.append(f"passes {summary['passes']} of {summary['of']}")
    if summary["of"] == 13 and summary["passes"] >= 10:  # only when all 13 questions are selected
        lines.append(PASS_LINE)
    return "\n".join(lines)


def format_estimate(estimate: dict, agent: str) -> str:
    per_input = estimate["input_tokens"] // estimate["questions"] if estimate["questions"] else 0
    per_output = estimate["output_tokens"] // estimate["questions"] if estimate["questions"] else 0
    unit = "evidence characters counted as tokens" if agent == "thinking" else "input tokens"
    parts = "; ".join(
        f"{name}: ${cost['off_peak_usd']:.2f} off-peak, ${cost['peak_usd']:.2f} at peak"
        for name, cost in estimate["models"].items()
    )
    extra = estimate.get("understanding")
    both = (
        f" plus the understanding call ({extra['model']}, up to {extra['input_tokens'] // extra['questions']:,} input "
        f"and {extra['output_tokens'] // extra['questions']:,} output tokens per question; both calls are in the totals)"
        if extra
        else ""
    )
    return (
        f"Cost estimate (upper bound for {agent}, {estimate['questions']} questions x up to {per_input:,} {unit} and "
        f"{per_output:,} output tokens{both}, no cache hit): {parts} "
        "(prices of 2026-12-24; read the prices again before a run)"
    )


def _parse_only(value: str | None, count: int) -> list[int]:
    if not value:
        return list(range(1, count + 1))
    numbers = sorted({int(part) for part in value.split(",") if part.strip()})
    bad = [n for n in numbers if not 1 <= n <= count]
    if bad:
        raise ValueError(f"--only {', '.join(map(str, bad))}: the questions are numbered 1 to {count}")
    return numbers


def _inside_repository(path: Path) -> bool:
    resolved = path.resolve()
    return resolved == ROOT or ROOT in resolved.parents


class AgentFailed(Exception):
    """A thinking call that failed; the message is the type name of the cause only (never provider text or the key)."""


def _calls(trace, redact=None) -> list[dict]:
    """The tool calls in the file form of the trace (no verse text): the tool, arguments, counts and size."""
    return [
        {
            "tool": row["tool"],
            "arguments": row["arguments"],
            "references": len(row["references"]),
            "hits": row["hits"],
            "result_chars": row["result_chars"],
        }
        for row in ask._trace_lines(SimpleNamespace(trace=trace), for_file=True, redact=redact)
    ]


def _base_record(number: int, question: str, agent: str, answer: str, stop_reason: str) -> dict:
    return {
        "complete": True,
        "question_number": number,
        "question": question,
        "agent": agent,
        "answer": answer,
        "stop_reason": stop_reason,
    }


def navigator_record(number: int, question: str, result, books, table=None, elapsed: float = 0.0) -> dict:
    """The run file of a navigator question: the answer, the tool calls, the ledger, the budget and the verdict."""
    session = result.session
    unread = ask.check_citations(result.answer, session.read_references, books)
    record = _base_record(number, question, "navigator", result.answer, result.stop_reason)
    record |= {
        "turns": result.turns,
        "tool_calls": _calls(session.trace),
        "verses_read": list(session.read_references),
        "usage": {
            "input_tokens": session.input_tokens,
            "tool_calls": session.calls,
            "verses": session.verses_read,
            "budget": {"input_tokens": MAX_INPUT_TOKENS, "tool_calls": MAX_CALLS, "verses": MAX_VERSES},
        },
        "elapsed_seconds": round(elapsed, 1),
        "citations": {"unread": unread},
        "must_reach": check_must_reach(
            number,
            result.answer,
            session.read_references,
            unread,
            stop_reason=result.stop_reason,
            books=books,
            table=table,
        ),
    }
    return record


UNDERSTAND_COUNTS = ("about", "names", "topics", "phrases")


def understanding_record(understanding) -> dict:
    """What the run file holds about the understanding call: status, counts per key, the `about` values, usage, time.

    Never an item text (names, topics, phrases), the prompt or the reply; a transport failure is its type name only.
    `None` is a run with the call off.
    """
    if understanding is None:
        return {"status": "off"}
    record = {
        "status": understanding.status,
        "model": thinking_plan.PLAN_MODEL,
        "finish_reason": understanding.finish_reason,
        "counts": {key: len(getattr(understanding, key)) for key in UNDERSTAND_COUNTS},
        "about": list(understanding.about),
        "parts": [{"id": p.id, "layer": p.layer, "kind": p.kind} for p in getattr(understanding, "parts", ())],
        "cache_hit_tokens": understanding.cache_hit_tokens,
        "cache_miss_tokens": understanding.cache_miss_tokens,
        "completion_tokens": understanding.completion_tokens,
        "elapsed_seconds": round(understanding.elapsed, 1),
    }
    if understanding.error_type:
        record["error_type"] = understanding.error_type
    return record


def save_understanding(out_dir: Path, number: int, understanding) -> None:
    """`understanding/<number>.json`: the four lists and the status, the format `gather_replay --understanding` reads.

    The items are model output derived from the owner's private questions, so the file goes to `--out` only; no verse
    text, reply text, prompt or key. A failed call is saved too, with empty lists and its `fallback:<reason>` status.
    """
    folder = out_dir / "understanding"
    folder.mkdir(parents=True, exist_ok=True)
    data = {key: list(getattr(understanding, key)) for key in UNDERSTAND_COUNTS} | {"status": understanding.status}
    write_atomic(folder / f"{number}.json", data)


def plan_file(plan) -> dict:
    """The saved plan: the format `gather_replay --plan` reads (`parts` and `status`), the texts included."""
    parts = [
        {
            "id": p.id, "layer": p.layer, "text": p.text, "kind": p.kind, "reason": p.reason,
            "names": list(p.names), "topics": list(p.topics), "phrases": list(p.phrases),
        }
        for p in getattr(plan, "parts", ())
    ]  # fmt: skip
    return {"parts": parts, "status": plan.status}


def save_plan(out_dir: Path, number: int, plan) -> None:
    """`plan/<number>.json`: the validated plan, in `--out` only (the part texts come from the owner's questions)."""
    folder = out_dir / "plan"
    folder.mkdir(parents=True, exist_ok=True)
    write_atomic(folder / f"{number}.json", plan_file(plan))


def save_clarify(out_dir: Path, number: int, clarification) -> None:
    """`clarify/<number>.json`: the validated clarification items; `not-run` when the call did not trigger."""
    folder = out_dir / "clarify"
    folder.mkdir(parents=True, exist_ok=True)
    if clarification is None:
        data = {"status": "not-run", "source": "", "items": []}
    else:
        data = {
            "status": clarification.status,
            "source": clarification.source,
            "items": [{"question": i.question, "focus": i.focus} for i in clarification.items],
        }
    write_atomic(folder / f"{number}.json", data)


def thinking_record(
    number: int, question: str, pivots, gathered, outcome, books, table=None, elapsed: float = 0.0, understanding=None,
    related=None, plain_references=None, cost=None,
):  # fmt: skip
    """The run file of a thinking question: pivots by kind, evidence ids, kinds, references and routes, usage, time.

    Never the thinking text (only its length), the prompt, the verse text or the key.
    """
    pivot_row = ask._pivot_row(pivots, for_file=True)
    redact = ask.item_redactor(understanding)
    evidence = outcome.evidence
    usage = outcome.usage
    hit, miss = (usage.cache_hit_tokens, usage.cache_miss_tokens) if usage else (None, None)
    record = _base_record(number, question, "thinking", outcome.content, outcome.stop_reason)
    record |= {
        "finish_reason": outcome.finish_reason,
        "understanding": understanding_record(understanding),
        "pivots": {key: value for key, value in pivot_row.items() if key != "tool"},
        "tool_calls": _calls(gathered.trace, redact),
        "round_two": dict(gathered.round_two),
        "evidence": {
            "facts": evidence.fact_count,
            "verses": evidence.verse_count,
            "references": list(evidence.verse_refs),
            "chunks": [ask.file_chunk(chunk, redact) for chunk in evidence.trace],
            "filter": dict(evidence.filter_row),
            "notes": list(evidence.notes),
            "chunk_parts": {chunk.id: list(chunk.serves) for chunk in evidence.chunks},
        },
        "usage": {
            "input_tokens": (hit or 0) + (miss or 0),
            "cache_hit_tokens": hit,
            "cache_miss_tokens": miss,
            "completion_tokens": usage.completion_tokens if usage else None,
            "reasoning_tokens": usage.reasoning_tokens if usage else None,
            "reasoning_chars": outcome.reasoning_chars,
            "tool_calls": len(gathered.trace),
            "verses": evidence.verse_count,
            "model": thinking_answer.THINKING_MODEL,
            "max_tokens": thinking_answer.THINKING_MAX_TOKENS,
        },
        "elapsed_seconds": round(elapsed, 1),
        "citations": {"unread": list(outcome.unread_citations)},
        # the code-built evidence section and the related topics (TASK-168): ids, references, kinds, short routes,
        # never verse text
        "evidence_section": ask.file_section_row(outcome.section, redact) if outcome.section is not None else None,
        "related": related.row() if related is not None else None,
        # the deep-theme report reads these (TASK-170): the coverage line, the evidence of the plan-less gather
        # (references only; None without a plan) and what the calls cost against the guard
        "coverage": [list(entry) for entry in outcome.coverage],
        "plain_references": list(plain_references) if plain_references is not None else None,
        "cost": cost,
        "must_reach": check_must_reach(
            number,
            outcome.content,
            evidence.verse_refs,
            outcome.unread_citations,
            stop_reason=outcome.stop_reason,
            books=books,
            table=table,
        ),
    }
    return record


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.evaluate_navigator",
        description="Run the 13 evaluation questions through the thinking or the navigator agent (FR-027).",
    )
    parser.add_argument("--queries", default=str(DEFAULT_QUERIES), help="the questions, one per line (never committed)")
    parser.add_argument("--out", required=True, help="the run folder; it must be outside the repository")
    parser.add_argument(
        "--agent", choices=("thinking", "navigator"), default="thinking",
        help="thinking (default): gather the evidence, then one thinking call; navigator: the tool-using agent "
        "(needs `uv sync --group agent`)",
    )  # fmt: skip
    parser.add_argument("--only", help="1-based question numbers to run, for example 2,5")
    parser.add_argument("--force", action="store_true", help="ask again the questions whose run file is complete")
    parser.add_argument("--dry-run", action="store_true", help="list the questions and the plan; no model call")
    parser.add_argument(
        "--yes-send-to-deepseek", action="store_true",
        help="required for a real run: the questions, graph facts and verse text go to DeepSeek",
    )  # fmt: skip
    parser.add_argument("--language", default="es", help="the ISO 639-1 code of the answer language")
    parser.add_argument(
        "--no-understanding", action="store_true",
        help="thinking: skip the understanding call before the gather (default: one small call per question)",
    )  # fmt: skip
    parser.add_argument(
        "--no-clarify", action="store_true",
        help="thinking: no clarification call when nothing or a part is not found (the code-built list is saved)",
    )  # fmt: skip
    parser.add_argument(
        "--themes", default=str(DEFAULT_THEMES),
        help="the owner's theme file for the deep-theme report (never committed); a missing file skips the report",
    )  # fmt: skip
    parser.add_argument("--retrieval", default=str(DEFAULT_OUT), help="the folder of the retrieval dataset")
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--index", default=str(DEFAULT_DB), help="the SQLite graph index (written here)")
    parser.add_argument("--bible", default=str(DEFAULT_BIBLE), help="the local Bible CSV file (never committed)")
    parser.add_argument("--gpu", action="store_true", help="encode the questions on CUDA (default: CPU)")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="the folder of the model files")
    parser.add_argument("--no-progress", action="store_true", help="no progress bar")
    return parser


def warning_text(agent: str, understanding: bool) -> str:
    return (
        EVAL_WARNINGS["thinking" if understanding else "thinking-off"] if agent == "thinking" else EVAL_WARNINGS[agent]
    )


def _read_questions(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv=None, *, model=None, retriever=None, make_encoder=None, out=None, table=None, transport=None) -> int:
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
            f"evaluate: --out {args.out} is inside the repository; use a folder outside the repository", file=sys.stderr
        )
        return 2
    try:
        questions = _read_questions(Path(args.queries))
    except (OSError, UnicodeDecodeError) as error:
        print(f"evaluate: the queries file {args.queries} cannot be read ({type(error).__name__})", file=sys.stderr)
        return 2
    if len(questions) != len(table):
        print(
            f"evaluate: the file holds {len(questions)} questions and the must-reach table {len(table)}",
            file=sys.stderr,
        )
        return 2
    try:
        numbers = _parse_only(args.only, len(questions))
    except ValueError as error:
        print(f"evaluate: {error}", file=sys.stderr)
        return 2
    use_understanding = args.agent == "thinking" and not args.no_understanding
    estimate = format_estimate(estimate_cost(len(numbers), args.agent, use_understanding), args.agent)
    if args.dry_run:
        print(
            f"Plan: agent {args.agent}, {len(numbers)} of {len(questions)} questions, run files in {out_dir}"
            + (", with the understanding call" if use_understanding else ""),
            file=out,
        )
        for number in numbers:
            print(f"  {number}. {questions[number - 1]}", file=out)
        print(estimate, file=out)
        print("Dry run: nothing was sent and nothing was written.", file=out)
        return 0
    if not args.yes_send_to_deepseek:
        print(f"evaluate: {warning_text(args.agent, use_understanding)}", file=sys.stderr)
        print(
            "evaluate: nothing was sent; add --yes-send-to-deepseek to run, or --dry-run to see the plan",
            file=sys.stderr,
        )
        return 2
    navigator_module = None
    if args.agent == "navigator":
        try:  # imported here only: the thinking path, the pure parts and the refusals never load Strands
            from bible_ontology import navigator_strands as navigator_module
        except ImportError as error:
            hint = ask.AGENT_HINT if (error.name or "").split(".")[0] == "strands" else f"({type(error).__name__})"
            print(f"evaluate: {hint}", file=sys.stderr)
            return 2
    key = None
    if args.agent == "thinking" or model is None:
        try:
            key = disambiguate.load_key()
        except disambiguate.RunError:
            print(f"evaluate: {disambiguate.KEY_NAME} is not set in the environment or in .env", file=sys.stderr)
            return 1
    run = SimpleNamespace(
        questions=questions, numbers=numbers, out_dir=out_dir, navigator_module=navigator_module, model=model,
        key=key, transport=transport, table=table, estimate=estimate, understand=use_understanding,
    )  # fmt: skip
    return _run(args, run, retriever, make_encoder, out)


def _run(args, run, retriever, make_encoder, out) -> int:
    load_model = retriever is None
    if retriever is None:
        try:
            retriever = Retriever(args.retrieval, None)
        except SearchError as error:
            print(f"evaluate: {error}; {ask.BUILD_HINT}", file=sys.stderr)
            return 2
    index = Path(args.index)
    bars.enable(sys.stderr.isatty() and not args.no_progress)
    try:
        parsed = build_index(Path(args.build), index, Path(args.ontology), progress=not args.no_progress)
        store = GraphStore(index)
    except (GraphStoreError, OSError) as error:
        print(f"evaluate: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("evaluate: interrupted; run it again to resume", file=sys.stderr)
        return 130
    try:
        try:
            bible = load_bible(Path(args.bible))
        except BibleTextError as error:
            print(f"evaluate: {error}; put the Bible CSV there or pass --bible", file=sys.stderr)
            return 2
        if load_model:
            make_encoder = make_encoder or (lambda model_dir, cpu: OnnxEncoder(model_dir, cpu=cpu))
            try:
                retriever.encoder = make_encoder(args.model_dir, not args.gpu)
            except VectorError as error:
                print(f"evaluate: {error}", file=sys.stderr)
                return 1
        run.out_dir.mkdir(parents=True, exist_ok=True)
        print(warning_text(args.agent, run.understand), file=out)
        print(run.estimate, file=out)
        print(f"Graph index: {index}: {parsed} shards parsed; {len(bible)} verses loaded.", file=out)
        books = ask.default_books(bible)
        from bible_ontology import evaluate_themes  # here only: that module imports this one

        try:  # a malformed theme file stops the run before any request is sent
            themes = evaluate_themes.load_themes(Path(args.themes), books, len(run.questions))
        except evaluate_themes.ThemeFileError as error:
            print(f"evaluate: {error}", file=sys.stderr)
            return 2
        language = ask.language_name(args.language)
        if args.agent == "navigator":
            navigator = run.navigator_module.Navigator(
                lambda: Session(store, bible, retriever), model=run.model, key=run.key, language=language
            )
            agent_errors: tuple = (run.navigator_module.NavigatorError,)

            def ask_one(question: str, number: int) -> dict:
                started = time.monotonic()
                result = navigator.run(question)
                return navigator_record(number, question, result, books, run.table, time.monotonic() - started)
        else:
            send = run.transport or thinking_answer.urllib_transport  # looked up now: the tests replace it
            # broad on purpose: any failure of one question (gather, store, transport) must leave the others to run;
            # only the type name is printed, and KeyboardInterrupt is not an Exception, so it still gives 130
            agent_errors = (Exception,)

            send_understand = run.transport or thinking_plan.urllib_plan_transport
            send_clarify = run.transport or clarify.urllib_clarify_transport

            def ask_one(question: str, number: int) -> dict | None:
                started = time.monotonic()
                guard = cost_guard.CostGuard()  # one account per question: the cap and at most three requests
                plan_send, think_send, clarify_send = (
                    cost_guard.guarded(call, guard) for call in (send_understand, send, send_clarify)
                )
                understanding = None
                if run.understand:
                    understanding = thinking_plan.plan(question, plan_send, run.key, books)
                    save_understanding(run.out_dir, number, understanding)
                    save_plan(run.out_dir, number, understanding)
                pivots = thinking_gather.question_pivots(question, books)
                gathered = thinking_gather.gather(
                    pivots, thinking_gather.gather_session(store, bible, retriever), retriever,
                    question=question, understanding=understanding,
                )  # fmt: skip
                plain_references = None
                if thinking_answer.plan_parts(understanding):  # the same question on the code pivots alone (offline)
                    plain = thinking_gather.gather(
                        pivots, thinking_gather.gather_session(store, bible, retriever), retriever, question=question
                    )
                    plain_references = thinking_answer.build_evidence(plain, "EVAL", None).verse_refs
                outcome = thinking_answer.answer_question(
                    question, language, gathered, think_send, run.key,
                    citations_checker=lambda text, read: ask.check_citations(text, read, books),
                    layers=thinking_answer.plan_layers(understanding),
                    parts=thinking_answer.plan_parts(understanding),
                )  # fmt: skip
                if outcome.stop_reason == "error":
                    raise AgentFailed(outcome.error_type)
                elapsed = time.monotonic() - started
                related = (
                    evidence_section.related_topics(
                        store, gathered, outcome.evidence, outcome.section, thinking_answer.plan_parts(understanding)
                    )
                    if outcome.section is not None
                    else None
                )
                clarification = clarify.run(
                    question, language, thinking_answer.plan_parts(understanding), outcome, related, clarify_send,
                    run.key, enabled=not args.no_clarify, books=books,
                )  # fmt: skip
                if clarification is not None or run.understand:  # a plan-less run with nothing to ask leaves no file
                    save_clarify(run.out_dir, number, clarification)
                cost = {
                    "requests": guard.requests,
                    "estimate_usd": round(guard.spent, 5),
                    "cap_usd": cost_guard.MAX_QUESTION_COST,
                }
                return thinking_record(
                    number,
                    question,
                    pivots,
                    gathered,
                    outcome,
                    books,
                    run.table,
                    elapsed,
                    understanding,
                    related,
                    plain_references,
                    cost,
                )

        failed = 0
        try:
            for number in bars.track(run.numbers, "questions", "question"):
                path = run_path(run.out_dir, number)
                if is_complete(path, number, args.agent) and not args.force:
                    print(f"[{number}] skipped: the run file is complete", file=out)
                    continue
                try:
                    record = ask_one(run.questions[number - 1], number)
                except agent_errors as error:
                    failed += 1
                    named = args.agent == "navigator" or isinstance(error, AgentFailed)
                    name = str(error) if named and str(error) else type(error).__name__
                    print(
                        f"evaluate: question {number}: the agent failed ({name}); run it again to resume",
                        file=sys.stderr,
                    )
                    continue
                write_atomic(path, record)
                verdict = "pass" if record["must_reach"]["passed"] else "fail"
                print(
                    f"[{number}] {verdict}: stop reason {record['stop_reason']}, "
                    f"{record['usage']['tool_calls']} tool calls, written {path.name}",
                    file=out,
                )
        except KeyboardInterrupt:
            print("evaluate: interrupted; the finished run files are kept, run it again to resume", file=sys.stderr)
            return 130
        finally:
            # the file covers every question with a complete run file, so a partial run keeps earlier results
            write_atomic(
                run.out_dir / "summary.json", build_summary(range(1, len(run.questions) + 1), run.out_dir, args.agent)
            )
        print(format_summary(build_summary(run.numbers, run.out_dir, args.agent)), file=out)
        if args.agent == "thinking":
            _report_deep(run, args, themes, books, out, evaluate_themes)
        return 1 if failed else 0
    finally:
        store.close()


def cost_line(records: Sequence[dict]) -> str | None:
    """The cost estimate of the calls made, in total and against the guard (None when no record holds a cost)."""
    costs = [r["cost"] for r in records if isinstance(r.get("cost"), dict)]
    if not costs:
        return None
    total = sum(c["estimate_usd"] for c in costs)
    cap = cost_guard.MAX_QUESTION_COST
    return (
        f"Cost estimate of the calls made: {len(costs)} questions, {sum(c['requests'] for c in costs)} requests, "
        f"${total:.4f} in total against the guard of ${cap} per question (${cap * len(costs):.2f} for {len(costs)} "
        f"questions); the highest question ${max(c['estimate_usd'] for c in costs):.4f}"
    )


def _report_deep(run, args, themes, books, out, evaluate_themes) -> None:
    """The cost line and the deep-theme report from the run files of the selected questions. Never changes the exit code."""
    records = []
    for number in run.numbers:
        path = run_path(run.out_dir, number)
        if is_complete(path, number, args.agent):
            records.append(_load(path))
    line = cost_line(records)
    if line:
        print(line, file=out)
    if themes is None:
        print(evaluate_themes.skipped_line(args.themes), file=out)
        return
    views = [evaluate_themes.view_from_record(record) for record in records]
    report = evaluate_themes.report_for(views, themes, books, run.table)
    write_atomic(run.out_dir / "deep_themes.json", report)
    print(evaluate_themes.format_deep_report(report), file=out)


if __name__ == "__main__":
    sys.exit(main())
