"""The TVTMS numbering of a passage: "numbered X in other Bibles" (design sections 5.1 and 8, TASK-176).

Code only, no model. One read shared by the plan phase (a fact for a reference of the question) and the evidence
section (a note for a cited verse run): `passages_in` for the passages the reference covers, then `claims_from(passage,
alignsTo)` for the `AlignmentClaim` rows of the passage that is the reference itself. X is the reference of the other
end of each claim, from the passage table; the index keeps no name of the numbering (Hebrew, Latin or Greek), so none
is shown.
"""

from collections.abc import Callable
from typing import NamedTuple

from bible_ontology.grag_agent import BO_NS
from bible_ontology.navigator_tools import span_ref

ALIGNS = BO_NS + "alignsTo"
ALIGN_PASSAGES = 8  # passages read that cover the reference
ALIGN_SCAN = 4  # of them, ranges looked at to find the one that is the reference itself
ALIGN_CLAIMS = 5  # alignment claims read
ALIGN_REFS = 2  # references of the other numbering shown

Read = Callable[..., "list | None"]  # a counted store query: (method name, *arguments); None when it is refused
Lookup = Callable[..., object]  # an uncounted or separately counted lookup of the same store, None when skipped


class Numbering(NamedTuple):
    subject: str  # the passage IRI whose claims were read
    references: tuple[str, ...]  # X: the references of the other numbering, at most `ALIGN_REFS`
    source: str | None  # the source IRI of the claims


def numbered_as(first: int, last: int, read: Read, lookup: Lookup) -> Numbering | None:
    """The numbering of the span in other Bibles, or None when the index holds none for it.

    At most 2 `read` calls. A refused read (None) ends the work with what was found so far (nothing).
    """
    passages = read("passages_in", first, last, ALIGN_PASSAGES)
    if not passages:
        return None
    subject = passages[0]
    if len(passages) > 1:  # the passage with the very range of the reference, else the first in Bible order
        for iri in passages[:ALIGN_SCAN]:
            if lookup("passage_range", iri) == (first, last):
                subject = iri
                break
    claims = read("claims_from", subject, [ALIGNS], ALIGN_CLAIMS)
    found: list[str] = []
    for claim in claims or ():
        bounds = lookup("passage_range", claim.object) if claim.object else None
        if bounds:
            reference = span_ref(*bounds)
            if reference not in found:
                found.append(reference)
    source = next((c.source for c in claims or () if c.source), None)
    return Numbering(subject, tuple(found[:ALIGN_REFS]), source) if found else None
