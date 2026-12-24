"""A console agent that answers questions from the built graph and a local Bible file (FR-027, adr-037).

The question, the graph facts and the verse text go to DeepSeek; the key is loaded by `disambiguate.load_key` and
never printed. The only file written is the SQLite graph index, built on the first run and refreshed by shard.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from bible_ontology import disambiguate
from bible_ontology import progress as bars
from bible_ontology.bible_text import DEFAULT_PATH as DEFAULT_BIBLE
from bible_ontology.bible_text import BibleTextError, load_bible
from bible_ontology.grag_agent import ChatFn, GragError, answer, make_chats
from bible_ontology.graph_store import DEFAULT_DB, DEFAULT_ONTOLOGY, GraphStore, GraphStoreError, build_index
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
) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.ask", description="Ask questions to the graph and the Bible text (FR-027)."
    )
    parser.add_argument("--retrieval", default=str(DEFAULT_OUT), help="the folder of the retrieval dataset")
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--index", default=str(DEFAULT_DB), help="the SQLite graph index (written here)")
    parser.add_argument("--bible", default=str(DEFAULT_BIBLE), help="the local Bible CSV file (never committed)")
    parser.add_argument("--top", type=_positive, default=3, help="rows per class of the entry-point search")
    parser.add_argument("--depth", type=_positive, default=2, help="the traversal depth of the shortcut triples")
    parser.add_argument("--gpu", action="store_true", help="encode the questions on CUDA (default: CPU)")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="the folder of the model files")
    parser.add_argument("--show-evidence", action="store_true", help="print the evidence sent to DeepSeek")
    parser.add_argument("--rebuild-index", action="store_true", help="delete the graph index and parse every shard")
    parser.add_argument("--no-progress", action="store_true", help="no progress bar while the index is built")
    args = parser.parse_args(argv)
    out = out if out is not None else sys.stdout
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not hold Hebrew or Greek labels
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    make_encoder = make_encoder or (lambda model_dir, cpu: OnnxEncoder(model_dir, cpu=cpu))
    load_model = retriever is None
    if retriever is None:  # the dataset loads first: a missing one fails fast, before the model
        try:
            retriever = Retriever(args.retrieval, None)
        except SearchError as error:
            print(f"ask: {error}; {BUILD_HINT}", file=sys.stderr)
            return 2
    features_chat = answer_chat = chat
    if chat is None:  # the key is checked before the index is built or the Bible file is read
        try:
            features_chat, answer_chat = make_chats(disambiguate.load_key())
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
        if args.show_evidence:
            answer_chat = _show(answer_chat, out)
        print(WARNING, file=out)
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
            except (GragError, SearchError, VectorError, GraphStoreError) as error:
                print(f"ask: {error}", file=sys.stderr)
            except (disambiguate.RunError, OSError, ValueError, KeyError) as error:
                # a provider or network failure: only the type is shown, the message may echo request data
                print(f"ask: the question failed ({type(error).__name__}); ask it again", file=sys.stderr)
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
