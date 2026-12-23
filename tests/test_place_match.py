"""TASK-102: the same-name converter links a geocoded place to the one unjoined TIPNR place of its name (adr-030)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from geo_text import ancient, modern, sources
from rdflib import RDF, Graph, URIRef
from tipnr_text import document, place, row

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import InputFile, Source
from bible_ontology.place_match import convert

TIPNR = "tipnr.txt"
LINK = "https://x/@1.5,2.5,14z"
RECORDS = [
    ["PLACE", place("Hebron@Gen.23.2=H9001")],  # one unjoined place of the name Hebron
    ["PLACE", place("Salem@Psa.76.2=H9003")],  # three unjoined places of the name Salem, not in tag order
    ["PLACE", place("Salem@Gen.99.1=H9008")],
    ["PLACE", place("Salem@Gen.14.18=H9002")],
    ["PLACE", place("Oreb@Gen.1.1=H9004")],  # joined to a geocoded place by its exact tag
    ["PLACE", place("Oreb@Deu.1.1=H9005")],  # unjoined, of the same name as a joined one
    ["PLACE", place("Zion@2Sa.5.7=H9006")],  # matched by name whatever the case
    ["PLACE", place("Bethel@Gen.28.19=H9009")],  # matched by a name with spaces around it
    ["PLACE+PERSON", row("Etam@1Ch.4.3-=H9007", "Etam", "", "", LINK, "", ">", "#s", "Place")],
]
PLACES = (
    ancient("g1", tipnr="Hebron@Gen.9.9"),  # a tag that is no TIPNR place, one candidate by name
    ancient("g2", tipnr="Salem@Gen.1.1"),  # three candidates
    ancient("g3", tipnr="Nowhere@Gen.1.1"),  # no candidate
    ancient("g4", tipnr="Oreb@Gen.1.1"),  # an exact-tag join: left alone
    ancient("g5", tipnr="Oreb@Num.5.5"),  # the joined Oreb is no candidate, the other one is
    ancient("g6"),  # no tag
    ancient("g7", tipnr="ZION@Isa.1.1"),  # the case is not compared
    ancient("g8", tipnr="Etam@Gen.1.1"),  # a place that is also a person is a candidate
    ancient("g9", tipnr=" Bethel @Gen.1.1"),  # the spaces around the name are not compared
    ancient("g10", tipnr="Zion@Psa.2.6"),  # the same TIPNR place as g7: reported, not prevented
)


def node(tag: str) -> URIRef:
    return URIRef(f"{BASE}id/place/{tag.replace('@', '%40')}")


def pin_for(files: dict[str, str]) -> Source:
    return Source(
        "place-match",
        "Derived",
        "abc",
        "CC BY 4.0",
        "Credit",
        "https://example.org",
        "Matched by name.",
        tuple(
            InputFile(name, f"https://example.org/{name}", hashlib.sha256(text.encode()).hexdigest())
            for name, text in files.items()
        ),
    )


class PlaceMatchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache, self.out = self.root / "cache", self.root / "out"

    def run_command(self, places=PLACES, records=RECORDS, jobs="1"):
        files = {
            TIPNR: document(*records),
            "ancient.jsonl": "".join(places),
            "modern.jsonl": modern(),
            "source.jsonl": sources(),
        }
        folder = self.cache / "place-match"
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                ["place-match", "--out", str(self.out), "--cache", str(self.cache), "--jobs", jobs],
                pins={"place-match": pin_for(files)},
            )
        return code, out.getvalue(), err.getvalue()

    def graph(self) -> Graph:
        graph = Graph()
        for path in (self.out / "place-match").glob("*.ttl"):
            graph.parse(path, format="turtle")
        return graph

    def report(self) -> list[list[str]]:
        text = (self.out / "place-match.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def matches(self) -> dict[str, URIRef]:
        graph = self.graph()
        found = {}
        for claim in graph.subjects(RDF.type, BO.PlaceMatch):
            found[str(graph.value(claim, BO.geocodedPlaceId))] = graph.value(claim, BO.placeMatchTarget)
        return found

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["place-match"], convert)

    def test_one_same_name_candidate_gives_one_claim_and_the_others_give_none(self):
        code, _, err = self.run_command()
        self.assertEqual(code, 0, err)
        self.assertEqual(
            self.matches(),
            {
                "g1": node("Hebron@Gen.23.2"),
                "g5": node("Oreb@Deu.1.1"),
                "g7": node("Zion@2Sa.5.7"),
                "g8": node("Etam@1Ch.4.3-"),
                "g9": node("Bethel@Gen.28.19"),
                "g10": node("Zion@2Sa.5.7"),
            },
        )

    def test_the_claim_is_a_name_match_with_one_candidate_and_the_target_is_written_as_a_place(self):
        self.run_command()
        graph = self.graph()
        claim = next(graph.subjects(BO.geocodedPlaceId, None))
        self.assertEqual(str(graph.value(claim, BO.method)), "name-match")
        self.assertEqual(int(graph.value(claim, BO.candidateCount)), 1)
        self.assertFalse(bool(graph.value(claim, BO.ambiguous)))
        self.assertIn((graph.value(claim, BO.placeMatchTarget), RDF.type, BO.Place), graph)

    def test_several_candidates_none_and_no_tag_are_reported_with_the_reason_and_write_nothing(self):
        self.run_command()
        rows = {r[1]: r[2:] for r in self.report() if r[1]}
        self.assertEqual(
            rows,
            {
                "g2": [
                    "ambiguous: several unjoined TIPNR places have the same name",
                    "Salem@Gen.14.18; Salem@Gen.99.1; Salem@Psa.76.2",
                ],
                "g3": ["not matched: no unjoined TIPNR place has the same name", "Nowhere@Gen.1.1"],
                "g6": ["not matched: no tag; left to the AI step", ""],
                "Zion@2Sa.5.7": ["shared: several geocoded places match this TIPNR place", "g10; g7"],
            },
        )

    def test_an_exact_tag_join_gives_nothing_and_is_not_reported_as_a_problem(self):
        self.run_command()
        self.assertNotIn("g4", self.matches())
        self.assertNotIn("g4", {r[1] for r in self.report()})

    def test_the_counts_reconcile_and_name_each_group(self):
        self.run_command()
        counts = {r[2]: r[3] for r in self.report() if not r[0] and not r[1]}
        self.assertEqual(counts["geocoded places read"], "10")
        self.assertEqual(counts["geocoded places written"], "6")
        self.assertEqual(counts["geocoded places left out"], "4")
        self.assertEqual(counts["TIPNR places matched by more than one geocoded place"], "1")
        self.assertEqual(counts["geocoded places that match a shared TIPNR place"], "2")
        self.assertEqual(counts["geocoded places joined by exact tag, left alone"], "1")
        self.assertEqual(counts["geocoded places with several candidates"], "1")
        self.assertEqual(counts["geocoded places with no candidate"], "1")
        self.assertEqual(counts["geocoded places with no tag"], "1")

    def test_the_shape_check_passes_and_the_shards_are_a_match_an_endpoint_and_a_source(self):
        code, _, err = self.run_command()
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "place-match").glob("*.ttl")}
        self.assertEqual(kinds, {"match", "endpoint", "source"})

    def test_no_match_writes_no_claim_shard(self):
        code, _, err = self.run_command(places=(ancient("g3", tipnr="Nowhere@Gen.1.1"),))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.matches(), {})

    def test_a_rerun_and_more_workers_give_the_same_bytes(self):
        self.run_command()
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command(jobs="2")
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)

    def test_the_order_of_the_input_does_not_change_the_output(self):
        self.run_command()
        first = {p.name: p.read_bytes() for p in (self.out / "place-match").glob("*.ttl")}
        self.run_command(places=tuple(reversed(PLACES)), records=list(reversed(RECORDS)))
        self.assertEqual({p.name: p.read_bytes() for p in (self.out / "place-match").glob("*.ttl")}, first)


if __name__ == "__main__":
    unittest.main()
