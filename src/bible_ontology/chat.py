"""A console chat over the retrieval dataset (FR-026): type a question, read the nearest rows and names.

The dataset holds descriptions, topic headings and term labels, no Bible text and no verses. The question is
encoded on the CPU by default (`--gpu` for CUDA); nothing is written. The model files are checked, and downloaded when missing, as `retrieval_vectors` does.
"""

import argparse
import re
import sys
from urllib.parse import unquote

from bible_ontology.retrieval_rows import DEFAULT_OUT
from bible_ontology.retrieval_search import Retriever, SearchError
from bible_ontology.retrieval_vectors import DEFAULT_MODEL_DIR, OnnxEncoder, VectorError

MAX_TEXT = 240
NAMES = 5
BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
BUILD_HINT = (
    "build it with bible_ontology.retrieval_rows, then bible_ontology.retrieval_index, "
    "then bible_ontology.retrieval_vectors"
)


def iri_tail(iri: str) -> str:
    _, found, rest = iri.partition("/id/")
    return unquote(rest) if found else iri


def clean(text: str) -> str:
    text = " ".join(BR.sub(" ", text).split())
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 3] + "..."


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _answer(retriever, question, top, out):
    found = False
    for name, hits in retriever.search(question, top).items():
        if not hits:
            continue
        found = True
        print(f"\n{name}", file=out)
        for number, hit in enumerate(hits, 1):
            print(f"  {number}. {hit.score:.2f}  {iri_tail(hit.iri)}  {clean(hit.text)}", file=out)
    names = retriever.names(question, NAMES)
    if names:
        found = True
        print("\nNames:", file=out)
        for hit in names:
            print(f"  {hit.label} ({hit.kind})  {iri_tail(hit.entity_iri)}", file=out)
    if not found:
        print("No match.", file=out)


def main(argv=None, encoder=None, input_fn=input, out=None, make_encoder=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.chat", description="Ask questions to the retrieval dataset (FR-026)."
    )
    parser.add_argument("--retrieval", default=str(DEFAULT_OUT), help="the folder of the retrieval dataset")
    parser.add_argument("--top", type=_positive, default=3, help="rows shown per class (1 or more)")
    parser.add_argument("--gpu", action="store_true", help="encode the questions on CUDA (default: CPU)")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="the folder of the model files")
    args = parser.parse_args(argv)
    out = out if out is not None else sys.stdout
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not hold Hebrew or Greek labels
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    make_encoder = make_encoder or (lambda model_dir, cpu: OnnxEncoder(model_dir, cpu=cpu))
    try:
        retriever = Retriever(args.retrieval, encoder)  # the dataset loads first: a missing one fails fast
        if encoder is None:
            retriever.encoder = make_encoder(args.model_dir, not args.gpu)
    except SearchError as error:
        message = str(error)
        if "does not exist" in message or "missing" in message or "no Parquet" in message:
            message += f"; {BUILD_HINT}"
        print(f"chat: {message}", file=sys.stderr)
        return 1
    except VectorError as error:
        print(f"chat: {error}", file=sys.stderr)
        return 1
    print("Retrieval dataset rows: " + ", ".join(f"{k} {v}" for k, v in retriever.counts.items()), file=out)
    print("The dataset holds descriptions, topic headings and term labels, no Bible text and no verses.", file=out)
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
            _answer(retriever, question, args.top, out)
        except KeyboardInterrupt:
            print(file=out)
            return 0
        except (SearchError, VectorError) as error:
            print(f"chat: {error}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
