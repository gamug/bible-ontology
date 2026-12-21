"""Run one shapes file over the ontology plus invented fixtures (docs/design/shacl-shape-plan.md, section 3)."""

from pathlib import Path

from fixtures import ROOT
from pyshacl import validate
from rdflib import RDF, Graph, Namespace

SH = Namespace("http://www.w3.org/ns/shacl#")
SHAPES_NS = "https://gamug.github.io/bible-ontology/shapes#"
ONTOLOGY = Path(ROOT) / "ontology"
FIXTURES = Path(ROOT) / "tests" / "fixtures" / "shapes"


def findings(shapes: str, case: str) -> set[tuple[str, str]]:
    """Return (rule name, severity) for every result of one fixture case."""
    data = Graph()
    for path in sorted(ONTOLOGY.glob("*.ttl")):
        data.parse(path, format="turtle")
    for name in ("base", case):
        data.parse(FIXTURES / shapes / f"{name}.ttl", format="turtle")

    rules = Graph().parse(ONTOLOGY / "shapes" / f"{shapes}.ttl", format="turtle")
    _, report, _ = validate(data, shacl_graph=rules, inference="none")

    found = set()
    for result in report.subjects(RDF.type, SH.ValidationResult):
        shape = str(report.value(result, SH.sourceShape)).removeprefix(SHAPES_NS)
        severity = str(report.value(result, SH.resultSeverity)).removeprefix(str(SH))
        found.add((shape, severity))
    return found
