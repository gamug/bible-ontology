"""TASK-121: the rows to be vectorised, from invented shards and a tiny invented ontology (WI-032)."""

import json
import tempfile
import unittest
from pathlib import Path

from bible_ontology import retrieval_rows
from bible_ontology.passage import BO as _BO

BO = str(_BO)
HEAD = f"@prefix bo: <{BO}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix ex: <http://example.org/> .\n"
KEYS = ["alpha", "beta"]

SHARD_A = (
    HEAD
    + """
ex:t2 a bo:Topic ; bo:labelEn "Second topic" .
ex:t1 a bo:Topic ; bo:labelEn "First topic" .
ex:s1 a bo:SearchTopic ; bo:labelEn "a search" .
ex:c1 a bo:Claim ; bo:labelEn "never a row" .
ex:src a bo:Source ; bo:labelEn "never a source" .
ex:n1 a bo:Person ; bo:labelEn "never a name" ; bo:translatedName "Nom" .
ex:p1 a bo:Passage ; bo:usfmCode "GEN" ; bo:descriptionText "never a passage text" .
"""
)
SHARD_B = (
    HEAD
    + """
ex:t1 a bo:Topic ; bo:labelEn "First topic" .
ex:t3 a bo:Topic ; bo:labelEn "Third topic" .
ex:t4 a bo:Topic ; bo:labelEn "" .
"""
)
ONTOLOGY = (
    HEAD
    + """
bo:Thing a owl:Class ; rdfs:label "Thing" ; rdfs:comment "A thing." .
bo:hasThing a owl:ObjectProperty ; rdfs:label "has thing" .
bo:NoText a owl:Class .
ex:Foreign a owl:Class ; rdfs:label "foreign" .
"""
)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.build = self.root / "build"
        for source, name, text in [("alpha", "a-0001.ttl", SHARD_A), ("beta", "b-0001.ttl", SHARD_B)]:
            folder = self.build / source
            folder.mkdir(parents=True)
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
            (self.build / f"{source}.done").write_text("x", encoding="utf-8")
        self.ontology = self.root / "ontology"
        self.ontology.mkdir()
        (self.ontology / "o.ttl").write_text(ONTOLOGY, encoding="utf-8", newline="\n")

    def extract(self):
        return retrieval_rows.extract(self.build, self.ontology, KEYS)


class ExtractTest(Base):
    def test_rows_of_each_class_sorted_by_iri_and_counted_once(self):
        rows, _ = self.extract()
        self.assertEqual(
            [r["iri"] for r in rows["Topic"]],
            ["http://example.org/t1", "http://example.org/t2", "http://example.org/t3"],
        )
        self.assertEqual([r["text"] for r in rows["Topic"]], ["First topic", "Second topic", "Third topic"])
        self.assertEqual([r["iri"] for r in rows["SearchTopic"]], ["http://example.org/s1"])
        self.assertEqual({r["class"] for r in rows["Topic"]}, {"Topic"})

    def test_tbox_text_is_label_plus_comment_and_only_bo_terms_with_text(self):
        rows, _ = self.extract()
        self.assertEqual(
            {r["iri"]: r["text"] for r in rows["TBox"]}, {BO + "Thing": "Thing A thing.", BO + "hasThing": "has thing"}
        )

    def test_an_empty_class_has_no_rows_and_is_reported(self):
        rows, empty = self.extract()
        self.assertEqual(rows["AiDescription"], [])
        self.assertEqual(empty, ["AiDescription"])

    def test_nothing_else_is_read(self):
        rows, _ = self.extract()
        texts = " ".join(r["text"] for cls in rows.values() for r in cls)
        for banned in ("never", "Nom", "GEN"):
            self.assertNotIn(banned, texts)

    def test_no_passage_prefix_at_this_step(self):
        rows, _ = self.extract()
        self.assertFalse(any(r["text"].startswith("passage:") for cls in rows.values() for r in cls))

    def test_ids_are_unique_and_deterministic(self):
        first, _ = self.extract()
        second, _ = self.extract()
        self.assertEqual(first, second)
        ids = [r["id"] for cls in first.values() for r in cls]
        self.assertEqual(len(ids), len(set(ids)))

    def test_an_unfinished_source_is_left_out(self):
        (self.build / "beta.done").unlink()
        rows, _ = self.extract()
        self.assertEqual(len(rows["Topic"]), 2)


class BuildTest(Base):
    def out(self):
        return self.root / "out"

    def run_build(self):
        return retrieval_rows.build(self.build, self.ontology, self.out(), KEYS)

    def test_writes_one_json_lines_file_per_non_empty_class(self):
        report = self.run_build()
        self.assertEqual(
            sorted(p.name for p in self.out().glob("*.jsonl")), ["SearchTopic.jsonl", "TBox.jsonl", "Topic.jsonl"]
        )
        lines = (self.out() / "Topic.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(set(json.loads(lines[0])), {"id", "iri", "text", "class"})
        self.assertEqual(report["counts"]["Topic"], 3)
        self.assertEqual(report["empty"], ["AiDescription"])

    def test_a_rerun_is_byte_identical(self):
        self.run_build()
        before = {p.name: p.read_bytes() for p in self.out().glob("*.jsonl")}
        self.assertTrue((self.build / retrieval_rows.CACHE_NAME).is_file())
        self.run_build()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.out().glob("*.jsonl")})
        self.assertEqual(list(self.out().glob("*.tmp")) + list(self.out().glob(".*.tmp")), [])

    def test_a_current_cache_entry_is_used_and_the_shard_is_not_parsed_again(self):
        self.run_build()
        side = self.build / retrieval_rows.CACHE_NAME
        data = json.loads(side.read_text(encoding="utf-8"))
        topics = data["shards"]["beta/b-0001.ttl"]["classes"]["bo:Topic"]
        iri = next(i for i in topics if i.endswith("t3"))
        topics[iri] = "TAMPERED"
        side.write_text(json.dumps(data), encoding="utf-8")
        self.run_build()
        self.assertIn("TAMPERED", (self.out() / "Topic.jsonl").read_text(encoding="utf-8"))

    def test_the_row_id_is_sixteen_hex_characters_and_a_subject_with_an_empty_text_has_no_row(self):
        self.run_build()
        rows = [json.loads(x) for x in (self.out() / "Topic.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertRegex(row["id"], r"^[0-9a-f]{16}$")
            self.assertTrue(row["text"])

    def test_a_stale_file_of_a_now_empty_class_is_removed(self):
        self.out().mkdir()
        (self.out() / "AiDescription.jsonl").write_text("old\n", encoding="utf-8")
        self.run_build()
        self.assertFalse((self.out() / "AiDescription.jsonl").exists())

    def test_main_prints_the_counts_and_the_empty_class(self):
        import contextlib
        import io

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = retrieval_rows.main(
                ["--build", str(self.build), "--ontology", str(self.ontology), "--out", str(self.out())], KEYS
            )
        self.assertEqual(code, 0)
        self.assertIn("AiDescription", buffer.getvalue())
        self.assertIn("0", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
