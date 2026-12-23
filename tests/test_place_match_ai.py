"""TASK-105: the saved place answers become `ai-suggested` place-match claims in their own shard (FR-023, adr-030)."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from geo_text import ancient, modern, sources
from rdflib import OWL, RDF, Graph, Literal, URIRef
from tipnr_text import document, person, place

from bible_ontology import run_all
from bible_ontology.convert import CONVERTERS, main
from bible_ontology.disambiguate import MODEL, saved_path
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import InputFile, Source
from bible_ontology.place_match import convert as convert_same_name
from bible_ontology.place_match_ai import convert

TIPNR = "tipnr.txt"
RECORDS = [
    ["PLACE", place("Hebron@Gen.23.2=H9001")],
    ["PLACE", place("Salem@Gen.14.18=H9002")],
    ["PLACE", place("Salem@Gen.99.1=H9008")],
    ["PLACE", place("Salem@Psa.76.2=H9003")],
    ["PLACE", place("Oreb@Gen.1.1=H9004")],
]
PLACES = (
    ancient("g1", tipnr="Hebron@Gen.9.9"),  # one same-name candidate: done by the deterministic converter
    ancient("g2", tipnr="Salem@Gen.1.1"),  # three candidates: group A
    ancient("g3", tipnr="Nowhere@Gen.1.1"),  # no same-name candidate: group B, answered through Wikidata
    ancient("g4", tipnr="Oreb@Gen.1.1"),  # joined by exact tag: left alone
    ancient("g6"),  # no tag: group B, its answer was refused
    ancient("g11", tipnr="Lost@Gen.1.1"),  # group B, no candidate, in the list
    ancient("g12", tipnr="Gone@Gen.1.1"),  # group B, no answer and not in the list
)
SALEM = {"c1": "Salem@Gen.14.18", "c2": "Salem@Gen.99.1", "c3": "Salem@Psa.76.2"}


def node(tag: str) -> URIRef:
    return URIRef(f"{BASE}id/place/{tag.replace('@', '%40')}")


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


class PlaceMatchAiTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.files = {
            TIPNR: document(*RECORDS),
            "ancient.jsonl": "".join(PLACES),
            "modern.jsonl": modern(),
            "source.jsonl": sources(),
        }
        folder = self.root / "inputs"
        folder.mkdir()
        for name, text in self.files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        self.paths = {name: folder / name for name in self.files}
        self.answers = self.root / "answers"
        self.places = self.answers / MODEL / "places"
        self.places.mkdir(parents=True)

    def save(self, place_id, picks=(), tags=None, reason="It fits.", date="2026-12-22", **more):
        saved = {"heading": f"Name {place_id}", "place": place_id, "model": more.pop("model", MODEL), "date": date}
        saved.update(tags=SALEM if tags is None else tags, raw="{}", **more)
        if "rejected" not in more:
            saved.update(picks=list(picks), reason=reason)
        saved_path(self.places, place_id).write_text(json.dumps(saved), encoding="utf-8")

    def no_candidate(self, *ids):
        entries = [{"place": i, "name": f"Name {i}"} for i in ids]
        (self.answers / MODEL / "places-no-candidate.json").write_text(json.dumps(entries), encoding="utf-8")

    def run_convert(self):
        return convert(self.paths, pin("place-match-ai", self.files), self.answers)

    def reasons(self, made):
        return {item.tag: item.reason for item in made.skipped if item.tag}

    def test_a_pick_becomes_one_labelled_claim_with_the_model_date_reason_and_candidate_count(self):
        self.save("g2", ["c2"], reason="The Salem of the judge.")
        claims = self.run_convert().kinds["match"]
        found = list(claims.subjects(RDF.type, BO.PlaceMatch))
        self.assertEqual(len(found), 1)
        claim = found[0]
        for predicate, value in (
            (BO.method, "ai-suggested"),
            (BO.aiModel, MODEL),
            (BO.generatedOn, "2026-12-22"),
            (BO.aiReason, "The Salem of the judge."),
            (BO.geocodedPlaceId, "g2"),
        ):
            self.assertEqual(claims.value(claim, predicate), Literal(value))
        self.assertEqual(claims.value(claim, BO.aiGenerated), Literal(True))
        self.assertEqual(claims.value(claim, BO.candidateCount), Literal(3))
        self.assertEqual(claims.value(claim, BO.placeMatchTarget), node("Salem@Gen.99.1"))
        self.assertEqual(list(claims.triples((None, OWL.sameAs, None))), [])

    def test_a_place_with_several_picks_gives_several_claims(self):
        self.save("g2", ["c1", "c3"])
        made = self.run_convert()
        claims = made.kinds["match"]
        targets = {claims.value(c, BO.placeMatchTarget) for c in claims.subjects(RDF.type, BO.PlaceMatch)}
        self.assertEqual(targets, {node("Salem@Gen.14.18"), node("Salem@Psa.76.2")})
        self.assertEqual(len(set(made.kinds["endpoint"].subjects(RDF.type, BO.Place))), 2)

    def test_the_wikidata_path_may_give_one_candidate_and_the_claim_is_then_not_ambiguous(self):
        self.save("g3", ["c1"], tags={"c1": "Hebron@Gen.23.2"})
        claims = self.run_convert().kinds["match"]
        claim = next(claims.subjects(RDF.type, BO.PlaceMatch))
        self.assertEqual(claims.value(claim, BO.candidateCount), Literal(1))
        self.assertNotIn((claim, BO.ambiguous, Literal(True)), claims)

    def test_places_without_a_pick_are_reported_with_the_reason(self):
        self.save("g2", [], reason="No Salem fits.")
        self.save("g6", rejected="a pick is not one of the candidates: 'c9'")
        self.no_candidate("g11")
        made = self.run_convert()
        reasons = self.reasons(made)
        self.assertEqual(reasons["g2"], "not suggested: the model picked no candidate")
        self.assertTrue(reasons["g6"].startswith("not suggested: the answer was refused"))
        self.assertIn("'c9'", next(i.text for i in made.skipped if i.tag == "g6") + reasons["g6"])
        self.assertEqual(
            reasons["g11"], "no candidate: no TIPNR place has the name of this place or its Wikidata entity"
        )
        self.assertEqual(reasons["g12"], "not suggested: no saved answer")
        self.assertNotIn("g1", reasons)  # one same-name candidate: the deterministic converter
        self.assertNotIn("g4", reasons)  # joined by tag
        self.assertEqual(made.kinds, {})

    def test_the_places_with_picks_are_listed(self):
        self.save("g2", ["c1", "c3"], reason="Two Salems.")
        made = self.run_convert()
        item = next(i for i in made.skipped if i.tag == "g2")
        self.assertEqual(item.reason, "suggested: 2 pick(s)")
        self.assertEqual(item.text, "Salem@Gen.14.18; Salem@Psa.76.2")

    def test_a_pick_with_an_unknown_tag_or_a_missing_place_is_reported_and_not_written(self):
        self.save("g2", ["c1"], tags={**SALEM, "c1": "Salem@Gen.14.18"})
        self.save("g3", ["c1"], tags={"c1": "Nowhere@Gen.7.7"})  # a tag that is no TIPNR place
        self.save("g6", ["c9"], tags={"c1": "Hebron@Gen.23.2"})  # a pick that is none of the candidates
        self.save("g99", ["c1"], tags={"c1": "Hebron@Gen.23.2"})  # a place that does not exist
        made = self.run_convert()
        reasons = self.reasons(made)
        self.assertEqual(reasons["g3"], "not suggested: the picked tag is not a TIPNR place")
        self.assertEqual(reasons["g6"], "not suggested: the pick is not one of the candidates")
        self.assertNotIn("g99", reasons)  # no such place in the geocoding data: its file is not read
        claims = made.kinds["match"]
        self.assertEqual(
            {str(claims.value(c, BO.geocodedPlaceId)) for c in claims.subjects(RDF.type, BO.PlaceMatch)}, {"g2"}
        )

    def test_an_answer_for_other_candidates_or_with_no_date_is_not_used(self):
        self.save("g2", ["c1"], tags={"c1": "Salem@Gen.14.18", "c2": "Salem@Gen.99.1"})
        self.save("g3", ["c1"], tags={"c1": "Hebron@Gen.23.2"}, date="")
        reasons = self.reasons(self.run_convert())
        self.assertEqual(reasons["g2"], "not suggested: the saved answer is for other candidates")
        self.assertEqual(reasons["g3"], "not suggested: the saved answer has no date")

    def write_raw(self, place_id, text):
        saved_path(self.places, place_id).write_text(text, encoding="utf-8")

    def test_a_file_that_is_json_but_malformed_is_reported_as_damaged_and_never_raises(self):
        good = {"place": "g2", "model": MODEL, "date": "2026-12-22", "tags": SALEM, "picks": ["c1"], "reason": "x"}
        bad = {
            "g2": {**good, "reason": "  "},
            "g3": {k: v for k, v in good.items() if k != "model"} | {"place": "g3"},
            "g6": {**good, "place": "g6", "picks": [["c1"]]},
            "g11": {**good, "place": "g11", "tags": {"c1": ["Salem@Gen.14.18"]}},
            "g12": {**good, "place": "g12", "tags": [1]},
        }
        for place_id, saved in bad.items():
            self.write_raw(place_id, json.dumps(saved))
        made = self.run_convert()
        self.assertEqual(
            {i.tag: i.reason for i in made.skipped if i.tag},
            dict.fromkeys(bad, "not suggested: the saved answer is damaged"),
        )
        self.write_raw("g2", "[1, 2]")
        self.write_raw("g3", "{not json")
        self.no_candidate("g3", "g11")
        reasons = self.reasons(self.run_convert())
        self.assertEqual(reasons["g2"], "not suggested: the saved answer is damaged")
        self.assertEqual(reasons["g3"], "not suggested: the saved answer is damaged")  # damaged, not "no candidate"

    def test_stale_candidates_are_checked_before_the_refused_answer(self):
        self.save("g2", rejected="nope", tags={"c1": "Salem@Gen.14.18"})
        self.assertEqual(
            self.reasons(self.run_convert())["g2"], "not suggested: the saved answer is for other candidates"
        )

    def test_a_file_for_another_place_is_stale(self):
        self.save("g2", ["c1"])
        saved = json.loads(saved_path(self.places, "g2").read_text(encoding="utf-8"))
        saved["place"] = "g3"
        self.write_raw("g2", json.dumps(saved))
        made = self.run_convert()
        self.assertEqual(self.reasons(made)["g2"], "not suggested: the saved answer is for other candidates")
        self.assertEqual(made.kinds, {})

    def test_the_saved_model_is_written_not_the_default(self):
        self.save("g2", ["c1"], model="other-model")
        claims = self.run_convert().kinds["match"]
        claim = next(claims.subjects(RDF.type, BO.PlaceMatch))
        self.assertEqual(claims.value(claim, BO.aiModel), Literal("other-model"))

    def test_the_report_items_are_sorted_by_place_id(self):
        self.save("g2", ["c1"])
        self.no_candidate("g11")
        tags = [i.tag for i in self.run_convert().skipped if i.tag]
        self.assertEqual(tags, sorted(tags))

    def test_a_pick_naming_a_real_tipnr_tag_that_is_no_place_is_reported_and_not_written(self):
        records = [*RECORDS, ["PERSON(s)", person("Aaron@Exo.4.14=H0175")]]
        (self.root / "inputs" / TIPNR).write_text(document(*records), encoding="utf-8", newline="")
        self.save("g3", ["c1"], tags={"c1": "Aaron@Exo.4.14"})
        made = self.run_convert()
        self.assertEqual(self.reasons(made)["g3"], "not suggested: the picked tag is not a TIPNR place")
        self.assertEqual(made.kinds, {})

    def patch_saved(self, place_id, **changes):
        path = saved_path(self.places, place_id)
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved.update(changes)
        path.write_text(json.dumps(saved), encoding="utf-8")

    def test_a_whitespace_model_or_a_whitespace_or_non_string_date_is_damaged(self):
        damaged = "not suggested: the saved answer is damaged"
        for change in ({"model": "  "}, {"date": "  "}, {"date": 20261222}, {"date": ["2026"]}):
            with self.subTest(change=change):
                self.save("g2", ["c1"])
                self.patch_saved("g2", **change)
                self.assertEqual(self.reasons(self.run_convert())["g2"], damaged)

    def test_a_missing_or_empty_date_is_the_no_date_reason(self):
        self.save("g2", ["c1"], date="")
        self.assertEqual(self.reasons(self.run_convert())["g2"], "not suggested: the saved answer has no date")

    def test_the_json_nested_too_deep_to_read_is_damaged(self):
        self.write_raw("g2", "[" * 100000)
        self.assertEqual(self.reasons(self.run_convert())["g2"], "not suggested: the saved answer is damaged")

    def test_duplicate_picks_collapse_to_one_claim(self):
        self.save("g2", ["c1", "c1"])
        made = self.run_convert()
        self.assertEqual(len(set(made.kinds["match"].subjects(RDF.type, BO.PlaceMatch))), 1)
        self.assertEqual(next(i for i in made.skipped if i.tag == "g2").reason, "suggested: 1 pick(s)")

    def test_no_pick_with_a_blank_reason_is_none_fit_and_a_non_string_reason_is_damaged(self):
        self.save("g2", [], reason="  ")
        item = next(i for i in self.run_convert().skipped if i.tag == "g2")
        self.assertEqual(item.reason, "not suggested: the model picked no candidate")
        self.save("g2", [], reason=5)
        self.assertEqual(self.reasons(self.run_convert())["g2"], "not suggested: the saved answer is damaged")

    def test_the_none_fit_detail_carries_the_saved_reason(self):
        self.save("g2", [], reason="No Salem fits.")
        item = next(i for i in self.run_convert().skipped if i.tag == "g2")
        self.assertEqual(item.text, "No Salem fits.")

    def test_a_falsy_rejected_value_still_marks_the_answer_refused(self):
        for value in ("", None, 0):
            with self.subTest(value=value):
                self.save("g2", rejected=value)
                self.assertTrue(
                    self.reasons(self.run_convert())["g2"].startswith("not suggested: the answer was refused")
                )

    def test_the_counts_reconcile(self):
        self.save("g2", ["c1"])
        self.save("g3", [], tags={"c1": "Hebron@Gen.23.2"})
        self.no_candidate("g11")
        counts = {i.reason: i.text for i in self.run_convert().skipped if i.line is None and not i.tag}
        self.assertEqual(
            (counts["places read"], counts["places written"], counts["places left out"]),
            ("5", "1", "4"),
        )
        self.assertEqual(counts["places with no candidate"], "1")

    def test_the_converter_is_registered_and_is_not_in_run_all(self):
        self.assertIs(CONVERTERS["place-match-ai"].__module__.endswith("place_match_ai"), True)
        self.assertNotIn("place-match-ai", run_all.ORDER)

    def command(self, source, out, cache):
        pins = {source: pin(source, self.files)}
        with (
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
            mock.patch.dict(CONVERTERS, {"place-match-ai": lambda p, s: convert(p, s, self.answers)}),
        ):
            return main([source, "--out", str(out), "--cache", str(cache), "--jobs", "1"], pins=pins)

    def prepare(self, cache):
        for source in ("place-match", "place-match-ai"):
            folder = cache / source
            folder.mkdir(parents=True)
            for name, text in self.files.items():
                (folder / name).write_text(text, encoding="utf-8", newline="")

    def test_the_shard_passes_every_shape_is_its_own_and_leaves_the_deterministic_one_unchanged(self):
        self.save("g2", ["c1", "c2"])
        cache, out = self.root / "cache", self.root / "out"
        self.prepare(cache)
        with mock.patch.dict(CONVERTERS, {"place-match": convert_same_name}):
            self.assertEqual(self.command("place-match", out, cache), 0)
        before = {p.name: p.read_bytes() for p in (out / "place-match").glob("*.ttl")}
        self.assertEqual(self.command("place-match-ai", out, cache), 0)
        after = {p.name: p.read_bytes() for p in (out / "place-match").glob("*.ttl")}
        self.assertEqual(before, after)
        graph = Graph()
        for path in (out / "place-match-ai").glob("*.ttl"):
            graph.parse(path, format="turtle")
        self.assertEqual(len(set(graph.subjects(RDF.type, BO.PlaceMatch))), 2)
        self.assertEqual(len(set(graph.subjects(RDF.type, BO.Source))), 1)
        self.assertTrue((out / "place-match-ai.report.tsv").is_file())

    def test_two_runs_are_byte_identical(self):
        self.save("g2", ["c1", "c2"])
        self.save("g6", rejected="no")
        cache = self.root / "cache"
        self.prepare(cache)
        runs = []
        for number in (1, 2):
            out = self.root / f"out{number}"
            self.assertEqual(self.command("place-match-ai", out, cache), 0)
            runs.append({str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()})
        self.assertEqual(runs[0], runs[1])
        self.assertIn("place-match-ai.report.tsv", " ".join(runs[0]))


if __name__ == "__main__":
    unittest.main()
