"""A console agent that answers questions from the built graph and a local Bible file (FR-027, adr-037).

The question, the graph facts and the verse text go to DeepSeek; the key is loaded by `disambiguate.load_key` and
never printed. The only file written is the SQLite graph index, built on the first run and refreshed by shard.
"""

import argparse
import json
import re
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from types import SimpleNamespace

from bible_ontology import (  # no Strands on this path (adr-039)
    clarify,
    cost_guard,
    disambiguate,
    evidence_section,
    thinking_answer,
    thinking_gather,
    thinking_plan,
)
from bible_ontology import progress as bars
from bible_ontology.answer_labels import label_column
from bible_ontology.bible_text import DEFAULT_PATH as DEFAULT_BIBLE
from bible_ontology.bible_text import USFM, BibleTextError, load_bible
from bible_ontology.grag_agent import (  # noqa: F401  (language_name is re-exported)
    LANGUAGES,
    ChatFn,
    GragError,
    answer,
    default_books,
    language_name,
    make_chats,
    parse_references,
)
from bible_ontology.graph_store import DEFAULT_DB, DEFAULT_ONTOLOGY, GraphStore, GraphStoreError, build_index, fold
from bible_ontology.navigator_tools import Session, span_ref
from bible_ontology.retrieval_rows import DEFAULT_OUT
from bible_ontology.retrieval_search import Retriever, SearchError
from bible_ontology.retrieval_vectors import DEFAULT_MODEL_DIR, OnnxEncoder, VectorError

WARNING = (
    "Warning: each question, the graph facts found for it and the text of the verses found are sent to DeepSeek "
    "(adr-037). Do not type anything private."
)
BUILD_HINT = (
    "build it with bible_ontology.retrieval_rows, then bible_ontology.retrieval_index, "
    "then bible_ontology.retrieval_vectors"
)
AGENT_HINT = "the navigator needs the optional group agent: run `uv sync --group agent`"
NAVIGATOR_WARNING = (
    "Warning: with --agent navigator the question, the graph facts and the verse text the agent reads are sent to "
    "DeepSeek over several model turns (adr-038). Do not type anything private."
)
CLARIFY_NOTE = (
    "a third small call, only when nothing is found or a part of the question is not found, sends the question, the "
    "part texts and up to 12 graph topic labels, never verse text, to suggest how to focus the next question "
    "(--no-clarify skips it)"
)
THINKING_WARNING = (
    "Warning: with --agent thinking every question goes to DeepSeek in up to three calls (adr-039): first the "
    "question alone (--no-understanding skips it), then the question with the graph facts and the verse text found "
    f"for it; {CLARIFY_NOTE}. Do not type anything private."
)
THINKING_WARNING_OFF = (
    "Warning: with --agent thinking the question, the graph facts and the verse text found for it are sent to "
    "DeepSeek in one call per question, with no understanding call (--no-understanding, adr-039); "
    f"{CLARIFY_NOTE}. Do not type anything private."
)


def check_citations(answer_text: str, read: Iterable[str], books: dict[str, int] | None = None) -> list[str]:
    """The references cited in the answer that the ledger of verses read does not cover (once each, in order).

    A range counts only if every verse in it was read; a whole chapter counts if one verse of it was read.
    """
    table = books if books is not None else _TABLE
    read_set = {o for span in parse_references(" ".join(read), table) for o in range(span[0], span[1] + 1)}
    flagged: list[str] = []
    for first, last in parse_references(answer_text, table):
        whole_chapter = last % 1000 == 999
        covered = (
            any(first <= o <= last for o in read_set)
            if whole_chapter
            else all(o in read_set for o in range(first, last + 1))
        )
        if not covered:
            text = span_ref(first, last)
            if text not in flagged:
                flagged.append(text)
    return flagged


def check_trace_path(path: Path) -> str | None:
    """Why the path cannot take a trace file, or None. An existing non-empty file must already be a trace file."""
    if path.is_dir():
        return "it is a folder"
    if not path.parent.is_dir():
        return "its parent folder does not exist"
    try:
        if path.exists() and path.stat().st_size:
            with path.open("rb") as handle:
                first = handle.readline()
            row = json.loads(first.decode("utf-8"))
            if not isinstance(row, dict) or "tool" not in row:
                raise ValueError
        existed = path.exists()
        with path.open("a", encoding="utf-8"):
            pass
        if not existed:
            path.unlink()
    except (ValueError, UnicodeDecodeError):
        return "the file exists and is not a trace file (its first line is not a JSON row with a tool)"
    except OSError:
        return "it cannot be written"
    return None


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _show(chat: ChatFn, out) -> ChatFn:
    """Print the exact messages of the answer call before they are sent."""

    def shown(messages: list[dict[str, str]]) -> str:
        print("\nEvidence sent to DeepSeek:", file=out)
        for message in messages:
            print(f"--- {message['role']}\n{message['content']}", file=out)
        print("--- end of the evidence", file=out)
        return chat(messages)

    return shown


_TABLE = {code.lower(): order for order, code in USFM.items()}  # the USFM codes, the default book table
TRACE_TEXT_CAP = 80  # characters of a string argument kept in the trace
TRACE_LIST_CAP = 10  # items of a list argument kept in the trace


def _scalar(value):
    if isinstance(value, str):
        return value if len(value) <= TRACE_TEXT_CAP else value[:TRACE_TEXT_CAP] + "…"
    return value if value is None or isinstance(value, (bool, int, float)) else _DROP


_DROP = object()


def _trace_arguments(arguments: dict) -> dict:
    """The arguments a trace may show: scalars and short lists of scalars, strings cut, so no verse text passes."""
    kept = {}
    for name, value in arguments.items():
        if isinstance(value, (list, tuple)):
            items = [_scalar(v) for v in value]
            if len(items) <= TRACE_LIST_CAP and _DROP not in items:
                kept[name] = items
        elif (item := _scalar(value)) is not _DROP:
            kept[name] = item
    return kept


_REFERENCE_ARGUMENT = re.compile(
    r"(?:[1-3]\s?)?[^\W\d_]+\.?(?:\s[^\W\d_]+\.?){0,2}\s\d{1,3}(?:\s*:\s*\d{1,3})?"
    r"(?:\s*[-\u2013]\s*(?:\d{1,3}\s*:\s*)?\d{1,3})?"
)
FILE_TOKEN_CAP = 12  # characters of a plain token (a name, a kind) kept in the trace file


def _file_scalar(value):
    """A value for the trace file: numbers, booleans, references and short tokens; other text becomes its length."""
    if isinstance(value, str):
        reference = len(value) <= 40 and _REFERENCE_ARGUMENT.fullmatch(value) and parse_references(value, _TABLE)
        if reference or len(value) <= FILE_TOKEN_CAP:
            return value
        return f"<{len(value)} chars>"
    return _scalar(value)


def _file_arguments(arguments: dict) -> dict:
    kept = {}
    for name, value in arguments.items():
        if isinstance(value, (list, tuple)):
            items = [_file_scalar(v) for v in value]
            if len(items) <= TRACE_LIST_CAP and _DROP not in items:
                kept[name] = items
        elif (item := _file_scalar(value)) is not _DROP:
            kept[name] = item
    return kept


def item_redactor(understanding) -> Callable[[str], str]:
    """A function that replaces the text of every model item (names, topics, phrases) in a string with `<item>`.

    The items repeat the owner's private questions, so the file forms (trace file, run file) never hold them: not in
    the arguments of the gather's calls, not in routes such as "bridge of the name X". It matches ignoring case and
    accents, like the gather; with no understanding it changes nothing. The console trace keeps them.
    """
    items = {
        form
        for key in ("names", "topics", "phrases")
        for item in getattr(understanding, key, ())
        if item.strip()
        for form in (item.strip(), fold(item.strip()))
    }
    if not items:
        return lambda text: text

    def loose(item: str) -> str:
        """The item with every run of spaces and hyphens matching any such run; short items need word boundaries."""
        body = r"[\s\-]+".join(re.escape(part) for part in re.split(r"[\s\-]+", item) if part)
        return rf"(?<!\w){body}(?!\w)" if len(item) <= 3 else body

    pattern = re.compile("|".join(loose(item) for item in sorted(items, key=len, reverse=True)), re.IGNORECASE)
    return lambda text: pattern.sub("<item>", text)


def _redact_value(value, redact):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, (list, tuple)):
        return [_redact_value(item, redact) for item in value]
    return value


def _trace_lines(session, *, for_file: bool = False, redact: Callable[[str], str] | None = None) -> list[dict]:
    """The tool calls of a session as rows: tool, arguments, references, hits and result size; never verse text.

    `redact` (file forms only) hides the model items inside the string arguments.
    """
    return [
        {
            "tool": row["tool"],
            "arguments": (_file_arguments if for_file else _trace_arguments)(
                {k: _redact_value(v, redact) for k, v in row["arguments"].items()}
                if for_file and redact
                else row["arguments"]
            ),
            **{key: row[key] for key in ("references", "hits", "result_chars")},
        }
        for row in session.trace
    ]


def _print_navigator(result, bible_books, out, trace: bool) -> None:
    session = result.session
    print(f"\n{result.answer}", file=out)
    notes = []
    if result.stop_reason != "answer":
        notes.append(
            f"stopped early ({result.stop_reason}): {result.turns} model turns, {session.calls} tool calls, "
            f"{session.input_tokens} input tokens"
        )
    unread = check_citations(result.answer, session.read_references, bible_books)
    if unread:
        notes.append("cited without being read: " + ", ".join(unread))
    notes.append(f"{session.calls} tool calls, {session.verses_read} verses read, {session.input_tokens} input tokens")
    for note in notes:
        print(f"Note: {note}", file=out)
    rows = _trace_lines(session)
    if trace:
        print("\nTrace:", file=out)
        for number, row in enumerate(rows, 1):
            arguments = json.dumps(row["arguments"], ensure_ascii=False)
            print(
                f"  {number}. {row['tool']} {arguments} hits={row['hits']} references={len(row['references'])} "
                f"result_chars={row['result_chars']}",
                file=out,
            )


def _show_understand_transport(transport, out):
    """Print the exact plan request (the fixed prompt and the question) before it is sent."""

    def shown(request: dict, key: str) -> dict:
        print("\nPlan request sent to DeepSeek:", file=out)
        for message in request["messages"]:
            print(f"--- {message['role']}\n{message['content']}", file=out)
        print("--- end of the plan request", file=out)
        return transport(request, key)

    return shown


def _show_clarify_transport(transport, out):
    """Print the exact clarification request (the fixed prompt, the question, the parts and the labels) before it is sent."""

    def shown(request: dict, key: str) -> dict:
        print("\nClarification request sent to DeepSeek:", file=out)
        for message in request["messages"]:
            print(f"--- {message['role']}\n{message['content']}", file=out)
        print("--- end of the clarification request", file=out)
        return transport(request, key)

    return shown


def _show_transport(transport, out):
    """Print the exact messages of the one thinking call before they are sent."""

    def shown(request: dict, key: str) -> dict:
        print("\nEvidence sent to DeepSeek:", file=out)
        for message in request["messages"]:
            print(f"--- {message['role']}\n{message['content']}", file=out)
        print("--- end of the evidence", file=out)
        return transport(request, key)

    return shown


PIVOT_KINDS = ("references", "numbers", "quotes", "names", "windows", "words")


def _pivot_row(pivots, *, for_file: bool) -> dict:
    """The pivots by kind and count; the question words themselves only for the console, cut like the tool arguments."""
    counts = {kind: len(getattr(pivots, kind)) for kind in PIVOT_KINDS}
    row = {"tool": "pivots", "counts": counts}
    references = [span_ref(first, last) for first, last in pivots.references]
    if references:
        row["references"] = references
    if not for_file:
        row["words"] = {
            kind: [_scalar(word) for word in getattr(pivots, kind)] for kind in PIVOT_KINDS[1:] if getattr(pivots, kind)
        }
    return row


_MODEL_ROUTE = re.compile(r"^(suggested by the model: (?:name lookup of|semantic search of topic|name|phrase)) .*$")


def file_chunk(chunk, redact: Callable[[str], str] | None = None) -> dict:
    """An evidence chunk for a file: the routes of the model items keep their kind but not the item text (15.7).

    `redact` also hides an item inside any other route, such as "bridge of the name X".
    """
    row = dict(chunk)
    if "routes" in row:
        routes = [_MODEL_ROUTE.sub(r"\1 <item>", route) for route in row["routes"]]
        row["routes"] = [redact(route) for route in routes] if redact else routes
    return row


def understand_row(understanding, *, for_file: bool) -> dict:
    """The `understand` stage row: model, status, usage, counts per key and the `about` values.

    The item texts (names, topics, phrases) appear only in the console form, cut like the question words; a transport
    failure is its type name only. Never the prompt or the reply.
    """
    keys = ("about", "names", "topics", "phrases")
    row = {
        "tool": "understand",
        "model": thinking_plan.PLAN_MODEL,
        "status": understanding.status,
        "finish_reason": understanding.finish_reason,
        "cache_hit_tokens": understanding.cache_hit_tokens,
        "cache_miss_tokens": understanding.cache_miss_tokens,
        "completion_tokens": understanding.completion_tokens,
        "elapsed_seconds": round(understanding.elapsed, 1),
        "counts": {key: len(getattr(understanding, key)) for key in keys},
        "about": list(understanding.about),
    }
    if getattr(understanding, "parts", None):  # a plan: the id, layer and kind of each part, never its text or reason
        row["parts"] = [{"id": p.id, "layer": p.layer, "kind": p.kind} for p in understanding.parts]
    if understanding.error_type:
        row["error_type"] = understanding.error_type
    if not for_file and getattr(understanding, "parts", None):  # the console only: text and theme reason, cut
        row["part_texts"] = [
            {"id": p.id, "text": _scalar(p.text), **({"reason": _scalar(p.reason)} if p.reason else {})}
            for p in understanding.parts
        ]
    if not for_file:
        row["items"] = {
            key: [_scalar(item) for item in getattr(understanding, key)]
            for key in keys[1:]
            if getattr(understanding, key)
        }
    return row


def _stage_rows(pivots, outcome, elapsed: float, *, for_file: bool, redact=None) -> list[dict]:
    """The stage rows after the gather rows: pivots, evidence (ids, kinds, references, routes) and think; no text."""
    evidence = outcome.evidence
    rows = [dict(evidence.filter_row)] if evidence.filter_row else []  # the filtering stage, before the evidence rows
    rows.append(_pivot_row(pivots, for_file=for_file))
    rows.append(
        {
            "tool": "evidence",
            "facts": evidence.fact_count,
            "verses": evidence.verse_count,
            "chunks": [file_chunk(chunk, redact) if for_file else dict(chunk) for chunk in evidence.trace],
        }
    )
    usage = outcome.usage
    if usage is not None:
        rows.append(
            {
                "tool": "think",
                "model": thinking_answer.THINKING_MODEL,
                "finish_reason": outcome.finish_reason,
                "cache_hit_tokens": usage.cache_hit_tokens,
                "cache_miss_tokens": usage.cache_miss_tokens,
                "completion_tokens": usage.completion_tokens,
                "reasoning_tokens": usage.reasoning_tokens,
                "reasoning_chars": outcome.reasoning_chars,
                "elapsed_seconds": round(elapsed, 1),
            }
        )
    return rows


def file_section_row(section, redact: Callable[[str], str] | None = None) -> dict:
    """The evidence section for a file: the routes of the model items keep their kind but not the item text."""
    return section.row(
        lambda route: redact(_MODEL_ROUTE.sub(r"\1 <item>", route)) if redact else _MODEL_ROUTE.sub(r"\1 <item>", route)
    )


def _thinking_rows(
    gathered, pivots, outcome, elapsed: float, *, for_file: bool, understanding=None, related=None, clarification=None
) -> list[dict]:
    second = [{"tool": "round 2", **dict(gathered.round_two)}] if gathered.round_two else []
    first = [understand_row(understanding, for_file=for_file)] if understanding is not None else []
    redact = item_redactor(understanding) if for_file else None
    shown = []
    if outcome.section is not None:  # the code-built evidence section and the related topics (TASK-168): no verse text
        shown.append(file_section_row(outcome.section, redact) if for_file else outcome.section.row())
        if related is not None:
            shown.append(related.row())
    return [
        *first,
        *_trace_lines(SimpleNamespace(trace=gathered.trace), for_file=for_file, redact=redact),
        *second,
        *shown,
        *_stage_rows(pivots, outcome, elapsed, for_file=for_file, redact=redact),
        *([clarification.row(for_file=for_file)] if clarification is not None else []),
    ]


def _print_thinking_trace(rows: list[dict], out) -> None:
    print("\nTrace:", file=out)
    for number, row in enumerate(rows, 1):
        tool = row["tool"]
        if tool == "pivots":
            counts = " ".join(f"{kind}={count}" for kind, count in row["counts"].items())
            print(f"  {number}. pivots: {counts}", file=out)
            for kind, words in row["words"].items():
                print(f"       {kind}: {json.dumps(words, ensure_ascii=False)}", file=out)
        elif tool == "evidence":
            print(f"  {number}. evidence: {row['facts']} facts, {row['verses']} verses", file=out)
            for chunk in row["chunks"]:
                refs = ", ".join(chunk["references"])
                print(f"       {chunk['id']} {chunk['kind']} {refs} routes={chunk['routes']}", file=out)
        elif tool == "understand":
            skip = ("tool", "counts", "about", "items", "parts", "part_texts")
            fields = " ".join(f"{name}={value}" for name, value in row.items() if name not in skip)
            counts = " ".join(f"{key}={count}" for key, count in row["counts"].items())
            print(f"  {number}. understand: {fields} {counts} about={','.join(row['about']) or '-'}", file=out)
            kinds = {p["id"]: p for p in row.get("parts", [])}
            for part in row.get("part_texts", []):
                info = kinds.get(part["id"], {})
                line = f"       {part['id']} {info.get('layer', '')} {info.get('kind', '')}: {part['text']}"
                if part.get("reason"):
                    line += f" (reason: {part['reason']})"
                print(line, file=out)
            for key, items in row.get("items", {}).items():
                print(f"       {key}: {json.dumps(items, ensure_ascii=False)}", file=out)
        elif tool == "filter":
            reasons = " ".join(f"{name}={body['count']}" for name, body in row["reasons"].items())
            print(f"  {number}. filter: kept {row['facts']} facts, {row['verses']} verses; dropped {reasons}", file=out)
            for name, body in row["reasons"].items():
                for part, info in body["parts"].items():
                    print(f"       {name} {part}: {', '.join(info['ids'])}", file=out)
        elif tool == "evidence_section":
            print(f"  {number}. evidence_section: {len(row['parts'])} parts", file=out)
            for part in row["parts"]:
                print(
                    f"       {part['part']} cited={','.join(part['cited']) or '-'} also={','.join(part['also']) or '-'}",
                    file=out,
                )
        elif tool == "related":
            print(
                f"  {number}. related: queries={row['queries']}/{row['cap']} "
                f"alignment={row.get('alignment_queries', 0)}/{row.get('alignment_cap', 0)} numbered={row.get('numbered', 0)} "
                f"topics={len(row['topics'])}",
                file=out,
            )
            for topic in row["topics"]:
                print(f"       {topic['group']} {topic['kind']} {topic['label']}", file=out)
        elif tool == "clarify":
            skip = ("tool", "items")
            fields = " ".join(f"{name}={value}" for name, value in row.items() if name not in skip)
            print(f"  {number}. clarify: {fields}", file=out)
            for item in row.get("items", []):
                print(f"       {item}", file=out)
        elif tool == "round 2":
            fields = " ".join(f"{name}={value}" for name, value in row.items() if name != "tool")
            print(f"  {number}. round 2: {fields}", file=out)
        elif tool == "think":
            fields = " ".join(f"{name}={value}" for name, value in row.items() if name != "tool")
            print(f"  {number}. think: {fields}", file=out)
        else:
            arguments = json.dumps(row["arguments"], ensure_ascii=False)
            print(
                f"  {number}. {tool} {arguments} hits={row['hits']} references={len(row['references'])} "
                f"result_chars={row['result_chars']}",
                file=out,
            )


def _count(value) -> str:
    return "?" if value is None else str(value)


def _print_thinking(
    outcome, pivots, rows: list[dict], elapsed: float, out, trace: bool, understanding=None, *,
    bible=None, column: str = "es", related=None, clarification=None,
) -> None:  # fmt: skip
    """The answer, then the notes: the stop reason, the evidence notes, the citations outside it, counts and tokens."""
    if outcome.stop_reason == "empty":
        tried = [f"{kind}={len(getattr(pivots, kind))}" for kind in PIVOT_KINDS if getattr(pivots, kind)]
        print("\nNothing was found in the graph or the text; no request was sent.", file=out)
        print("Pivots tried: " + (", ".join(tried) or "none"), file=out)
        if clarification is not None and clarification.lines(column):
            print("\n" + "\n".join(clarification.lines(column)), file=out)
    else:
        print(f"\n{outcome.content}", file=out)
        if outcome.section is not None:  # the evidence section and the related topics: code only, the verse text here
            numbering = related.numbering if related else None  # the TVTMS notes: console only, never sent
            for block in (outcome.section.lines(column, bible, numbering), related.lines(column) if related else []):
                if block:
                    print("\n" + "\n".join(block), file=out)
        if clarification is not None and clarification.lines(column):
            print("\n" + "\n".join(clarification.lines(column)), file=out)
        if outcome.stop_reason != "answer":
            print(f"Note: stop reason: {outcome.stop_reason}", file=out)
        for note in outcome.notes:
            print(f"Note: {note}", file=out)
        if understanding is not None and understanding.status.startswith("fallback"):
            reason = understanding.status + (f" ({understanding.error_type})" if understanding.error_type else "")
            print(f"Note: the understanding call gave no items ({reason}); the code pivots alone were used", file=out)
        usage = outcome.usage
        if usage is not None:
            hit, miss = usage.cache_hit_tokens, usage.cache_miss_tokens
            tokens = _count(None if hit is None or miss is None else hit + miss)
            print(
                f"Note: evidence: {outcome.evidence.fact_count} facts, {outcome.evidence.verse_count} verses; "
                f"tokens: {tokens} input ({_count(hit)} cached), {_count(usage.completion_tokens)} output "
                f"({_count(usage.reasoning_tokens)} reasoning); {elapsed:.1f} s",
                file=out,
            )
    if trace:
        _print_thinking_trace(rows, out)


def _print(result, out) -> None:
    print(f"\n{result.text}", file=out)
    print("\nReferences:", file=out)
    for reference in result.references or ("none cited",):
        print(f"  {reference}", file=out)
    for note in result.notes:
        print(f"Note: {note}", file=out)


def main(
    argv=None,
    retriever: Retriever | None = None,
    chat: ChatFn | None = None,
    input_fn: Callable[[str], str] = input,
    out=None,
    make_encoder=None,
    model=None,
    transport=None,
) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.ask", description="Ask questions to the graph and the Bible text (FR-027)."
    )
    parser.add_argument("--retrieval", default=str(DEFAULT_OUT), help="the folder of the retrieval dataset")
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--index", default=str(DEFAULT_DB), help="the SQLite graph index (written here)")
    parser.add_argument("--bible", default=str(DEFAULT_BIBLE), help="the local Bible CSV file (never committed)")
    parser.add_argument(
        "--top",
        type=_positive,
        default=3,
        help="rows per class of the entry-point search (the pipeline only; not used by --agent thinking)",
    )
    parser.add_argument(
        "--depth",
        type=_positive,
        default=2,
        help="the traversal depth of the shortcut triples (the pipeline only; not used by --agent thinking)",
    )
    parser.add_argument("--gpu", action="store_true", help="encode the questions on CUDA (default: CPU)")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="the folder of the model files")
    parser.add_argument("--show-evidence", action="store_true", help="print the evidence sent to DeepSeek")
    parser.add_argument("--rebuild-index", action="store_true", help="delete the graph index and parse every shard")
    parser.add_argument(
        "--agent", choices=("pipeline", "navigator", "thinking"), default="pipeline",
        help="pipeline: the fixed stages (default); navigator: the tool-using agent (needs `uv sync --group agent`); "
        "thinking: gather the evidence, then one thinking call",
    )  # fmt: skip
    parser.add_argument(
        "--trace", action="store_true", help="navigator, thinking: print the tool calls after the answer"
    )
    parser.add_argument(
        "--trace-file", help="navigator, thinking: write the tool calls as JSON lines (never verse text)"
    )
    parser.add_argument(
        "--language", default="es", help="navigator, thinking: the ISO 639-1 code of the answer language"
    )
    parser.add_argument(
        "--no-understanding", action="store_true",
        help="thinking: skip the understanding call before the gather (default: one small call per question)",
    )  # fmt: skip
    parser.add_argument(
        "--no-clarify", action="store_true",
        help="thinking: no clarification call when nothing or a part is not found (the code-built list is printed)",
    )  # fmt: skip
    parser.add_argument("--no-progress", action="store_true", help="no progress bar while the index is built")
    args = parser.parse_args(argv)
    out = out if out is not None else sys.stdout
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not hold Hebrew or Greek labels
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    thinking = args.agent == "thinking"
    if thinking and not re.fullmatch(r"[A-Za-z]{2,3}", args.language):
        print("ask: --language must be an ISO 639 code of 2 or 3 letters", file=sys.stderr)
        return 2
    if (
        args.agent in ("navigator", "thinking") and args.trace_file
    ):  # checked first: a wrong path must not cost a build or a key
        problem = check_trace_path(Path(args.trace_file))
        if problem:
            print(f"ask: --trace-file {args.trace_file}: {problem}", file=sys.stderr)
            return 2
    navigator_module = None
    if args.agent == "navigator":  # imported here only: `--agent pipeline` never loads Strands
        try:
            from bible_ontology import navigator_strands as navigator_module
        except ImportError as error:
            if (error.name or "").split(".")[0] == "strands":
                print(f"ask: {AGENT_HINT}", file=sys.stderr)
            else:  # a different import failure inside the navigator: its type only, never the group hint
                print(f"ask: the navigator could not be loaded ({type(error).__name__})", file=sys.stderr)
            return 2
    make_encoder = make_encoder or (lambda model_dir, cpu: OnnxEncoder(model_dir, cpu=cpu))
    load_model = retriever is None
    if retriever is None:  # the dataset loads first: a missing one fails fast, before the model
        try:
            retriever = Retriever(args.retrieval, None)
        except SearchError as error:
            print(f"ask: {error}; {BUILD_HINT}", file=sys.stderr)
            return 2
    features_chat = answer_chat = chat
    key = None
    if thinking or (chat is None and not (navigator_module and model is not None)):
        # the key is checked before the index is built or the Bible file is read
        try:
            key = disambiguate.load_key()
            if not navigator_module and not thinking:
                features_chat, answer_chat = make_chats(key)
        except disambiguate.RunError:
            print(f"ask: {disambiguate.KEY_NAME} is not set in the environment or in .env", file=sys.stderr)
            return 1
    index = Path(args.index)
    bars.enable(sys.stderr.isatty() and not args.no_progress)
    try:
        if args.rebuild_index:
            index.unlink(missing_ok=True)
        parsed = build_index(Path(args.build), index, Path(args.ontology), progress=not args.no_progress)
        store = GraphStore(index)
    except (GraphStoreError, OSError) as error:
        print(f"ask: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("ask: interrupted; run it again to resume", file=sys.stderr)
        return 130
    try:
        try:
            bible = load_bible(Path(args.bible))
        except BibleTextError as error:
            print(f"ask: {error}; put the Bible CSV there or pass --bible", file=sys.stderr)
            return 2
        except KeyboardInterrupt:
            print("ask: interrupted", file=sys.stderr)
            return 130
        if load_model:
            try:
                retriever.encoder = make_encoder(args.model_dir, not args.gpu)
            except VectorError as error:
                print(f"ask: {error}", file=sys.stderr)
                return 1
        send = transport or thinking_answer.urllib_transport  # looked up now: the tests replace it
        understand_with = transport or thinking_plan.urllib_plan_transport
        clarify_with = transport or clarify.urllib_clarify_transport
        use_understanding = thinking and not args.no_understanding
        if args.show_evidence:
            if thinking:
                send = _show_transport(send, out)
                understand_with = _show_understand_transport(understand_with, out)
                clarify_with = _show_clarify_transport(clarify_with, out)
            else:
                answer_chat = _show(answer_chat, out)
        warning = THINKING_WARNING if use_understanding else THINKING_WARNING_OFF
        print(warning if thinking else NAVIGATOR_WARNING if navigator_module else WARNING, file=out)
        navigator = None
        agent_errors = (navigator_module.NavigatorError,) if navigator_module else ()
        books = default_books(bible)
        trace_path = Path(args.trace_file) if args.trace_file else None
        if navigator_module:
            navigator = navigator_module.Navigator(
                lambda: Session(store, bible, retriever),
                model=model,
                key=key,
                language=language_name(args.language),
            )
        if trace_path and (navigator_module or thinking):
            trace_path.write_text("", encoding="utf-8")
        print(f"Graph index: {index}: {parsed} shards parsed; {len(bible)} verses loaded.", file=out)
        print("Type a question; an empty line or /quit leaves.", file=out)
        while True:
            try:
                question = input_fn("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print(file=out)
                return 0
            if not question or question == "/quit":
                return 0
            try:
                if thinking:
                    started = time.monotonic()
                    guard = cost_guard.CostGuard()  # one account per question: the cap and at most three requests
                    plan_send, think_send, clarify_send = (
                        cost_guard.guarded(call, guard) for call in (understand_with, send, clarify_with)
                    )
                    understanding = None
                    if use_understanding:
                        understanding = thinking_plan.plan(question, plan_send, key, books)
                    pivots = thinking_gather.question_pivots(question, books)
                    gathered = thinking_gather.gather(
                        pivots, thinking_gather.gather_session(store, bible, retriever), retriever,
                        question=question, understanding=understanding,
                    )  # fmt: skip
                    outcome = thinking_answer.answer_question(
                        question, language_name(args.language), gathered, think_send, key,
                        citations_checker=lambda text, read: check_citations(text, read, books),
                        layers=thinking_answer.plan_layers(understanding),
                        parts=thinking_answer.plan_parts(understanding),
                    )  # fmt: skip
                    elapsed = time.monotonic() - started
                    if outcome.stop_reason == "error":
                        if outcome.error_type == "CostBlocked":
                            print(
                                f"ask: this question would pass the cost cap of {cost_guard.MAX_QUESTION_COST} US "
                                "dollars; no request was sent for it. Ask something shorter",
                                file=sys.stderr,
                            )
                        else:
                            print(f"ask: the agent failed ({outcome.error_type}); ask it again", file=sys.stderr)
                        continue
                    related = (
                        evidence_section.related_topics(
                            store,
                            gathered,
                            outcome.evidence,
                            outcome.section,
                            thinking_answer.plan_parts(understanding),
                        )
                        if outcome.section is not None
                        else None
                    )
                    clarification = clarify.run(
                        question, language_name(args.language), thinking_answer.plan_parts(understanding), outcome,
                        related, clarify_send, key, enabled=not args.no_clarify, books=books,
                    )  # fmt: skip
                    _print_thinking(
                        outcome, pivots,
                        _thinking_rows(
                            gathered, pivots, outcome, elapsed, for_file=False, understanding=understanding,
                            related=related, clarification=clarification,
                        ),
                        elapsed, out, args.trace, understanding,
                        bible=bible, column=label_column(args.language), related=related,
                        clarification=clarification,
                    )  # fmt: skip
                    if trace_path:
                        with trace_path.open("a", encoding="utf-8", newline="\n") as handle:
                            for row in _thinking_rows(
                                gathered,
                                pivots,
                                outcome,
                                elapsed,
                                for_file=True,
                                understanding=understanding,
                                related=related,
                                clarification=clarification,
                            ):
                                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    continue
                if navigator:
                    result = navigator.run(question)
                    _print_navigator(result, books, out, args.trace)
                    if trace_path:
                        with trace_path.open("a", encoding="utf-8", newline="\n") as handle:
                            for row in _trace_lines(result.session, for_file=True):
                                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    continue
                _print(
                    answer(
                        question, retriever, store, bible, features_chat,
                        depth=args.depth, top=args.top, answer_chat=answer_chat,
                    ),
                    out,
                )  # fmt: skip
            except KeyboardInterrupt:
                print(file=out)
                return 0
            except agent_errors as error:
                print(f"ask: the agent failed ({error}); ask it again", file=sys.stderr)
            except (GragError, SearchError, VectorError, GraphStoreError) as error:
                print(f"ask: {error}", file=sys.stderr)
            except (disambiguate.RunError, OSError, ValueError, KeyError) as error:
                # a provider or network failure: only the type is shown, the message may echo request data
                print(f"ask: the question failed ({type(error).__name__}); ask it again", file=sys.stderr)
            except Exception as error:
                if not thinking:
                    raise
                print(f"ask: the agent failed ({type(error).__name__}); ask it again", file=sys.stderr)
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
