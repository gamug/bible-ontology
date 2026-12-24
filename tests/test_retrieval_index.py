"""TASK-122: the SQLite name and passage index, from invented shards and a tiny invented ontology (WI-032)."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from bible_ontology import retrieval_index
from bible_ontology.passage import BO as _BO

BO = str(_BO)
HEAD = (
    f"@prefix bo: <{BO}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix ex: <http://example.org/> .\n"
)
KEYS = ["alpha", "beta"]
SHARD_ENTITY = (
    HEAD
    + """
ex:abraham a bo:Person ; bo:labelEn "Abraham" ; bo:hasForm ex:f1 .
ex:abner a bo:Person ; bo:labelEn "Abner" .
ex:canaan a bo:Place ; bo:labelEn "Canaan" ; bo:hasForm ex:f2 .
ex:cl1 a bo:Claim ; bo:labelEn "never a claim" ; bo:claimSubject ex:abraham .
ex:t1 a bo:Topic ; bo:labelEn "never a topic" .
"""
)
SHARD_FORM = (
    HEAD
    + """
ex:f1 a bo:NameForm ; bo:dStrong "H0085" ; bo:originalText "אַבְרָהָם" ; bo:translatedName "Abraham =KJV" .
ex:f2 a bo:NameForm ; bo:dStrong "H3667" ; bo:translatedName "Canaan" .
"""
)
SHARD_PASSAGE = (
    HEAD
    + """
ex:p1 a bo:Passage ; bo:book ex:GEN ; bo:fromOrdinal "1001001"^^xsd:integer ; bo:toOrdinal "1001003"^^xsd:integer .
ex:p2 a bo:Passage ; bo:book ex:GEN ; bo:fromOrdinal "1002001"^^xsd:integer ; bo:toOrdinal "1002001"^^xsd:integer .
ex:p3 a bo:Passage ; bo:book ex:EXO ; bo:fromOrdinal "2001001"^^xsd:integer ; bo:toOrdinal "2001001"^^xsd:integer .
"""
)
ONTOLOGY = (
    HEAD
    + """
ex:GEN a bo:Book ; rdfs:label "Genesis" ; bo:usfmCode "GEN" ; bo:bookOrder 1 .
ex:EXO a bo:Book ; rdfs:label "Exodus" ; bo:usfmCode "EXO" ; bo:bookOrder 2 .
"""
)


def rows_of(path: Path) -> dict:
    with closing(sqlite3.connect(path)) as db:
        return {
            "names": db.execute("SELECT rowid, * FROM names ORDER BY rowid").fetchall(),
            "books": db.execute("SELECT * FROM books ORDER BY iri").fetchall(),
            "passages": db.execute("SELECT * FROM passages ORDER BY iri").fetchall(),
        }


class IndexTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.build_dir = self.root / "build"
        for source, name, text in [
            ("alpha", "entity-0001.ttl", SHARD_ENTITY),
            ("alpha", "form-0001.ttl", SHARD_FORM),
            ("beta", "passage-0001.ttl", SHARD_PASSAGE),
        ]:
            folder = self.build_dir / source
            folder.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        for source in KEYS:
            (self.build_dir / f"{source}.done").write_text("x", encoding="utf-8")
        self.ontology = self.root / "ontology"
        self.ontology.mkdir()
        (self.ontology / "o.ttl").write_text(ONTOLOGY, encoding="utf-8", newline="\n")
        self.out = self.root / "out" / "index.sqlite"

    def run_build(self):
        return retrieval_index.build(self.build_dir, self.ontology, self.out, KEYS)

    def query(self, sql, *args):
        with closing(sqlite3.connect(self.out)) as db:
            return db.execute(sql, args).fetchall()

    def test_counts_and_no_claim_or_topic(self):
        report = self.run_build()
        self.assertEqual((report["names"], report["forms"], report["books"], report["passages"]), (3, 2, 2, 3))
        self.assertEqual(self.query("SELECT count(*) FROM names WHERE iri LIKE '%cl1' OR iri LIKE '%t1'"), [(0,)])

    def test_name_prefix(self):
        self.run_build()
        hits = self.query("SELECT iri, kind FROM names WHERE names MATCH 'labelEn:ab*' ORDER BY iri")
        self.assertEqual(hits, [("http://example.org/abner", "Person"), ("http://example.org/abraham", "Person")])

    def test_strong_number_and_form_joins_back_to_entity(self):
        self.run_build()
        hits = self.query("SELECT iri, entity_iri, kind FROM names WHERE names MATCH 'dStrong:H3667'")
        self.assertEqual(hits, [("http://example.org/f2", "http://example.org/canaan", "NameForm")])
        original = self.query(
            "SELECT entity_iri, originalPointed FROM names WHERE names MATCH 'originalText:\u05d0\u05d1\u05e8\u05d4\u05dd'"
        )
        self.assertEqual(
            original, [("http://example.org/abraham", "\u05d0\u05b7\u05d1\u05b0\u05e8\u05b8\u05d4\u05b8\u05dd")]
        )

    def test_ordinal_range_and_book(self):
        self.run_build()
        hits = self.query(
            "SELECT iri, usfm_code FROM passages WHERE from_ordinal >= ? AND to_ordinal <= ? ORDER BY from_ordinal",
            1001001,
            1002001,
        )
        self.assertEqual([h[0] for h in hits], ["http://example.org/p1", "http://example.org/p2"])
        self.assertEqual({h[1] for h in hits}, {"GEN"})
        self.assertEqual(self.query("SELECT usfm_code FROM books ORDER BY book_order"), [("GEN",), ("EXO",)])
        plan = self.query("EXPLAIN QUERY PLAN SELECT * FROM passages WHERE from_ordinal >= 5")
        self.assertIn("passages_ordinals", str(plan))

    def test_rerun_skips_and_rows_read_back_are_equal(self):
        self.run_build()
        first = rows_of(self.out)
        report = self.run_build()
        self.assertTrue(report["skipped"])
        self.assertEqual(rows_of(self.out), first)

    def test_changed_input_rebuilds_and_matches_a_fresh_build(self):
        self.run_build()
        changed = SHARD_ENTITY.replace("Abner", "Abiel")
        (self.build_dir / "alpha" / "entity-0001.ttl").write_text(changed, encoding="utf-8", newline="\n")
        self.assertFalse(self.run_build()["skipped"])
        self.assertEqual(self.query("SELECT count(*) FROM names WHERE names MATCH 'labelEn:abiel'"), [(1,)])

    def test_a_changed_ontology_file_rebuilds(self):
        self.run_build()
        (self.ontology / "o.ttl").write_text(ONTOLOGY + "\n# changed\n", encoding="utf-8", newline="\n")
        self.assertFalse(self.run_build()["skipped"])

    def test_a_passage_with_a_missing_ordinal_is_left_out(self):
        path = self.build_dir / "beta" / "passage-0001.ttl"
        path.write_text(
            path.read_text(encoding="utf-8") + "ex:p9 a bo:Passage ; bo:book ex:GEN ; bo:fromOrdinal 5 .\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assertEqual(self.run_build()["passages"], 3)

    def test_no_temporary_file_is_left(self):
        self.run_build()
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["index.sqlite"])

    def test_main_reports_and_fails_on_missing_build(self):
        self.assertEqual(retrieval_index.main(["--build", str(self.root / "nope")]), 1)
        argv = ["--build", str(self.build_dir), "--ontology", str(self.ontology), "--out", str(self.out)]
        self.assertEqual(retrieval_index.main(argv, KEYS), 0)
        self.assertTrue(self.out.is_file())


if __name__ == "__main__":
    unittest.main()
