"""TASK-104: the place question and the resumable run of the geocoded place matches (adr-030, adr-028)."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from geo_text import TIPNR as TIPNR_SOURCE
from geo_text import WIKIDATA, modern, sources
from tipnr_text import document, form, row, strong

from bible_ontology import disambiguate as d
from bible_ontology import place_jobs as pj

KEY = "invented-placeholder-for-tests"
COORDINATES = "11.1111,22.2222"
SENTINELS = ("zq81xz", "Q987654321", COORDINATES, "11.1111", "ModernSentinel", "Zzz.9.9", "thumb-sentinel")


def tipnr_place(tag, description, refs="Gen.1.1", short=None):
    head = row(tag, description, "", "", "https://x/@1,2,14z", "https://x/@1,2", ">", "#summary", "Place")
    fields = ["@Briefest= ", f"@Brief= {description}", *([f"@Short= {short}"] if short else [])]
    unique = tag.split("-")[0]
    return ["PLACE", head, form(unique=unique, dstrong=strong("H9001"), translated="x", refs=refs), *fields]


RECORDS = [
    tipnr_place("Salem@Gen.14.18=H9002", "City of Melchizedek", "Gen.14.18; Gen.14.19", "A city of Canaan"),
    tipnr_place("Salem@Psa.76.2=H9003", "A poetic name of Jerusalem", "Psa.76.2"),
    tipnr_place("Zion@2Sa.5.7=H9006", "Fortress of Jerusalem", "2Sa.5.7"),
    tipnr_place("Hebron@Gen.23.2=H9001", "City of the patriarchs", "Gen.23.2"),
    tipnr_place("Nobody@Gen.1.1=H9010", "Never matched", "Gen.1.1"),
]


def geocoded(ident, name, *, tag=None, wikidata=None, types=("city",), verses=("Gen.1.1",)):
    linked: dict = {}
    if wikidata:
        linked[WIKIDATA] = {"id": wikidata}
    if tag:
        linked[TIPNR_SOURCE] = {"id": tag}
    row_ = {
        "id": ident,
        "friendly_id": name,
        "types": list(types),
        "linked_data": linked,
        "media": {"thumbnail": {"file": "thumb-sentinel.jpg"}},
        "verses": [{"osis": v, "readable": v} for v in verses],
        "identifications": [
            {
                "id": "m1",
                "description": "<modern>ModernSentinel Town</modern>",
                "score": {"time_total": 5},
                "resolutions": [{"lonlat": COORDINATES, "modern_basis_id": "m1"}],
            }
        ],
    }
    return json.dumps(row_) + "\n"


TWELVE = tuple(f"Gen.1.{n}" for n in range(1, 13))
PLACES = (
    geocoded("zq81xz", "Salem", tag="Salem@Zzz.9.9", wikidata="Q987654321", types=("city", "town"), verses=TWELVE),
    geocoded("b-id", "Mount Sion", wikidata="Q555", types=("mountain",), verses=("Psa.2.6",)),
    geocoded("c-id", "Ziyon", types=("hill",), verses=("Isa.1.1",)),
    geocoded("d-id", "Atlantis"),
    geocoded("e-id", "Hebron", tag="Hebron@Gen.1.1"),  # one same-name candidate: not asked
    geocoded("f-id", "Joined", tag="Nobody@Gen.1.1"),  # joined by exact tag: not asked
)

ENTITIES = {
    "Q555": ("Zion", "hill in Jerusalem", ["Sion"]),
    "Q1": ("Nothing", "a thing", []),
    "Q2": ("Zion Hill", "ridge in Jerusalem", ["Zion"]),
    "Q3": ("Zion Again", "the same ridge", ["Zion"]),
    "Q5": ("Zion", "a hill", []),
    "Q6": ("Hebron", "a town", []),
}
SEARCHES = {"Ziyon": ["Q1", "Q2"], "Atlantis": [], "Dup": ["Q2", "Q3"], "Order": ["Q5", "Q6"]}


class FakeWikidata:
    def __init__(self):
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        if query["action"] == "wbsearchentities":
            return json.dumps({"search": [{"id": i} for i in SEARCHES.get(query["search"], [])]})
        found = {}
        for qid in query["ids"].split("|"):
            label, description, aliases = ENTITIES[qid]
            found[qid] = {
                "labels": {"en": {"value": label}},
                "descriptions": {"en": {"value": description}},
                "aliases": {"en": [{"value": a} for a in aliases]},
            }
        return json.dumps({"entities": found})


class FakeDeepseek:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, messages, model, key):
        self.calls.append((messages, model, key))
        reply = self.replies.pop(0) if self.replies else '{"picks": ["c1"], "reason": "fits"}'
        if isinstance(reply, Exception):
            raise reply
        return reply


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        folder = self.root / "sources" / "place-match"
        folder.mkdir(parents=True)
        files = {
            "tipnr.txt": document(*RECORDS),
            "ancient.jsonl": "".join(PLACES),
            "modern.jsonl": modern(("m1", None)),
            "source.jsonl": sources(),
        }
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        self.out, self.wd = self.root / "out", self.root / "wd"

    def plan(self):
        return pj.collect(self.root / "sources")

    def run_places(self, deepseek, wikidata=None, **kwargs):
        return pj.run(
            self.plan(),
            deepseek,
            KEY,
            self.out,
            wikidata_folder=self.wd,
            wikidata_transport=wikidata or FakeWikidata(),
            sleep=lambda _: None,
            **kwargs,
        )

    def only(self, *places):
        """Replace the geocoded places of the fixture."""
        path = self.root / "sources" / "place-match" / "ancient.jsonl"
        path.write_text("".join(places), encoding="utf-8", newline="")

    def prompt(self, deepseek, index=0):
        return deepseek.calls[index][0][1]["content"]


class PlaceTest(Base):
    def test_the_places_to_ask_are_the_several_candidate_and_the_unmatched_ones(self):
        plan = self.plan()
        self.assertEqual(plan.group_a, ["zq81xz"])
        self.assertEqual(plan.group_b, ["b-id", "c-id", "d-id"])

    def test_group_a_question_is_exact_and_sends_at_most_ten_verses(self):
        fake = FakeDeepseek()
        wikidata = FakeWikidata()
        self.run_places(fake, wikidata, limit=1)
        self.assertEqual(wikidata.calls, [])  # group A needs no Wikidata call
        expected = (
            "Place: Salem\n"
            "Types: city, town\n"
            "Verses: Gen.1.1, Gen.1.2, Gen.1.3, Gen.1.4, Gen.1.5, Gen.1.6, Gen.1.7, Gen.1.8, Gen.1.9, Gen.1.10\n"
            "Candidates:\n"
            "c1: Salem, Place, PLACE. City of Melchizedek | A city of Canaan. Verses: Gen.14.18, Gen.14.19\n"
            "c2: Salem, Place, PLACE. A poetic name of Jerusalem. Verses: Psa.76.2"
        )
        self.assertEqual(self.prompt(fake), expected)
        self.assertEqual(fake.calls[0][0][0]["content"], pj.SYSTEM)

    def test_group_b_by_wikidata_id_sees_the_label_and_description(self):
        fake, wikidata = FakeDeepseek(), FakeWikidata()
        self.run_places(fake, wikidata)
        expected = (
            "Place: Mount Sion\n"
            "Types: mountain\n"
            "Verses: Psa.2.6\n"
            "Wikidata: Zion - hill in Jerusalem\n"
            "Candidates:\n"
            "c1: Zion, Place, PLACE. Fortress of Jerusalem. Verses: 2Sa.5.7"
        )
        self.assertIn(expected, [self.prompt(fake, i) for i in range(len(fake.calls))])
        queries = [parse_qs(urlparse(u).query)["action"][0] for u in wikidata.calls]
        self.assertIn("wbgetentities", queries)

    def test_group_b_by_search_pools_every_hit_and_matches_an_alias(self):
        fake = FakeDeepseek()
        self.run_places(fake)
        texts = [self.prompt(fake, i) for i in range(len(fake.calls))]
        found = [t for t in texts if t.startswith("Place: Ziyon")]
        self.assertEqual(len(found), 1)
        self.assertIn("Wikidata: Zion Hill - ridge in Jerusalem\n", found[0])
        self.assertNotIn("Nothing", found[0])  # a hit that gave no candidate is not shown
        self.assertIn("c1: Zion, Place, PLACE.", found[0])

    def test_a_place_with_no_candidate_is_not_asked_and_is_listed(self):
        fake = FakeDeepseek()
        counts = self.run_places(fake)
        self.assertEqual(counts["no candidate"], 1)
        self.assertEqual(len(fake.calls), 3)
        self.assertFalse(any(self.prompt(fake, i).startswith("Place: Atlantis") for i in range(3)))
        listed = json.loads((self.out / d.MODEL / "places-no-candidate.json").read_text(encoding="utf-8"))
        self.assertEqual(listed, [{"place": "d-id", "name": "Atlantis"}])

    def test_nothing_forbidden_is_sent(self):
        fake = FakeDeepseek()
        self.run_places(fake)
        for messages, _, key in fake.calls:
            text = json.dumps(messages)
            for sentinel in SENTINELS:
                self.assertNotIn(sentinel, text)
            for tag in ("Salem@", "Zion@", "@Gen", "@Psa", "@2Sa"):
                self.assertNotIn(tag, text)
            self.assertEqual(key, KEY)

    def test_answers_are_saved_one_file_per_place_under_places(self):
        fake = FakeDeepseek('{"picks": ["c1", "c2"], "reason": "both"}')
        counts = self.run_places(fake)
        self.assertEqual((counts["asked"], counts["reused"], counts["rejected"]), (3, 0, 0))
        folder = self.out / d.MODEL / "places"
        self.assertEqual(len(list(folder.glob("*.json"))), 3)
        saved = json.loads(pj.saved_path(folder, "zq81xz").read_text(encoding="utf-8"))
        self.assertEqual(saved["place"], "zq81xz")
        self.assertEqual(saved["heading"], "Salem")
        self.assertEqual(saved["tags"], {"c1": "Salem@Gen.14.18", "c2": "Salem@Psa.76.2"})
        self.assertEqual((saved["picks"], saved["model"]), (["c1", "c2"], d.MODEL))
        self.assertEqual(saved["raw"], '{"picks": ["c1", "c2"], "reason": "both"}')
        self.assertTrue({"date", "raw", "reason"} <= set(saved))
        self.assertEqual(list((self.out / d.MODEL).glob("*.json")), [self.out / d.MODEL / "places-no-candidate.json"])

    def test_a_stopped_run_resumes_and_a_rerun_costs_nothing(self):
        wikidata = FakeWikidata()
        self.run_places(FakeDeepseek(), wikidata, limit=2)
        fake = FakeDeepseek()
        counts = self.run_places(fake, wikidata)
        self.assertEqual((counts["asked"], counts["reused"], len(fake.calls)), (1, 2, 1))
        again, offline = FakeDeepseek(), FakeWikidata()
        counts = self.run_places(again, offline)
        self.assertEqual((counts["asked"], counts["reused"], again.calls), (0, 3, []))
        self.assertEqual(offline.calls, [])  # saved places and cached replies need no call

    def test_limit_stops_after_that_many_questions(self):
        fake = FakeDeepseek()
        self.run_places(fake, limit=2)
        self.assertEqual(len(fake.calls), 2)

    def test_a_pick_outside_the_candidates_is_rejected_and_saved_as_such(self):
        bad = '{"picks": ["c9"], "reason": "x"}'
        fake = FakeDeepseek(bad, bad, bad)
        counts = self.run_places(fake, limit=1)
        self.assertEqual((counts["rejected"], len(fake.calls)), (1, d.REASKS + 1))
        saved = json.loads(pj.saved_path(self.out / d.MODEL / "places", "zq81xz").read_text(encoding="utf-8"))
        self.assertIn("c9", saved["rejected"])
        self.assertNotIn("picks", saved)

    def test_an_unreadable_answer_is_asked_again(self):
        fake = FakeDeepseek("{picks}")
        counts = self.run_places(fake, limit=1)
        self.assertEqual((len(fake.calls), counts["rejected"]), (2, 0))

    def test_a_failed_call_stops_naming_the_place_without_the_key(self):
        error = urllib.error.URLError(f"down {KEY}")
        fake = FakeDeepseek(error, error, error)
        with self.assertRaises(d.RunError) as caught:
            self.run_places(fake)
        self.assertIn("Salem", str(caught.exception))
        self.assertNotIn(KEY, str(caught.exception))

    def test_the_key_is_never_saved(self):
        self.run_places(FakeDeepseek())
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(KEY, path.read_text(encoding="utf-8", errors="replace"))

    def test_a_missing_wikidata_entity_falls_back_to_the_search(self):
        class Gone(FakeWikidata):
            def __call__(self, url):
                if "wbgetentities" in url and "Q555" in url:
                    return json.dumps({"entities": {"Q555": {"missing": ""}}})
                return super().__call__(url)

        fake = FakeDeepseek()
        self.run_places(fake, Gone())
        self.assertEqual(len(fake.calls), 2)  # Mount Sion has no hit for its name, so only the others are asked

    def test_saves_are_atomic_and_leave_no_temporary_file(self):
        with mock.patch.object(pj.os, "replace", wraps=os.replace) as replace:
            self.run_places(FakeDeepseek())
        targets = {Path(c.args[1]).name for c in replace.call_args_list if self.out in Path(c.args[1]).parents}
        self.assertIn(pj.NO_CANDIDATE, targets)
        self.assertEqual(len(targets), 4)
        self.assertEqual(list(self.out.rglob("*.tmp")), [])

    def test_an_unparsable_saved_answer_is_asked_again(self):
        self.run_places(FakeDeepseek(), limit=1)
        path = pj.saved_path(self.out / d.MODEL / "places", "zq81xz")
        path.write_text('{"heading": "Sal', encoding="utf-8")
        fake = FakeDeepseek()
        counts = self.run_places(fake, limit=1)
        self.assertEqual((counts["asked"], counts["reused"]), (1, 0))
        self.assertIn("picks", json.loads(path.read_text(encoding="utf-8")))

    def test_the_no_candidate_list_is_written_when_the_run_stops(self):
        self.only(PLACES[0], geocoded("a-id", "Lost"), PLACES[1])
        error = urllib.error.URLError("down")
        with self.assertRaises(d.RunError):
            self.run_places(FakeDeepseek('{"picks": [], "reason": "none"}', error, error, error))
        listed = json.loads((self.out / d.MODEL / pj.NO_CANDIDATE).read_text(encoding="utf-8"))
        self.assertEqual(listed, [{"place": "a-id", "name": "Lost"}])

    def test_a_failed_entity_call_stops_the_run_and_does_not_search(self):
        class Down(FakeWikidata):
            def __call__(self, url):
                if "wbgetentities" in url and "Q555" in url:
                    raise urllib.error.URLError("down")
                return super().__call__(url)

        wikidata = Down()
        with self.assertRaises(d.RunError):
            self.run_places(FakeDeepseek(), wikidata)
        self.assertFalse(any("wbsearchentities" in u for u in wikidata.calls))

    def test_a_failed_search_stops_the_run_cleanly_and_is_resumable(self):
        class Busy(FakeWikidata):
            def __call__(self, url):
                if "wbsearchentities" in url:
                    return json.dumps({"error": {"code": "cirrussearch-too-busy-error"}})
                return super().__call__(url)

        with self.assertRaises(d.RunError) as caught:
            self.run_places(FakeDeepseek(), Busy())
        self.assertIn("cirrussearch-too-busy-error", str(caught.exception))
        self.assertNotIn("not retried", str(caught.exception))
        files = list(self.wd.glob("*.json"))
        self.assertTrue(files)  # the replies before the busy one are saved, so the check below is not vacuous
        for saved in files:  # an error reply is never saved, so the retry asks again
            self.assertNotIn("error", json.loads(saved.read_text(encoding="utf-8")))

    def test_a_refused_entity_falls_back_to_the_search(self):
        class Refused(FakeWikidata):
            def __call__(self, url):
                if "wbgetentities" in url and "Q555" in url:
                    raise urllib.error.HTTPError(url, 404, "no", None, None)  # type: ignore[arg-type]
                return super().__call__(url)

        wikidata = Refused()
        self.run_places(FakeDeepseek(), wikidata)
        self.assertTrue(any("wbsearchentities" in u and "Mount+Sion" in u for u in wikidata.calls))

    def test_a_candidate_is_sent_with_at_most_ten_verses(self):
        many = "; ".join(f"Gen.2.{n}" for n in range(1, 13))
        folder = self.root / "sources" / "place-match"
        (folder / "tipnr.txt").write_text(
            document(*RECORDS, tipnr_place("Zion@Gen.99.9=H9011", "Another", many)), encoding="utf-8", newline=""
        )
        fake = FakeDeepseek()
        self.run_places(fake)
        line = next(
            line for i in range(len(fake.calls)) for line in self.prompt(fake, i).splitlines() if "Gen.2.1," in line
        )
        self.assertTrue(line.endswith(", ".join(f"Gen.2.{n}" for n in range(1, 11))))

    def test_an_unlisted_pick_inside_the_numbered_range_is_rejected(self):
        bad = '{"picks": ["c3"], "reason": "x"}'
        counts = self.run_places(FakeDeepseek(bad, bad, bad), limit=1)
        self.assertEqual(counts["rejected"], 1)

    def test_an_entity_that_gives_no_new_candidate_is_not_shown(self):
        self.only(geocoded("d-id", "Dup"))
        fake = FakeDeepseek()
        self.run_places(fake)
        self.assertIn("Wikidata: Zion Hill - ridge in Jerusalem\n", self.prompt(fake))
        self.assertNotIn("Zion Again", self.prompt(fake))

    def test_candidates_are_in_tag_order_whatever_the_order_of_the_entities(self):
        self.only(geocoded("d-id", "Order"))
        fake = FakeDeepseek()
        self.run_places(fake)
        lines = [line for line in self.prompt(fake).splitlines() if line.startswith("c")]
        self.assertEqual([line.split(",")[0] for line in lines], ["c1: Hebron", "c2: Zion"])
        self.assertEqual(
            json.loads(pj.saved_path(self.out / d.MODEL / "places", "d-id").read_text(encoding="utf-8"))["tags"],
            {"c1": "Hebron@Gen.23.2", "c2": "Zion@2Sa.5.7"},
        )

    def test_an_api_error_reply_for_the_id_falls_back_to_the_search_without_retries(self):
        class Invalid(FakeWikidata):
            def __call__(self, url):
                if "wbgetentities" in url and "Q555" in url:
                    self.calls.append(url)
                    return json.dumps({"error": {"code": "no-such-entity"}})
                return super().__call__(url)

        wikidata = Invalid()
        self.run_places(FakeDeepseek(), wikidata)
        self.assertEqual(sum("Q555" in u for u in wikidata.calls), 1)
        self.assertTrue(any("wbsearchentities" in u and "Mount+Sion" in u for u in wikidata.calls))

    def test_a_saved_file_of_the_wrong_shape_is_asked_again(self):
        self.run_places(FakeDeepseek(), limit=1)
        path = pj.saved_path(self.out / d.MODEL / "places", "zq81xz")
        good = json.loads(path.read_text(encoding="utf-8"))
        for bad in (
            {k: v for k, v in good.items() if k != "place"},
            {k: v for k, v in good.items() if k not in ("picks", "reason")},
            {**good, "place": 7},
            {**good, "picks": "c1"},
            [good],
        ):
            path.write_text(json.dumps(bad), encoding="utf-8")
            todo, reused = pj._unsaved(self.plan(), self.out / d.MODEL / "places")
            self.assertIn("zq81xz", todo)
            self.assertEqual(reused, 0)
        path.write_text(json.dumps({**{k: v for k, v in good.items() if k != "picks"}, "rejected": "x"}), "utf-8")
        self.assertNotIn("zq81xz", pj._unsaved(self.plan(), self.out / d.MODEL / "places")[0])

    def listed(self):
        return self.out / d.MODEL / pj.NO_CANDIDATE

    def test_a_list_of_the_wrong_shape_does_not_crash_and_is_rebuilt(self):
        for text in ('["a", "b"]', '[{"place": "x"}]', '{"place": "x"}', "7", "[1"):
            self.listed().parent.mkdir(parents=True, exist_ok=True)
            self.listed().write_text(text, encoding="utf-8")
            self.run_places(FakeDeepseek())
            self.assertEqual(
                json.loads(self.listed().read_text(encoding="utf-8")), [{"place": "d-id", "name": "Atlantis"}]
            )
            for path in (self.out / d.MODEL / "places").glob("*.json"):
                path.unlink()

    def test_an_entry_is_dropped_once_the_place_has_an_answer_and_the_list_may_become_empty(self):
        self.listed().parent.mkdir(parents=True, exist_ok=True)
        self.listed().write_text(json.dumps([{"place": "b-id", "name": "Mount Sion"}]), encoding="utf-8")
        counts = self.run_places(FakeDeepseek(), limit=1)
        self.assertEqual(counts["no candidate"], 0)
        self.assertEqual(
            json.loads(self.listed().read_text(encoding="utf-8")), [{"place": "b-id", "name": "Mount Sion"}]
        )
        self.run_places(FakeDeepseek())  # b-id is now answered
        self.assertEqual([e["place"] for e in json.loads(self.listed().read_text(encoding="utf-8"))], ["d-id"])
        self.only(PLACES[0])
        self.run_places(FakeDeepseek())
        self.assertEqual(json.loads(self.listed().read_text(encoding="utf-8")), [])

    def test_a_failing_write_leaves_the_old_list_and_never_hides_the_run_error(self):
        self.listed().parent.mkdir(parents=True, exist_ok=True)
        self.listed().write_text(json.dumps([{"place": "old", "name": "Old"}]), encoding="utf-8")
        self.only(PLACES[0], geocoded("a-id", "Lost"))
        error = urllib.error.URLError("down")
        with mock.patch.object(pj.os, "replace", side_effect=OSError("disk full")), self.assertRaises(d.RunError):
            self.run_places(FakeDeepseek(error, error, error))
        self.assertEqual(json.loads(self.listed().read_text(encoding="utf-8")), [{"place": "old", "name": "Old"}])
        with mock.patch.object(pj.os, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.run_places(FakeDeepseek())
        self.assertEqual(json.loads(self.listed().read_text(encoding="utf-8")), [{"place": "old", "name": "Old"}])


class MainTest(Base):
    def go(self, argv, transport, env, wikidata=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = d.main(
                [*argv, "--places", "--sources", str(self.root / "sources"), "--out", str(self.out)]
                + ["--env-file", str(self.root / "none.env")],
                transport,
                env,
                wikidata_transport=wikidata,
            )
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_sends_nothing(self):
        fake, wikidata = FakeDeepseek(), FakeWikidata()
        with mock.patch.object(pj, "WIKIDATA_FOLDER", self.wd):
            code, out, _ = self.go(["--dry-run"], fake, {}, wikidata)
        self.assertEqual((code, fake.calls, wikidata.calls), (0, [], []))
        self.assertIn("1 group A job(s), 3 place(s) need a Wikidata lookup, 0 already answered", out)

    def test_a_run_prints_counts_and_never_the_key(self):
        with mock.patch.object(pj, "WIKIDATA_FOLDER", self.wd):
            code, out, err = self.go(["--limit", "1"], FakeDeepseek(), {d.KEY_NAME: KEY}, FakeWikidata())
        self.assertEqual(code, 0)
        self.assertIn("asked 1", out)
        self.assertNotIn(KEY, out + err)

    def test_a_wikidata_failure_is_a_clean_message_not_a_traceback(self):
        with (
            mock.patch.object(pj, "WIKIDATA_FOLDER", self.wd),
            mock.patch.object(pj, "job_for", side_effect=pj.wikidata.WikidataError("Atlantis: down")),
        ):
            code, _, err = self.go([], FakeDeepseek(), {d.KEY_NAME: KEY}, FakeWikidata())
        self.assertEqual(code, 1)
        self.assertIn("error: Atlantis: down", err)

    def test_a_missing_key_is_an_error_and_no_call(self):
        fake = FakeDeepseek()
        code, _, err = self.go([], fake, {}, FakeWikidata())
        self.assertEqual((code, fake.calls), (1, []))
        self.assertIn(d.KEY_NAME, err)


if __name__ == "__main__":
    unittest.main()
