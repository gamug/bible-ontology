"""Write the OpenBible geocoding candidates as `Location` nodes (FR-011, adr-011, adr-014, adr-022).

Each candidate is one `Location` with its coordinate, its confidence as the source states it, and
the Wikidata and TIPNR identifiers where the data gives them. No place is asserted and no
precedence is set between candidates. A coordinate whose modern place takes it from OpenStreetMap
is share-alike data and is refused and reported, and none of its values is written (adr-014).
"""

from collections.abc import MutableMapping
from decimal import Decimal
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import source_iri
from bible_ontology.geocoding import Parsed
from bible_ontology.openbible import Problem
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source

REFUSED = "location refused: its coordinate comes from OpenStreetMap (ODbL, adr-014)"
OPENSTREETMAP = "osm"


def location_node(place: str, identification: int, resolution: int) -> URIRef:
    """The IRI follows the place's id and the positions of the identification and resolution."""
    return URIRef(f"{BASE}id/location/{quote(f'openbible-{place}-{identification}-{resolution}', safe='')}")


def add_locations(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add a `Location` for each candidate (kind `location`) and report each refused coordinate."""
    graph = kinds.setdefault("location", Graph())
    problems: list[Problem] = []
    for c in parsed.candidates:
        if c.coordinate_source == OPENSTREETMAP:
            where = f"identification {c.identification + 1}, resolution {c.resolution + 1}"
            problems.append(Problem(c.line, c.name, REFUSED, where))
            continue
        node = location_node(c.place, c.identification, c.resolution)
        graph.add((node, RDF.type, BO.Location))
        graph.add((node, BO.longitude, Literal(c.longitude)))
        graph.add((node, BO.latitude, Literal(c.latitude)))
        graph.add((node, BO.confidence, Literal(Decimal(c.confidence))))
        if c.wikidata:
            graph.add((node, BO.wikidataId, Literal(c.wikidata)))
        if c.tipnr:
            graph.add((node, BO.tipnrTag, Literal(c.tipnr)))
        graph.add((node, BO.source, source_iri(source)))
    return problems
