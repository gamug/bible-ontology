"""Write the OpenBible cross-references as arcs between passages (FR-009, adr-008, adr-011).

Each row read by `openbible.parse` is a `crossReference` arc with its claim, from the verse to the
passage it points to (a verse or a from-to range). The vote count stays on the claim as the source
gives it, and the claim is backed by the verse the row starts from, like the arcs of Nave's.
"""

from collections import defaultdict
from collections.abc import Mapping, MutableMapping
from pathlib import Path

from rdflib import Graph

from bible_ontology.claims import add_arc
from bible_ontology.openbible import MINIMUM_VOTES, Parsed, Problem, parse, read
from bible_ontology.passage import BO
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, reconcile
from bible_ontology.triples import add_passage


def add_cross_references(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add a `crossReference` arc for each row (kind `reference`) and its passages (kind `passage`)."""
    arcs, passages = (kinds.setdefault(name, Graph()) for name in ("reference", "passage"))
    for row in track(parsed.rows, "[1/4] OpenBible: write cross-references"):
        here, there = add_passage(passages, row.source), add_passage(passages, row.target)
        add_arc(arcs, source, here, BO.crossReference, there, backed_by=[here], votes=row.votes)


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned zip and return the shard kinds with what was left out.

    The rows under the threshold are not listed one by one: the report has one line with their count.
    """
    parsed = parse(read(paths["cross-references.zip"]))
    kinds: dict[str, Graph] = defaultdict(Graph)
    add_cross_references(parsed, source, kinds)
    skipped = list(parsed.problems)
    skipped += reconcile(
        "OpenBible cross-reference rows",
        read=len(parsed.rows),
        written=len(set(kinds["reference"].subjects(BO.claimPredicate, BO.crossReference))),
        left_out=0,
    )
    if parsed.below:
        skipped.append(
            Problem(None, None, f"rows not imported: fewer than {MINIMUM_VOTES} votes", f"{parsed.below} rows")
        )
    return Converted(dict(kinds), skipped)
