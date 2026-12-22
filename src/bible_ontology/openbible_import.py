"""Write the OpenBible cross-references as arcs between passages (FR-009, adr-008, adr-011).

Each row read by `openbible.parse` is a `crossReference` arc with its claim, from the verse to the
passage it points to (a verse or a from-to range). The vote count stays on the claim as the source
gives it, and the claim is backed by the verse the row starts from, like the arcs of Nave's.
"""

from collections.abc import MutableMapping

from rdflib import Graph

from bible_ontology.claims import add_arc
from bible_ontology.openbible import Parsed
from bible_ontology.passage import BO
from bible_ontology.pins import Source
from bible_ontology.triples import add_passage


def add_cross_references(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add a `crossReference` arc for each row (kind `reference`) and its passages (kind `passage`)."""
    arcs, passages = (kinds.setdefault(name, Graph()) for name in ("reference", "passage"))
    for row in parsed.rows:
        here, there = add_passage(passages, row.source), add_passage(passages, row.target)
        add_arc(arcs, source, here, BO.crossReference, there, backed_by=[here], votes=row.votes)
