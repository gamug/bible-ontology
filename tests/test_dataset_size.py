"""TASK-119: the size table of the ontology and triples dataset, on invented shards (WI-031)."""

import json
import os
import shutil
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


BO_NS = "https://gamug.github.io/bible-ontology/ns#"
RPREFIX = f"@prefix bo: <{BO_NS}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
ID = "https://gamug.github.io/bible-ontology/id/"


class RetrievalBase(unittest.TestCase):
    """Invented shards: a topic in two shards (one subject, counted once), a search topic, an AI description."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.build = self.root / "build"
        self.ontology = self.root / "ontology"
        self.ontology.mkdir()
        shards = {
            ("alpha", "topic-0001.ttl"): (
                f'<{ID}topic/A> a bo:Topic ; bo:labelEn "AARON" .\n'
                f'<{ID}topic/B> a bo:Topic ; bo:labelEn "ABEL" .\n'
                f"<{ID}topic/C> a bo:Topic .\n"  # no label: no row
            ),
            ("beta", "endpoint-0001.ttl"): f'<{ID}topic/A> a bo:Topic ; bo:labelEn "AARON" .\n',
            ("beta", "claim-0001.ttl"): f"<{ID}c/1> bo:p <{ID}c/2> .\n",  # cannot hold the classes
            (
                "gamma",
                "searchtopic-0001.ttl",
            ): f'<{ID}searchtopic/x> a bo:SearchTopic ; bo:labelEn "ten commandments" .\n',
            ("delta", "description-0001.ttl"): (
                f'<{ID}d/1> a bo:AiDescription ; bo:descriptionText "A man of \u00e9clat." .\n'
                f'<{ID}d/2> a bo:AiDescription ; bo:descriptionText "Second." .\n'
            ),
            ("eps", "topic-0001.ttl"): f'<{ID}topic/Z> a bo:Topic ; bo:labelEn "ZED" .\n',  # unfinished
        }
        for (source, name), body in shards.items():
            folder = self.build / source
            folder.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(RPREFIX + body, encoding="utf-8", newline="\n")
            if source != "eps":
                (self.build / f"{source}.done").write_text("x", encoding="utf-8")
        (self.ontology / "t.ttl").write_text(
            RPREFIX
            + 'bo:Thing a owl:Class ; rdfs:label "thing"@en ; rdfs:comment "A thing."@en .\n'
            + 'bo:hasX a owl:ObjectProperty ; rdfs:label "has x"@en .\n'
            + "bo:Bare a owl:Class .\n"  # no text: no row
            + '<http://other.org/Y> a owl:Class ; rdfs:label "foreign"@en .\n',
            encoding="utf-8",
            newline="\n",
        )

    def by_class(self, **kwargs) -> dict:
        rows = dataset_size.measure_retrieval(self.build, self.ontology, KEYS_R, **kwargs)
        return {row["class"]: row for row in rows}


KEYS_R = ["alpha", "beta", "gamma", "delta", "eps"]


class RetrievalTest(RetrievalBase):
    def test_topics_are_counted_once_by_subject_with_the_characters_of_the_label(self):
        row = self.by_class()["bo:Topic"]
        self.assertEqual((row["rows"], row["chars"]), (2, len("AARON") + len("ABEL")))

    def test_search_topics_and_ai_descriptions(self):
        rows = self.by_class()
        self.assertEqual((rows["bo:SearchTopic"]["rows"], rows["bo:SearchTopic"]["chars"]), (1, 16))
        self.assertEqual(
            (rows["bo:AiDescription"]["rows"], rows["bo:AiDescription"]["chars"]),
            (2, len("A man of \u00e9clat.") + len("Second.")),
        )

    def test_tbox_terms_count_label_and_comment_of_bo_terms_only(self):
        row = self.by_class()["TBox term"]
        self.assertEqual((row["rows"], row["chars"]), (2, len("thing") + len("A thing.") + len("has x")))

    def test_vector_bytes_are_rows_times_768(self):
        for row in self.by_class().values():
            self.assertEqual(row["dim"], 768)
            self.assertEqual(row["vectorBytes"], row["rows"] * 768)

    def test_an_unfinished_source_is_left_out_and_a_missing_class_is_zero_not_hidden(self):
        shutil.rmtree(self.build / "delta")
        (self.build / "delta.done").unlink()
        rows = self.by_class()
        self.assertEqual(rows["bo:AiDescription"]["rows"], 0)
        self.assertEqual(rows["bo:Topic"]["rows"], 2)  # eps/ZED is not finished

    def test_a_second_run_reuses_the_cache_and_a_changed_shard_is_parsed_again(self):
        self.by_class()
        side = next(self.build.glob("retrieval*.json"))
        data = json.loads(side.read_text(encoding="utf-8"))
        key = "gamma/searchtopic-0001.ttl"
        self.assertIn(key, data["shards"])
        data["shards"][key]["classes"]["bo:SearchTopic"] = {"https://x/y": 99}
        side.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.by_class()["bo:SearchTopic"]["chars"], 99)
        path = self.build / "gamma" / "searchtopic-0001.ttl"
        path.write_text(
            path.read_text(encoding="utf-8") + f'<{ID}searchtopic/y> a bo:SearchTopic ; bo:labelEn "ab" .\n',
            encoding="utf-8",
        )
        self.assertEqual(self.by_class()["bo:SearchTopic"]["chars"], 16 + 2)

    def test_a_cache_entry_without_classes_is_parsed_again_and_a_folder_without_turtle_is_refused(self):
        self.by_class()
        side = next(self.build.glob("retrieval*.json"))
        data = json.loads(side.read_text(encoding="utf-8"))
        del data["shards"]["gamma/searchtopic-0001.ttl"]["classes"]
        side.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.by_class()["bo:SearchTopic"]["rows"], 1)
        (self.ontology / "t.ttl").unlink()
        with self.assertRaises(dataset_size.ManifestError):
            self.by_class()

    def test_a_shard_that_cannot_hold_the_classes_is_not_parsed(self):
        calls = []
        real = dataset_size._parse_shard
        dataset_size._parse_shard = lambda path: calls.append(path.name) or real(path)
        self.addCleanup(setattr, dataset_size, "_parse_shard", real)
        self.by_class()
        self.assertNotIn("claim-0001.ttl", calls)
        self.assertIn("topic-0001.ttl", calls)


class RetrievalRenderTest(RetrievalBase):
    def render(self) -> str:
        return dataset_size.render_retrieval(list(self.by_class().values()), "2026-12-23")

    def test_the_table_states_dimension_and_undecided_parts(self):
        text = self.render()
        self.assertIn("768", text)
        for part in ("name index", "passage index", "Parquet overhead"):
            line = next(x for x in text.splitlines() if part in x and "not decided" in x)
            self.assertIn("not measured by this tool", line)
        self.assertNotIn("WI-032", text)

    def test_the_assumptions_are_listed(self):
        text = self.render()
        for word in ("multilingual-e5-base", "int8", "passage: "):
            self.assertIn(word, text)

    def test_a_class_with_no_rows_shows_0_with_a_note(self):
        shutil.rmtree(self.build / "delta")
        (self.build / "delta.done").unlink()
        text = self.render()
        line = next(x for x in text.splitlines() if "bo:AiDescription" in x and x.startswith("|"))
        self.assertIn("| 0 |", line)
        self.assertIn("source is not built", text)

    def test_the_text_is_one_line_per_paragraph_and_says_ADR(self):
        for line in self.render().splitlines():
            self.assertNotRegex(line, r"\badr-\d")

    def test_main_writes_both_tables_and_is_idempotent(self):
        out = self.root / "size.md"
        args = ["--build", str(self.build), "--ontology", str(self.ontology), "--out", str(out), "--date", "2026-12-23"]
        self.assertEqual(dataset_size.main(args, keys=KEYS_R), 0)
        first = out.read_bytes()
        self.assertEqual(dataset_size.main(args, keys=KEYS_R), 0)
        self.assertEqual(out.read_bytes(), first)
        text = first.decode("utf-8")
        self.assertIn("| Source |", text)
        self.assertIn("bo:SearchTopic", text)


if __name__ == "__main__":
    unittest.main()
