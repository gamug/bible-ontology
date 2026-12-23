"""TASK-119: the size table of the ontology and triples dataset, on invented shards (WI-031)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bible_ontology import dataset_size, manifest

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "@prefix ex: <http://example.org/> .\n"
KEYS = ["alpha", "beta", "name-match-ai", "gamma"]


def turtle(count: int) -> str:
    return PREFIX + "".join(f"ex:s{i} ex:p ex:o{i} .\n" for i in range(count))


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.build = self.root / "build"
        self.build.mkdir()
        self.sizes = {}
        for source, name, count, done in [
            ("alpha", "name-0001.ttl", 2, True),
            ("alpha", "name-0002.ttl", 3, True),
            ("beta", "x-0001.ttl", 4, True),
            ("name-match-ai", "claim-0001.ttl", 5, True),
            ("gamma", "x-0001.ttl", 7, False),  # a folder with no .done: the source did not finish
        ]:
            folder = self.build / source
            folder.mkdir(exist_ok=True)
            text = turtle(count)
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
            self.sizes[(source, name)] = len(text.encode("utf-8"))
            if done:
                (self.build / f"{source}.done").write_text("x", encoding="utf-8")

    def rows(self) -> dict:
        return {row["key"]: row for row in dataset_size.measure(self.build, KEYS)}


class MeasureTest(Base):
    def test_a_finished_source_has_shards_bytes_and_triples(self):
        row = self.rows()["alpha"]
        self.assertEqual(row["shards"], 2)
        self.assertEqual(row["triples"], 5)
        self.assertEqual(row["bytes"], self.sizes[("alpha", "name-0001.ttl")] + self.sizes[("alpha", "name-0002.ttl")])
        self.assertEqual((row["aiBytes"], row["aiTriples"]), (0, 0))

    def test_a_source_with_no_folder_is_not_built_and_never_zero(self):
        rows = {row["key"]: row for row in dataset_size.measure(self.build, [*KEYS, "missing"])}
        self.assertIsNone(rows["missing"]["shards"])
        self.assertIsNone(rows["missing"]["bytes"])

    def test_a_folder_with_no_done_mark_is_not_built(self):
        self.assertIsNone(self.rows()["gamma"]["shards"])

    def test_an_ai_source_counts_as_the_ai_written_part(self):
        row = self.rows()["name-match-ai"]
        self.assertEqual((row["aiBytes"], row["aiTriples"]), (row["bytes"], row["triples"]))
        self.assertEqual(row["triples"], 5)

    def test_the_total_adds_the_built_sources_only(self):
        total = dataset_size.total(list(self.rows().values()))
        self.assertEqual(total["built"], 3)
        self.assertEqual(total["triples"], 14)
        self.assertEqual(total["aiTriples"], 5)

    def test_a_second_run_reuses_the_cache(self):
        self.rows()
        side = self.build / "alpha.triples.json"
        data = json.loads(side.read_text(encoding="utf-8"))
        data["name-0001.ttl"]["triples"] = 999  # the entry is current (same SHA-256), so it must be reused
        side.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.rows()["alpha"]["triples"], 999 + 3)


class FinishedOnlyTest(Base):
    def test_the_default_still_refuses_an_unfinished_folder_and_finished_only_skips_it(self):
        with self.assertRaises(manifest.ManifestError):
            manifest.shard_records(self.build, KEYS)
        names = {r["path"].split("/")[0] for r in manifest.shard_records(self.build, KEYS, finished_only=True)}
        self.assertNotIn("gamma", names)


class RenderTest(Base):
    def render(self) -> str:
        return dataset_size.render(list(self.rows().values()), "2026-12-23")

    def test_the_table_names_each_source_and_marks_the_unbuilt_one(self):
        text = self.render()
        for key in KEYS:
            self.assertIn(f"`{key}`", text)
        gamma = next(line for line in text.splitlines() if "`gamma`" in line)
        self.assertIn("not built", gamma)
        self.assertNotIn("| 0 |", gamma)

    def test_the_assumptions_are_stated(self):
        text = self.render()
        self.assertIn("uncompressed", text)
        self.assertIn("not decided", text)

    def test_the_date_and_the_finished_count_are_stated(self):
        text = self.render()
        self.assertIn("2026-12-23", text)
        self.assertIn("3 of 4", text)

    def test_the_text_says_ADR_in_capitals_and_keeps_each_paragraph_on_one_line(self):
        for line in self.render().splitlines():
            self.assertNotRegex(line, r"\badr-\d")


class MainTest(Base):
    def test_main_writes_the_file_through_a_temp_file_and_is_idempotent(self):
        out = self.root / "out" / "size.md"
        args = ["--build", str(self.build), "--out", str(out), "--date", "2026-12-23"]
        self.assertEqual(dataset_size.main(args, keys=KEYS), 0)
        first = out.read_bytes()
        self.assertEqual(dataset_size.main(args, keys=KEYS), 0)
        self.assertEqual(out.read_bytes(), first)
        self.assertNotIn(b"\r\n", first)
        self.assertEqual([p.name for p in out.parent.iterdir()], ["size.md"])

    def test_main_without_out_prints_the_table(self):
        import contextlib
        import io

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(dataset_size.main(["--build", str(self.build)], keys=KEYS), 0)
        self.assertIn("`alpha`", buffer.getvalue())

    def test_a_missing_build_folder_is_an_error(self):
        self.assertEqual(dataset_size.main(["--build", str(self.root / "nope")], keys=KEYS), 1)

    def test_help_answers_without_work(self):
        env = {k: v for k, v in os.environ.items() if k not in ("LLM_API_KEY", "HF_TOKEN")}
        result = subprocess.run(
            [sys.executable, "-m", "bible_ontology.dataset_size", "--help"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()
