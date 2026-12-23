"""TASK-095: the question sent for a heading and the reading of the answer (FR-022, adr-028)."""

import unittest

from bible_ontology.disambiguate import (
    NAVE_LINES,
    REASON_LIMIT,
    Answer,
    AnswerError,
    Option,
    parse_answer,
    question,
    scrub,
)

OPTIONS = [
    Option("c1", "Male", "PERSON(s)", ("King of Judah", "King of Judah, son of Joash")),
    Option("c2", "Male", "PERSON(s)", ("Man of the tribe of Levi",)),
]


def user_text(entry, options=OPTIONS) -> str:
    return question("AMAZIAH", entry, options)[1]["content"]


class QuestionTest(unittest.TestCase):
    def test_it_holds_the_heading_the_entry_and_each_candidate(self):
        text = user_text(["1. A Levite", "2. King of Judah"])
        for part in ("Heading: AMAZIAH", "- 1. A Levite", "- 2. King of Judah", "c1: Male, PERSON(s). King of Judah |"):
            self.assertIn(part, text)
        self.assertIn("c2: Male, PERSON(s). Man of the tribe of Levi", text)

    def test_a_verse_reference_is_never_sent(self):
        text = user_text(
            ["Reigned (2Ki.14.1-2Ch.25.1) and then 1Ch.4.34; also Gen.1.1"],
            [Option("c1", "Place", "PLACE", ("Seen in 1Sa.11.8",))],
        )
        for ref in ("2Ki.14", "1Ch.4", "Gen.1", "1Sa.11"):
            self.assertNotIn(ref, text)

    def test_no_tag_is_sent_only_the_ids(self):
        self.assertNotIn("@", user_text(["1. A Levite"]))

    def test_only_the_first_lines_are_sent_and_a_long_line_is_cut(self):
        entry = [f"line {n}" for n in range(NAVE_LINES + 5)] + ["x" * 500]
        text = user_text(entry)
        self.assertIn(f"line {NAVE_LINES - 1}", text)
        self.assertNotIn(f"line {NAVE_LINES}", text)
        self.assertLessEqual(len(scrub("x" * 500)), 200)

    def test_the_system_message_asks_for_json_only(self):
        self.assertIn("JSON only", question("A", [], OPTIONS)[0]["content"])


class AnswerTest(unittest.TestCase):
    keys = frozenset({"c1", "c2"})

    def read(self, text):
        return parse_answer(text, self.keys)

    def test_a_good_answer_is_read(self):
        self.assertEqual(self.read('{"picks": ["c1"], "reason": "King of Judah."}'), Answer(("c1",), "King of Judah."))

    def test_several_picks_and_none_are_allowed(self):
        self.assertEqual(self.read('{"picks": ["c1", "c2"], "reason": "both"}').picks, ("c1", "c2"))
        self.assertEqual(self.read('{"picks": [], "reason": "no candidate fits"}').picks, ())

    def test_a_fenced_answer_is_read(self):
        self.assertEqual(self.read('```json\n{"picks": ["c2"], "reason": "a Levite"}\n```').picks, ("c2",))

    def test_each_bad_answer_is_refused_with_its_reason(self):
        cases = {
            "not json": "not JSON",
            '{"picks": ["c9"], "reason": "x"}': "not one of the candidates",
            '{"picks": ["c1", "c1"], "reason": "x"}': "picked twice",
            '{"picks": "c1", "reason": "x"}': "list of candidate ids",
            '{"picks": [1], "reason": "x"}': "list of candidate ids",
            '{"picks": ["c1"], "reason": " "}': "non-blank",
            '{"picks": ["c1"]}': "exactly",
            '{"picks": ["c1"], "reason": "x", "more": 1}': "exactly",
            '["c1"]': "exactly",
        }
        for text, reason in cases.items():
            with self.subTest(text=text), self.assertRaises(AnswerError) as caught:
                self.read(text)
            self.assertIn(reason, str(caught.exception))

    def test_a_reason_over_the_limit_is_refused(self):
        long = '{"picks": [], "reason": "' + "x" * (REASON_LIMIT + 1) + '"}'
        with self.assertRaises(AnswerError):
            parse_answer(long, {"c1"})
        ok = '{"picks": [], "reason": "' + "x" * REASON_LIMIT + '"}'
        self.assertEqual(parse_answer(ok, {"c1"}).picks, ())


if __name__ == "__main__":
    unittest.main()
