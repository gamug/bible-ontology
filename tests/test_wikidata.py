"""TASK-103: the Wikidata lookup sends only an identifier or a name, saves each reply and retries (adr-030)."""

import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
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

    def test_the_name_is_url_encoded(self):
        fake = Fake(search_text())
        self.search(fake, "Bet & Name")
        self.assertEqual(parse_qs(urlparse(fake.urls[0]).query)["search"], ["Bet & Name"])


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

    def test_the_wait_grows_between_tries(self):
        waits = []
        fake = Fake(*[urllib.error.URLError("down")] * 3)
        with self.assertRaises(w.WikidataError):
            w.entity(QID, self.folder, transport=fake, sleep=waits.append)
        self.assertEqual(waits, [1.0, 2.0])


if __name__ == "__main__":
    unittest.main()
