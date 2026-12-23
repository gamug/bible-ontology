"""TASK-103: the Wikidata lookup sends only an identifier or a name, saves each reply and retries (adr-030)."""

import http.client
import io
import json
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from bible_ontology import wikidata as w

QID = "Q9999991"
NAME = "Invented Hollow"


def entity_reply(qid: str, label: str, description: str = "", aliases: tuple[str, ...] = ()) -> dict:
    body: dict = {"labels": {"en": {"language": "en", "value": label}}}
    if description:
        body["descriptions"] = {"en": {"language": "en", "value": description}}
    body["aliases"] = {"en": [{"language": "en", "value": a} for a in aliases]} if aliases else {}
    return {"id": qid, **body}


def entities_text(*entities: dict) -> str:
    return json.dumps({"entities": {e["id"]: e for e in entities}, "success": 1})


def search_text(*ids: str) -> str:
    return json.dumps({"search": [{"id": i} for i in ids], "success": 1})


class Fake:
    """Answers each URL in turn and keeps the URLs it saw."""

    def __init__(self, *replies):
        self.replies, self.urls = list(replies), []

    def __call__(self, url: str) -> str:
        self.urls.append(url)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def entity(self, transport, qid=QID):
        return w.entity(qid, self.folder, transport=transport, sleep=lambda _: None)

    def search(self, transport, name=NAME):
        return w.search(name, self.folder, transport=transport, sleep=lambda _: None)


class EntityTest(Base):
    def test_returns_label_description_and_aliases(self):
        fake = Fake(entities_text(entity_reply(QID, "Hollow", "an invented valley", ("Vale", "Dell"))))
        got = self.entity(fake)
        self.assertEqual(got, w.Entity(QID, "Hollow", "an invented valley", ("Vale", "Dell")))

    def test_missing_parts_are_empty(self):
        got = self.entity(Fake(entities_text({"id": QID})))
        self.assertEqual(got, w.Entity(QID, "", "", ()))

    def test_the_url_holds_only_the_identifier_and_fixed_options(self):
        fake = Fake(entities_text(entity_reply(QID, "Hollow")))
        self.entity(fake)
        (url,) = fake.urls
        parts = urlparse(url)
        self.assertEqual((parts.scheme, parts.netloc, parts.path), ("https", "www.wikidata.org", "/w/api.php"))
        self.assertEqual(
            parse_qs(parts.query),
            {
                "action": ["wbgetentities"],
                "ids": [QID],
                "props": ["labels|aliases|descriptions"],
                "languages": ["en"],
                "format": ["json"],
            },
        )

    def test_a_missing_entity_is_an_error(self):
        reply = json.dumps({"entities": {QID: {"id": QID, "missing": ""}}, "success": 1})
        with self.assertRaisesRegex(w.WikidataError, QID):
            self.entity(Fake(reply))


class SearchTest(Base):
    def test_search_then_one_batched_fetch(self):
        fake = Fake(
            search_text("Q9999991", "Q9999992"),
            entities_text(entity_reply("Q9999991", "Hollow", "valley", ("Dell",)), entity_reply("Q9999992", "Other")),
        )
        got = self.search(fake)
        self.assertEqual([e.id for e in got], ["Q9999991", "Q9999992"])
        self.assertEqual(got[0].aliases, ("Dell",))
        self.assertEqual(len(fake.urls), 2)
        first, second = (parse_qs(urlparse(u).query) for u in fake.urls)
        self.assertEqual(
            first,
            {
                "action": ["wbsearchentities"],
                "search": [NAME],
                "language": ["en"],
                "type": ["item"],
                "limit": ["5"],
                "format": ["json"],
            },
        )
        self.assertEqual(second["ids"], ["Q9999991|Q9999992"])

    def test_nothing_found_is_an_empty_tuple_with_one_call(self):
        fake = Fake(search_text())
        self.assertEqual(self.search(fake), ())
        self.assertEqual(len(fake.urls), 1)

    def test_the_name_is_url_encoded_and_round_trips(self):
        for name in ("Bet & Name", "A|B", "Be\u00ebr-\u0160eba", "two words", "a=b&c=d|e"):
            with self.subTest(name=name):
                fake = Fake(search_text())
                w.search(name, self.folder / "enc", transport=fake, sleep=lambda _: None)
                url = fake.urls[0]
                self.assertEqual(parse_qs(urlparse(url).query)["search"], [name])
                self.assertEqual(url.count("search="), 1)
                self.assertTrue(url.isascii())

    def test_the_order_is_the_order_wikidata_returned(self):
        fake = Fake(
            search_text("Q30", "Q4", "Q200"),
            entities_text(entity_reply("Q4", "d"), entity_reply("Q200", "c"), entity_reply("Q30", "b")),
        )
        self.assertEqual([e.id for e in self.search(fake)], ["Q30", "Q4", "Q200"])

    def test_a_blank_name_returns_nothing_and_calls_nothing(self):
        for name in ("", "   ", "\t\n"):
            fake = Fake()
            self.assertEqual(self.search(fake, name), ())
            self.assertEqual(fake.urls, [])


class RedirectTest(Base):
    def reply(self):
        target = entity_reply("Q9999993", "Merged", "target item", ("Old",))
        return json.dumps(
            {
                "entities": {"Q9999993": target},
                "redirects": {"from": "Q9999992", "to": "Q9999993"},
                "success": 1,
            }
        )

    def test_a_merged_item_resolves_to_its_target(self):
        got = self.entity(Fake(self.reply()), "Q9999992")
        self.assertEqual(got, w.Entity("Q9999993", "Merged", "target item", ("Old",)))

    def test_redirects_given_as_a_list_resolve_too(self):
        text = json.loads(self.reply())
        text["redirects"] = [text["redirects"]]
        got = self.entity(Fake(json.dumps(text)), "Q9999992")
        self.assertEqual(got.id, "Q9999993")

    def test_a_merged_item_in_a_search_is_found_once(self):
        fake = Fake(search_text("Q9999992", "Q9999993"), self.reply())
        self.assertEqual([e.id for e in self.search(fake)], ["Q9999993"])


class PrivacyTest(Base):
    def test_urls_and_user_agent_hold_nothing_else(self):
        fake = Fake(search_text(QID), entities_text(entity_reply(QID, "Hollow")))
        self.search(fake)
        self.assertEqual(w.USER_AGENT, "bible-ontology-script/1.0")
        for url in fake.urls:
            query = parse_qs(urlparse(url).query)
            free = {k: v for k, v in query.items() if k in ("search", "ids")}
            self.assertLessEqual({v for vs in free.values() for v in vs}, {NAME, QID})
            self.assertNotIn("@", url)
        self.assertNotRegex(w.USER_AGENT, r"@|gamug|\\|/Users")


class SavedTest(Base):
    def test_a_second_entity_call_reads_the_saved_reply(self):
        self.entity(Fake(entities_text(entity_reply(QID, "Hollow", "", ("Dell",)))))
        again = self.entity(Fake(urllib.error.URLError("no network")))
        self.assertEqual(again.aliases, ("Dell",))

    def test_a_second_search_makes_no_call(self):
        first = self.search(Fake(search_text(QID), entities_text(entity_reply(QID, "Hollow"))))
        again = self.search(Fake())
        self.assertEqual(first, again)

    def test_the_raw_reply_is_saved_under_a_sha1_name(self):
        text = entities_text(entity_reply(QID, "Hollow"))
        self.entity(Fake(text))
        (path,) = self.folder.glob("*.json")
        self.assertRegex(path.name, r"^[0-9a-f]{16}\.json$")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), json.loads(text))

    def test_a_corrupted_saved_file_is_fetched_again(self):
        self.entity(Fake(entities_text(entity_reply(QID, "Hollow"))))
        (path,) = self.folder.glob("*.json")
        path.write_bytes(b"{ not json")
        fake = Fake(entities_text(entity_reply(QID, "Fresh")))
        self.assertEqual(self.entity(fake).label, "Fresh")
        self.assertEqual(len(fake.urls), 1)

    def test_a_failed_reply_is_not_saved(self):
        with self.assertRaises(w.WikidataError):
            self.entity(Fake(*[json.dumps({"error": {"code": "x"}})] * 3))
        self.assertEqual(list(self.folder.glob("*.json")), [])


class AtomicSaveTest(Base):
    def test_no_temporary_file_is_left(self):
        self.entity(Fake(entities_text(entity_reply(QID, "Hollow"))))
        self.assertEqual([p.name for p in self.folder.iterdir() if p.suffix != ".json"], [])

    def test_a_disk_error_on_save_is_a_wikidata_error_naming_the_id(self):
        for target in ("os.replace", "pathlib.Path.write_text", "pathlib.Path.mkdir"):
            with self.subTest(target=target):
                folder = self.folder / target.replace(".", "_")
                with mock.patch(target, side_effect=OSError("disk")), self.assertRaisesRegex(w.WikidataError, QID):
                    w.entity(QID, folder, transport=Fake(entities_text(entity_reply(QID, "Hollow"))))
                self.assertEqual(list(folder.glob("*.json")) + list(folder.glob("*.tmp")), [])

    def test_a_truncated_saved_file_is_fetched_again(self):
        text = entities_text(entity_reply(QID, "Hollow"))
        self.entity(Fake(text))
        (path,) = self.folder.glob("*.json")
        path.write_text(text[: len(text) // 2], encoding="utf-8")
        fake = Fake(text)
        self.assertEqual(self.entity(fake).label, "Hollow")
        self.assertEqual(len(fake.urls), 1)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), json.loads(text))

    def test_a_saved_file_holding_an_error_is_fetched_again(self):
        self.entity(Fake(entities_text(entity_reply(QID, "Hollow"))))
        (path,) = self.folder.glob("*.json")
        path.write_text(json.dumps({"error": {"code": "x"}}), encoding="utf-8")
        fake = Fake(entities_text(entity_reply(QID, "Fresh")))
        self.assertEqual(self.entity(fake).label, "Fresh")
        self.assertEqual(len(fake.urls), 1)

    def test_a_saved_file_that_is_not_an_object_is_fetched_again(self):
        self.entity(Fake(entities_text(entity_reply(QID, "Hollow"))))
        (path,) = self.folder.glob("*.json")
        path.write_text("[]", encoding="utf-8")
        fake = Fake(entities_text(entity_reply(QID, "Fresh")))
        self.assertEqual(self.entity(fake).label, "Fresh")


class RetryTest(Base):
    def test_a_failed_call_is_retried_then_succeeds(self):
        fake = Fake(urllib.error.URLError("down"), TimeoutError("slow"), entities_text(entity_reply(QID, "Hollow")))
        self.assertEqual(self.entity(fake).label, "Hollow")
        self.assertEqual(len(fake.urls), 3)

    def test_three_failures_raise_an_error_naming_the_identifier(self):
        fake = Fake(*[urllib.error.URLError("down")] * 3)
        with self.assertRaisesRegex(w.WikidataError, QID):
            self.entity(fake)
        self.assertEqual(len(fake.urls), 3)

    def test_three_failures_of_a_search_name_the_place(self):
        with self.assertRaisesRegex(w.WikidataError, NAME):
            self.search(Fake(*[OSError("down")] * 3))

    def test_an_api_error_key_and_non_json_are_failures(self):
        replies = [json.dumps({"error": {"code": "badid"}}), "<html>oops</html>", "[]"]
        with self.assertRaises(w.WikidataError):
            self.entity(Fake(*replies))

    def error_text(self, code):
        return json.dumps({"error": {"code": code}})

    def test_a_busy_search_backend_is_retried_and_succeeds_on_a_later_try(self):
        waits = []
        fake = Fake(
            self.error_text("cirrussearch-too-busy-error"),
            search_text(),
        )
        self.assertEqual(w.search(NAME, self.folder, transport=fake, sleep=waits.append), ())
        self.assertEqual((len(fake.urls), waits), (2, [1.0]))

    def test_an_unknown_error_code_that_keeps_failing_is_a_plain_error_not_a_refusal(self):
        fake = Fake(*[self.error_text("never-seen-before")] * 3)
        with self.assertRaises(w.WikidataError) as caught:
            self.entity(fake)
        self.assertNotIsInstance(caught.exception, w.WikidataRefused)
        self.assertEqual(len(fake.urls), 3)

    def test_the_permanent_codes_refuse_at_once_with_one_call(self):
        for code in sorted(w.PERMANENT):
            with self.subTest(code=code):
                fake = Fake(self.error_text(code), self.error_text(code))
                with self.assertRaises(w.WikidataRefused):
                    self.entity(fake)
                self.assertEqual(len(fake.urls), 1)

    def test_an_error_value_that_is_not_an_object_is_retried_and_ends_as_a_plain_error(self):
        for value in ("text", []):
            with self.subTest(value=value):
                fake = Fake(*[json.dumps({"error": value})] * 3)
                with self.assertRaises(w.WikidataError) as caught:
                    self.entity(fake)
                self.assertNotIsInstance(caught.exception, w.WikidataRefused)
                self.assertEqual(len(fake.urls), 3)

    def test_the_permanent_codes_are_the_invalid_request_ones(self):
        self.assertEqual(
            w.PERMANENT,
            {"invalid-id", "no-such-entity", "badvalue", "param-missing", "unknown_action", "badid", "missingparam"},
        )

    def http_error(self, code, retry_after=None):
        headers = Message()
        if retry_after is not None:
            headers["Retry-After"] = retry_after
        return urllib.error.HTTPError("https://example.invalid/", code, "x", headers, io.BytesIO(b""))

    def test_a_429_waits_as_long_as_retry_after_says(self):
        waits = []
        fake = Fake(self.http_error(429, "3"), entities_text(entity_reply(QID, "Hollow")))
        got = w.entity(QID, self.folder, transport=fake, sleep=waits.append)
        self.assertEqual((got.label, waits), ("Hollow", [3.0]))

    def test_the_retry_after_wait_is_capped(self):
        waits = []
        fake = Fake(self.http_error(503, "9999"), entities_text(entity_reply(QID, "Hollow")))
        w.entity(QID, self.folder, transport=fake, sleep=waits.append)
        self.assertEqual(waits, [30.0])

    def test_a_non_numeric_retry_after_falls_back_to_the_default_wait(self):
        waits = []
        fake = Fake(self.http_error(503, "Wed, 21 Oct 2026 07:28:00 GMT"), entities_text(entity_reply(QID, "Hollow")))
        w.entity(QID, self.folder, transport=fake, sleep=waits.append)
        self.assertEqual(waits, [1.0])

    def test_a_negative_retry_after_waits_zero(self):
        waits = []
        fake = Fake(self.http_error(429, "-3"), entities_text(entity_reply(QID, "Hollow")))
        w.entity(QID, self.folder, transport=fake, sleep=waits.append)
        self.assertEqual(waits, [0.0])

    def test_a_non_finite_retry_after_falls_back_to_the_default_wait(self):
        for value in ("nan", "inf", "-inf"):
            with self.subTest(value=value):
                waits = []
                fake = Fake(self.http_error(429, value), entities_text(entity_reply(QID, "Hollow")))
                w.entity(QID, self.folder / value, transport=fake, sleep=waits.append)
                self.assertEqual(waits, [1.0])

    def test_an_error_without_headers_does_not_crash(self):
        error = urllib.error.HTTPError("https://example.invalid/", 503, "x", None, io.BytesIO(b""))
        waits = []
        w.entity(QID, self.folder, transport=Fake(error, entities_text(entity_reply(QID, "H"))), sleep=waits.append)
        self.assertEqual(waits, [1.0])

    def test_a_404_is_not_retried(self):
        fake = Fake(self.http_error(404))
        with self.assertRaisesRegex(w.WikidataError, QID):
            self.entity(fake)
        self.assertEqual(len(fake.urls), 1)

    def test_a_500_is_retried(self):
        fake = Fake(self.http_error(500), entities_text(entity_reply(QID, "Hollow")))
        self.assertEqual(self.entity(fake).label, "Hollow")

    def test_an_incomplete_read_is_retried(self):
        fake = Fake(http.client.IncompleteRead(b"ab"), entities_text(entity_reply(QID, "Hollow")))
        self.assertEqual(self.entity(fake).label, "Hollow")
        self.assertEqual(len(fake.urls), 2)

    def test_the_wait_grows_between_tries(self):
        waits = []
        fake = Fake(*[urllib.error.URLError("down")] * 3)
        with self.assertRaises(w.WikidataError):
            w.entity(QID, self.folder, transport=fake, sleep=waits.append)
        self.assertEqual(waits, [1.0, 2.0])


if __name__ == "__main__":
    unittest.main()
