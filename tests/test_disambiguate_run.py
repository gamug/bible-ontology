"""TASK-096: the resumable run asks once per heading, saves each answer and never shows the key (adr-028)."""

import contextlib
import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from bible_ontology import disambiguate as d

PLACEHOLDER = "invented-placeholder-for-tests"


def job(heading: str) -> d.Job:
    options = (d.Option("c1", "Man", "PERSON(s)", ("a",)), d.Option("c2", "Man", "PERSON(s)", ("b",)))
    return d.Job(heading, ("entry line",), options, {"c1": "Ab@Gen.1.1", "c2": "Ab@Gen.2.2"})


class Fake:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, messages, model, key):
        self.calls.append((messages, model, key))
        reply = self.replies.pop(0) if self.replies else '{"picks": ["c1"], "reason": "fits"}'
        if isinstance(reply, Exception):
            raise reply
        return reply


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def go(self, transport, jobs, **kwargs):
        return d.run(jobs, transport, PLACEHOLDER, self.folder, sleep=lambda _: None, **kwargs)

    def test_each_heading_is_asked_once_and_saved(self):
        fake = Fake()
        counts = self.go(fake, [job("A"), job("B")])
        self.assertEqual(counts, {"asked": 2, "reused": 0, "rejected": 0})
        self.assertEqual(len(list((self.folder / d.MODEL).glob("*.json"))), 2)

    def test_a_rerun_asks_nothing_for_saved_headings(self):
        self.go(Fake(), [job("A")])
        fake = Fake()
        counts = self.go(fake, [job("A"), job("B")])
        self.assertEqual((counts["asked"], counts["reused"], len(fake.calls)), (1, 1, 1))

    def test_limit_stops_after_that_many(self):
        fake = Fake()
        self.go(fake, [job("A"), job("B"), job("C")], limit=2)
        self.assertEqual(len(fake.calls), 2)

    def test_an_unusable_answer_is_saved_as_rejected_and_not_asked_again(self):
        bad = '{"picks": ["c9"], "reason": "x"}'
        counts = self.go(Fake(bad, bad, bad), [job("A")])
        self.assertEqual(counts["rejected"], 1)
        again = Fake()
        self.go(again, [job("A")])
        self.assertEqual(again.calls, [])

    def test_an_unreadable_answer_is_asked_again_and_the_good_one_kept(self):
        fake = Fake("{picks: [c1]}")
        counts = self.go(fake, [job("A")])
        self.assertEqual((len(fake.calls), counts["rejected"]), (2, 0))

    def test_an_answer_unreadable_every_time_is_saved_as_refused(self):
        fake = Fake("no", "no", "no")
        counts = self.go(fake, [job("A")])
        self.assertEqual((len(fake.calls), counts["rejected"]), (d.REASKS + 1, 1))

    def test_a_failed_call_is_retried_then_stops_naming_the_heading_without_the_key(self):
        error = urllib.error.URLError(f"down {PLACEHOLDER}")
        fake = Fake(error, error, error)
        with self.assertRaises(d.RunError) as caught:
            self.go(fake, [job("ABDI")])
        self.assertEqual(len(fake.calls), d.RETRIES)
        self.assertIn("ABDI", str(caught.exception))
        self.assertNotIn(PLACEHOLDER, str(caught.exception))

    def test_a_call_that_works_after_a_failure_is_kept(self):
        fake = Fake(urllib.error.URLError("blip"))
        self.assertEqual(self.go(fake, [job("A")])["asked"], 1)

    def test_the_key_is_sent_to_the_transport_but_never_saved(self):
        fake = Fake()
        self.go(fake, [job("A")])
        self.assertEqual(fake.calls[0][2], PLACEHOLDER)
        for path in self.folder.rglob("*"):
            if path.is_file():
                self.assertNotIn(PLACEHOLDER, path.read_text(encoding="utf-8"))
        self.assertNotIn(PLACEHOLDER, repr(fake.calls[0][0]))


class KeyTest(unittest.TestCase):
    def test_the_environment_wins_then_the_env_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text(f'HF_TOKEN=other\n{d.KEY_NAME}="{PLACEHOLDER}"\n', encoding="utf-8")
            self.assertEqual(d.load_key({}, env), PLACEHOLDER)
            self.assertEqual(d.load_key({d.KEY_NAME: "from-env"}, env), "from-env")

    def test_a_missing_key_is_an_error_that_names_the_variable_only(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(d.RunError) as caught:
            d.load_key({}, Path(tmp) / ".env")
        self.assertIn(d.KEY_NAME, str(caught.exception))


class MainTest(unittest.TestCase):
    def run_main(self, argv, transport, env):
        out, err = io.StringIO(), io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(d, "collect", return_value=[job("A"), job("B")]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = d.main([*argv, "--out", tmp, "--env-file", str(Path(tmp) / "none.env")], transport, env)
            files = "".join(p.read_text(encoding="utf-8") for p in Path(tmp).rglob("*.json"))
        return code, out.getvalue(), err.getvalue(), files

    def test_dry_run_sends_nothing_and_needs_no_key(self):
        fake = Fake()
        code, out, _, _ = self.run_main(["--dry-run"], fake, {})
        self.assertEqual((code, fake.calls), (0, []))
        self.assertIn("2 would be asked", out)

    def test_a_run_shows_counts_and_never_the_key(self):
        code, out, err, files = self.run_main(["--limit", "1"], Fake(), {d.KEY_NAME: PLACEHOLDER})
        self.assertEqual(code, 0)
        self.assertIn("asked 1", out)
        for text in (out, err, files):
            self.assertNotIn(PLACEHOLDER, text)

    def test_no_key_stops_with_an_error_and_no_call(self):
        fake = Fake()
        code, _, err, _ = self.run_main([], fake, {})
        self.assertEqual((code, fake.calls), (1, []))
        self.assertIn(d.KEY_NAME, err)


if __name__ == "__main__":
    unittest.main()
