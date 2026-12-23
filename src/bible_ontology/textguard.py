"""Guard against Bible text: only the approved properties may hold a string (AC-FR005-01).

The guard limits where text can be, not what an approved field says. It reads triples, so Turtle
comments are outside it.
"""

from rdflib import OWL, RDFS, XSD, Graph, Literal, URIRef

from bible_ontology.passage import BO

APPROVED: dict[URIRef, str] = {
    BO[name]: reason
    for name, reason in {
        "marker": "one of four family markers",
        "descentKind": "the source's qualifier of a descent marker",
        "unresolvedTarget": "the raw text of a see-also target that matches no topic",
        "method": "how a name match was made",
        "geocodedPlaceId": "the OpenBible place id of a geocoded place in a place match (adr-030)",
        "subjectNumbering": "the numbering tradition of an alignment end, one of four words (adr-024)",
        "objectNumbering": "the numbering tradition of an alignment end, one of four words (adr-024)",
        "sourceTag": "the source's stable tag of a record",
        "labelEn": "the English name of an entity or topic",
        "sourceType": "the type word a source gives a record, such as Male or Time",
        "originalText": "a name in its original language",
        "translatedName": "the translation of a name",
        "dStrong": "a lexicon number",
        "wikidataId": "a Wikidata identifier",
        "tipnrTag": "the TIPNR tag of a location",
        "aiField": "which of four AI fields a description is",
        "aiModel": "the model that wrote a description",
        "generatedOn": "a date, or `unknown`",
        "aiReason": "the model's one-line reason for a suggested name match; the question holds no verse (adr-028)",
        "descriptionText": "the AI-written description, kept apart from every arc (adr-013)",
        "usfmCode": "a book code",
        "tipnrBookCode": "a book code",
        "naveBookCode": "a book code",
        "openbibleBookCode": "a book code",
        "sourceName": "the name of a source",
        "pinnedVersion": "the version of a source",
        "licence": "the licence of a source",
        "attribution": "the credit a source asks for",
        "sourceUrl": "the address of a source",
        "changeNote": "what the conversion changed",
    }.items()
}

# How the ontology files describe their terms and books. Graph content never needs these.
_DESCRIBING = {RDFS.label, RDFS.comment, OWL.versionInfo}
_TYPED = {XSD.integer, XSD.decimal, XSD.boolean, XSD.date}


def unapproved_text(graph: Graph, vocabulary: bool = False) -> list[tuple]:
    """Return (subject, predicate) for every string outside the approved places, never the string.

    Pass `vocabulary=True` only for the ontology files, which also label and comment their terms.
    """
    allowed = set(APPROVED) | (_DESCRIBING if vocabulary else set())
    return sorted(
        {
            (subject, predicate)
            for subject, predicate, value in graph
            if isinstance(value, Literal)
            and (value.datatype not in _TYPED or value.ill_typed)
            and predicate not in allowed
        }
    )
