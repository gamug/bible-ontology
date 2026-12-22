"""TASK-068: the whole geocoding conversion on invented files, through the command (FR-011, FR-014)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from geo_text import ancient, modern, resolution, sources
from rdflib import Graph
from tipnr_text import document, place

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.geocoding_import import convert
from bible_ontology.pins import InputFile, Source

TIPNR = document(["PLACE", place("Oreb@Gen.1.1=H9002")])


def pin_for(files: dict[str, str]) -> Source:
    return Source(
        "geocoding",
        "OpenBible",
        "abc",
        "CC BY 4.0",
        "Credit",
        "https://example.org",
        "Changed.",
        tuple(
            InputFile(name, f"https://example.org/{name}", hashlib.sha256(text.encode()).hexdigest())
            for name, text in files.items()
        ),
    )


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache, self.out = self.root / "cache", self.root / "out"
        patch = mock.patch("bible_ontology.geocoding_import.pinned_tipnr", return_value=TIPNR)
        patch.start()
        self.addCleanup(patch.stop)

    def run_command(self, *places: str, origins=(("m1", "wikidata"),)):
        files = {
            "ancient.jsonl": "".join(places),
            "modern.jsonl": modern(*origins),
            "source.jsonl": sources(),
        }
        folder = self.cache / "geocoding"
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                ["geocoding", "--out", str(self.out), "--cache", str(self.cache), "--jobs", "1"],
                pins={"geocoding": pin_for(files)},
            )
        return code, out.getvalue(), err.getvalue()

    def all_rows(self) -> list[list[str]]:
        text = (self.out / "geocoding.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def report(self) -> list[list[str]]:
        """The report without the read, written and left-out lines, which have their own test."""
        return [r for r in self.all_rows() if not r[2].startswith("OpenBible geocoding resolutions") or r[0]]

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["geocoding"], convert)

    def test_valid_files_convert_to_shards_that_load(self):
        code, out, err = self.run_command(ancient("a1", (500, [resolution()]), wikidata="Q1", tipnr="Oreb@Gen.1.1"))
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "geocoding").glob("*.ttl")}
        self.assertEqual(kinds, {"location", "source"})
        graph = Graph()
        for path in (self.out / "geocoding").glob("*.ttl"):
            graph.parse(path, format="turtle")
        self.assertGreater(len(graph), 8)
        self.assertIn("geocoding.report.tsv", out)

    def test_the_join_coverage_reaches_the_report(self):
        self.run_command(ancient("a1", (500, [resolution()]), tipnr="Oreb@Gen.1.1"))
        self.assertEqual(
            [r[2:] for r in self.report()],
            [["join coverage", "1 of 1 geocoded places have a TIPNR place; 1 of 1 TIPNR places have a geocoded place"]],
        )

    def test_what_was_read_written_and_left_out_reaches_the_report(self):
        self.run_command(
            ancient("a1", (500, [resolution(basis="m2", lonlat="36.0,33.0"), resolution()])),
            origins=(("m1", "wikidata"), ("m2", "osm")),
        )
        counts = {r[2]: r[3] for r in self.all_rows() if not r[0]}
        self.assertEqual(
            {k: v for k, v in counts.items() if k.startswith("OpenBible geocoding resolutions")},
            {
                "OpenBible geocoding resolutions read": "2",
                "OpenBible geocoding resolutions written": "1",
                "OpenBible geocoding resolutions left out": "1",
            },
        )

    def test_a_refusal_and_a_missing_coordinate_reach_the_report_with_their_line(self):
        code, _, err = self.run_command(
            ancient("a1", (500, [resolution(basis="m2", lonlat="36.0,33.0"), resolution(lonlat=None)])),
            origins=(("m1", "wikidata"), ("m2", "osm")),
        )
        self.assertEqual(code, 0, err)
        reasons = {r[2] for r in self.report()}
        self.assertIn("location refused: its coordinate comes from OpenStreetMap (ODbL, adr-014)", reasons)
        self.assertIn("resolution not written: it has no coordinate", reasons)

    def test_the_same_files_give_the_same_bytes(self):
        place_text = ancient("a1", (500, [resolution()]), tipnr="Oreb@Gen.1.1")
        self.run_command(place_text)
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command(place_text)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)


if __name__ == "__main__":
    unittest.main()
