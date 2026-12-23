"""TASK-097: the saved answers become `ai-suggested` claims in their own shard, with a report (FR-022, adr-028)."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from nave_text import document as nave_document
from output_bytes import folder_bytes
from rdflib import OWL, RDF, Graph, Literal
from tipnr_text import document as tipnr_document
from tipnr_text import form, person

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.disambiguate import MODEL, saved_path
from bible_ontology.nave import Patch
from bible_ontology.passage import BO
from bible_ontology.pins import InputFile, Source
from bible_ontology.suggestions import convert

TIPNR, NAVE = "tipnr.txt", "NavesTopicalDictionary.csv"
PATCH = Patch("ZORIN", "-Also called AARON", (), "https://example.org/z", "2026-12-22")
RECORDS = [
    ["PERSON(s)", person("Aaron@Exo.4.14=H0175"), form(unique="Aaron@Exo.4.14")],
    ["PERSON(s)", person("Abdon@Jdg.12.13=H9101"), form(unique="Abdon@Jdg.12.13")],
    ["PERSON(s)", person("Abdon@Jos.21.30=H9102"), form(unique="Abdon@Jos.21.30")],
    ["PERSON(s)", person("Abdi@1Ch.6.44=H9201"), form(unique="Abdi@1Ch.6.44")],
    ["PERSON(s)", person("Abdi@Ezr.10.26=H9202"), form(unique="Abdi@Ezr.10.26")],
]
NAVE_TEXT = nave_document(("ZORIN", "-cut off"), ("ABDON", "-A judge"), ("ABDI", "-A Levite"), ("AARON", "-A priest"))
TAGS = {
    "ABDON": {"c1": "Abdon@Jdg.12.13", "c2": "Abdon@Jos.21.30"},
    "ABDI": {"c1": "Abdi@1Ch.6.44", "c2": "Abdi@Ezr.10.26"},
}


def pin(name: str, files: dict[str, str]) -> Source:
    return Source(
        name,
        "AI",
        "abc",
        "CC BY 4.0",
        "Credit",
        "https://example.org",
        "Written by a model.",
        tuple(
            InputFile(file, f"https://example.org/{file}", hashlib.sha256(text.encode()).hexdigest())
            for file, text in files.items()
        ),
    )


class SuggestionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.files = {TIPNR: tipnr_document(*RECORDS), NAVE: NAVE_TEXT}
        folder = self.root / "inputs"
        folder.mkdir()
        for name, text in self.files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        self.paths = {name: folder / name for name in self.files}
        self.answers = self.root / "answers"
        (self.answers / MODEL).mkdir(parents=True)
        patch = mock.patch("bible_ontology.name_match.read_patch", return_value=PATCH)
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch("bible_ontology.suggestions.read_patch", return_value=PATCH)
        patch.start()
        self.addCleanup(patch.stop)

    def save(self, heading, picks=(), reason="It fits.", date="2026-12-22", **more):
        saved = {"heading": heading, "model": MODEL, "date": date, "tags": TAGS[heading], "raw": "{}"}
        saved.update(picks=list(picks), reason=reason, **more)
        saved_path(self.answers / MODEL, heading).write_text(json.dumps(saved), encoding="utf-8")

    def run_convert(self):
        return convert(self.paths, pin("name-match-ai", self.files), self.answers)

    def test_a_pick_becomes_one_labelled_claim_with_the_model_date_and_reason(self):
        self.save("ABDON", ["c2"], reason="The judge of Pirathon.")
        made = self.run_convert()
        claims = made.kinds["match"]
        found = list(claims.subjects(RDF.type, BO.NameMatch))
        self.assertEqual(len(found), 1)
        claim = found[0]
        for predicate, value in (
            (BO.method, "ai-suggested"),
            (BO.aiModel, MODEL),
            (BO.generatedOn, "2026-12-22"),
            (BO.aiReason, "The judge of Pirathon."),
        ):
            self.assertEqual(claims.value(claim, predicate), Literal(value))
        self.assertEqual(claims.value(claim, BO.aiGenerated), Literal(True))
        self.assertEqual(claims.value(claim, BO.candidateCount), Literal(2))
        self.assertEqual(list(claims.triples((None, OWL.sameAs, None))), [])

    def test_several_picks_give_several_claims(self):
        self.save("ABDON", ["c1", "c2"])
        self.assertEqual(len(set(self.run_convert().kinds["match"].subjects(RDF.type, BO.NameMatch))), 2)

    def test_each_heading_that_gives_no_claim_is_reported_with_its_reason(self):
        self.save("ABDON", [], reason="No candidate fits.")
        made = self.run_convert()
        reasons = {item.tag: item.reason for item in made.skipped if item.tag}
        self.assertEqual(reasons["ABDON"], "not suggested: the model picked no candidate")
        self.assertEqual(reasons["ABDI"], "not suggested: no saved answer")
        self.assertEqual(made.kinds, {})

    def test_a_refused_a_stale_and_an_undated_answer_are_reported_and_give_no_claim(self):
        self.save("ABDON", rejected="a pick is not one of the candidates: 'c9'")
        saved = json.loads(saved_path(self.answers / MODEL, "ABDON").read_text(encoding="utf-8"))
        saved["picks"], saved["reason"] = [], "x"
        self.save("ABDI", ["c1"], date="")
        reasons = {item.tag: item.reason for item in self.run_convert().skipped if item.tag}
        self.assertTrue(reasons["ABDON"].startswith("not suggested: the answer was refused"))
        self.assertEqual(reasons["ABDI"], "not suggested: the saved answer has no date")
        saved = json.loads(saved_path(self.answers / MODEL, "ABDI").read_text(encoding="utf-8"))
        saved["tags"] = {"c1": "Other@Gen.1.1", "c2": "Other@Gen.2.2"}
        saved["date"] = "2026-12-22"
        saved_path(self.answers / MODEL, "ABDI").write_text(json.dumps(saved), encoding="utf-8")
        again = {item.tag: item.reason for item in self.run_convert().skipped if item.tag}
        self.assertEqual(again["ABDI"], "not suggested: the saved answer is for other candidates")

    def test_the_counts_reconcile(self):
        self.save("ABDON", ["c1"])
        counts = {item.reason: item.text for item in self.run_convert().skipped if item.line is None}
        self.assertEqual(
            (
                counts["ambiguous headings read"],
                counts["ambiguous headings written"],
                counts["ambiguous headings left out"],
            ),
            ("2", "1", "1"),
        )

    def run_main(self, out, cache):
        folder = cache / "name-match-ai"
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in self.files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        with (
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
            mock.patch.dict(CONVERTERS, {"name-match-ai": lambda p, s: convert(p, s, self.answers)}),
        ):
            return main(
                ["name-match-ai", "--out", str(out), "--cache", str(cache), "--jobs", "1"],
                pins={"name-match-ai": pin("name-match-ai", self.files)},
            )

    def test_two_runs_with_the_same_answers_give_the_same_bytes(self):
        self.save("ABDON", ["c1", "c2"], reason="Two judges.")
        self.save("ABDI", [], reason="None fits.")
        cache = self.root / "cache"
        runs = []
        for number in (1, 2):
            out = self.root / f"out{number}"
            self.assertEqual(self.run_main(out, cache), 0)
            runs.append(folder_bytes(out))
        self.assertEqual(runs[0], runs[1])
        names = set(runs[0])
        self.assertIn("name-match-ai.report.tsv", names)
        self.assertTrue({"name-match-ai/match-0001.ttl", "name-match-ai/endpoint-0001.ttl"} <= names)

    def test_the_order_of_the_picks_in_an_answer_does_not_change_the_bytes(self):
        cache = self.root / "cache"
        runs = []
        for number, picks in enumerate((["c1", "c2"], ["c2", "c1"]), 1):
            self.save("ABDON", picks)
            out = self.root / f"out{number}"
            self.assertEqual(self.run_main(out, cache), 0)
            runs.append(folder_bytes(out))
        self.assertEqual(runs[0], runs[1])

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["name-match-ai"].__module__.endswith("suggestions"), True)

    def test_the_shard_passes_every_shape_and_the_deterministic_shard_is_unchanged(self):
        self.save("ABDON", ["c1", "c2"])
        cache, out = self.root / "cache", self.root / "out"
        for source in ("name-match", "name-match-ai"):
            folder = cache / source
            folder.mkdir(parents=True)
            for name, text in self.files.items():
                (folder / name).write_text(text, encoding="utf-8", newline="")

        def command(source):
            pins = {source: pin(source, self.files)}
            with (
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
                mock.patch.dict(CONVERTERS, {"name-match-ai": lambda p, s: convert(p, s, self.answers)}),
            ):
                return main([source, "--out", str(out), "--cache", str(cache), "--jobs", "1"], pins=pins)

        self.assertEqual(command("name-match"), 0)
        before = {p.name: p.read_bytes() for p in (out / "name-match").glob("*.ttl")}
        self.assertEqual(command("name-match-ai"), 0)
        after = {p.name: p.read_bytes() for p in (out / "name-match").glob("*.ttl")}
        self.assertEqual(before, after)
        graph = Graph()
        for path in (out / "name-match-ai").glob("*.ttl"):
            graph.parse(path, format="turtle")
        self.assertEqual(len(set(graph.subjects(RDF.type, BO.NameMatch))), 2)
        self.assertEqual(len(set(graph.subjects(RDF.type, BO.Source))), 1)
        self.assertTrue((out / "name-match-ai.report.tsv").is_file())


if __name__ == "__main__":
    unittest.main()
