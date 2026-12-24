"""TASK-130: the read-only graph loader over invented shards and a tiny invented ontology (WI-034, adr-037)."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import rdflib

from bible_ontology import graph_store
from bible_ontology.graph_store import Claim, Edge, GraphStore, GraphStoreError, NameMatch, Source
from bible_ontology.passage import BO as _BO

BO = str(_BO)
EX = "http://example.org/"
HEAD = (
    f"@prefix bo: <{BO}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix ex: <http://example.org/> .\n"
)
ONTOLOGY = (
    HEAD
    + """
bo:parentOf a owl:ObjectProperty ; bo:chainable true .
bo:crossReference a owl:ObjectProperty ; bo:chainable true .
bo:seeAlso a owl:ObjectProperty ; bo:chainable false .
bo:siblingOf a owl:ObjectProperty .
"""
).replace("@prefix ex:", "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix ex:")
FAMILY = (
    HEAD
    + """
ex:abraham a bo:Person ; bo:labelEn "Abraham" ; bo:parentOf ex:isaac ; bo:parentOf ex:ishmael ; bo:seeAlso ex:isaac .
ex:isaac a bo:Person ; bo:labelEn "Isaac" ; bo:siblingOf ex:ishmael .
ex:c1 a bo:Claim ; bo:claimSubject ex:abraham ; bo:claimPredicate bo:parentOf ; bo:claimObject ex:isaac ;
    bo:backedBy ex:p1 ; bo:marker "d" ; bo:descentKind "direct" ; bo:votes "5"^^xsd:integer ;
    bo:score "0.5"^^xsd:decimal ; bo:source ex:src1 .
ex:c2 a bo:Claim ; bo:claimSubject ex:abraham ; bo:claimPredicate bo:parentOf ; bo:claimObject ex:ishmael ;
    bo:noVerseInSource true ; bo:source ex:src1 .
ex:nm1 a bo:NameMatch ; bo:claimSubject ex:topicAbraham ; bo:nameMatchTarget ex:abraham ; bo:ambiguous true ;
    bo:candidateCount "2"^^xsd:integer ; bo:method "exact-normalised" ; bo:noVerseInSource true ; bo:source ex:src2 .
ex:pm1 a bo:PlaceMatch ; bo:claimSubject ex:geo1 ; bo:placeMatchTarget ex:canaan ; bo:ambiguous false ;
    bo:candidateCount "1"^^xsd:integer ; bo:method "name-match" ; bo:noVerseInSource true ; bo:source ex:src2 .
ex:al1 a bo:AlignmentClaim ; bo:claimSubject ex:p1 ; bo:claimPredicate bo:alignsTo ; bo:claimObject ex:p2 ;
    bo:backedBy ex:p1 ; bo:backedBy ex:p2 ; bo:source ex:src2 .
"""
)
SOURCE = (
    HEAD
    + """
ex:src1 a bo:Source ; bo:sourceName "Invented family" ; bo:licence "CC0" ; bo:attribution "Nobody" ;
    bo:sourceUrl "http://example.org/family" .
ex:src2 a bo:Source ; bo:sourceName "Invented matches" ; bo:licence "CC BY 4.0" ; bo:attribution "Someone" .
"""
)
PASSAGE = (
    HEAD
    + """
ex:p1 a bo:Passage ; bo:book ex:GEN ; bo:fromOrdinal "1001001"^^xsd:integer ; bo:toOrdinal "1001003"^^xsd:integer .
ex:p2 a bo:Passage ; bo:book ex:GEN ; bo:fromOrdinal "1002001"^^xsd:integer ; bo:toOrdinal "1002001"^^xsd:integer .
ex:p3 a bo:Passage ; bo:book ex:EXO ; bo:fromOrdinal "2001001"^^xsd:integer ; bo:toOrdinal "2001001"^^xsd:integer .
ex:p1 bo:crossReference ex:p3 .
ex:topicAbraham a bo:Topic ; rdfs:label "ABRAHAM" .
"""
)


def write_shard(build: Path, source: str, name: str, text: str) -> None:
    folder = build / source
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8", newline="\n")
    sidecar = build / f"{source}.triples.json"
    data = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else {}
    digest = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    data[name] = {"rdflib": rdflib.__version__, "sha256": digest, "triples": 1}
    sidecar.write_text(json.dumps(data), encoding="utf-8")
    (build / f"{source}.done").write_text("done", encoding="utf-8")


class GraphStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.build = self.root / "build"
        self.ontology = self.root / "ontology"
        self.ontology.mkdir()
        (self.ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
        write_shard(self.build, "alpha", "family-0001.ttl", FAMILY)
        write_shard(self.build, "alpha", "source-0001.ttl", SOURCE)
        write_shard(self.build, "beta", "passage-0001.ttl", PASSAGE)
        self.db = self.root / "graph" / "index.sqlite"

    def build_index(self, **kwargs) -> int:
        return graph_store.build_index(self.build, self.db, self.ontology, progress=False, **kwargs)

    def open(self) -> GraphStore:
        store = GraphStore(self.db)
        self.addCleanup(store.close)
        return store

    def store(self) -> GraphStore:
        self.build_index()
        return self.open()

    def test_chainable_is_exactly_the_annotated_properties(self):
        self.assertEqual(self.store().chainable(), frozenset({BO + "parentOf", BO + "crossReference"}))

    def test_second_run_parses_nothing_and_a_changed_shard_is_parsed_again(self):
        self.assertEqual(self.build_index(), 3)
        self.assertEqual(self.build_index(), 0)
        write_shard(self.build, "beta", "passage-0001.ttl", PASSAGE.replace('"1002001"', '"1002005"'))
        self.assertEqual(self.build_index(), 1)
        self.assertEqual(self.open().passage_range(EX + "p2"), (1002005, 1002005))
        self.assertEqual(self.build_index(), 0)

    def test_a_changed_shard_loses_its_old_rows(self):
        self.build_index()
        write_shard(self.build, "alpha", "family-0001.ttl", FAMILY.replace("ex:c2 a bo:Claim", "ex:c9 a bo:Claim"))
        self.assertEqual(self.build_index(), 1)
        store = self.open()
        self.assertEqual(store.claims_for(EX + "abraham", BO + "parentOf", EX + "ishmael")[0].iri, EX + "c9")
        self.assertEqual(len(store.claims_for(EX + "abraham", BO + "parentOf", EX + "ishmael")), 1)

    def test_a_source_without_done_is_skipped(self):
        (self.build / "beta.done").unlink()
        self.assertEqual(self.build_index(), 2)
        self.assertIsNone(self.open().passage_range(EX + "p1"))

    def test_a_hash_mismatch_raises_with_the_build_command(self):
        (self.build / "beta" / "passage-0001.ttl").write_text(PASSAGE + "\n", encoding="utf-8")
        with self.assertRaises(GraphStoreError) as caught:
            self.build_index()
        self.assertIn("bible_ontology.convert beta", str(caught.exception))

    def test_a_missing_sidecar_entry_raises(self):
        (self.build / "beta.triples.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(GraphStoreError):
            self.build_index()

    def test_a_stopped_run_resumes_with_the_missing_shards(self):
        original = graph_store.parse_shard
        calls = []

        def stop_after_one(path, chainable):
            if calls:
                raise KeyboardInterrupt
            calls.append(path)
            return original(path, chainable)

        graph_store.parse_shard = stop_after_one
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.build_index()
        finally:
            graph_store.parse_shard = original
        with self.assertRaises(GraphStoreError):  # the half-built index is refused
            self.open()
        self.assertEqual(self.build_index(), 2)
        self.assertEqual(self.open().label(EX + "abraham"), "Abraham")

    def test_a_triple_in_two_shards_survives_the_change_of_the_first(self):
        twin = (
            HEAD
            + "ex:abraham bo:parentOf ex:isaac .\nex:c1 a bo:Claim ; bo:claimSubject ex:abraham ;\n"
            + ("    bo:claimPredicate bo:parentOf ; bo:claimObject ex:isaac ; bo:backedBy ex:p1 .\n")
        )
        write_shard(self.build, "alpha", "family-0002.ttl", twin)
        self.build_index()
        write_shard(self.build, "alpha", "family-0001.ttl", HEAD + "ex:isaac a bo:Person ; bo:labelEn 'Isaac' .\n")
        self.assertEqual(self.build_index(), 1)
        store = self.open()
        self.assertEqual(
            store.neighbours(EX + "abraham", [BO + "parentOf"]), [Edge(EX + "abraham", BO + "parentOf", EX + "isaac")]
        )
        self.assertEqual(store.claim_backing(EX + "c1"), [EX + "p1"])
        self.assertEqual(len(store.claims_for(EX + "abraham", BO + "parentOf", EX + "isaac")), 1)

    def test_passages_labels_and_sources_are_forgotten_with_their_shard(self):
        self.build_index()
        write_shard(
            self.build,
            "beta",
            "passage-0001.ttl",
            HEAD + "ex:p2 a bo:Passage ; bo:fromOrdinal 1002001 ;\n    bo:toOrdinal 1002001 .\n",
        )
        (self.build / "alpha.done").unlink()
        self.assertEqual(self.build_index(), 1)
        store = self.open()
        self.assertIsNone(store.passage_range(EX + "p3"))
        self.assertIsNone(store.label(EX + "topicAbraham"))
        self.assertIsNone(store.label(EX + "abraham"))
        self.assertIsNone(store.source(EX + "src1"))
        self.assertEqual(store.passage_range(EX + "p2"), (1002001, 1002001))

    def test_a_changed_ontology_forgets_the_shards_that_are_gone(self):
        self.build_index()
        (self.build / "beta.done").unlink()
        (self.ontology / "edges.ttl").write_text(ONTOLOGY + "bo:siblingOf bo:chainable true .\n", encoding="utf-8")
        self.assertEqual(self.build_index(), 2)
        store = self.open()
        self.assertIsNone(store.passage_range(EX + "p1"))
        self.assertEqual(
            store.neighbours(EX + "isaac", [BO + "siblingOf"]), [Edge(EX + "isaac", BO + "siblingOf", EX + "ishmael")]
        )

    def test_a_corrupt_shard_or_ontology_raises_naming_the_file(self):
        write_shard(self.build, "beta", "passage-0001.ttl", "this is ( not turtle")
        with self.assertRaises(GraphStoreError) as caught:
            self.build_index()
        self.assertIn("passage-0001.ttl", str(caught.exception))
        (self.ontology / "edges.ttl").write_text("not turtle {", encoding="utf-8")
        with self.assertRaises(GraphStoreError) as caught:
            graph_store.read_chainable(self.ontology)
        self.assertIn("edges.ttl", str(caught.exception))

    def test_a_refused_index_leaves_the_file_free(self):
        self.build_index()
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE meta SET value = '0' WHERE key = 'complete'")
            db.commit()
        with self.assertRaises(GraphStoreError):
            GraphStore(self.db)
        self.db.unlink()  # fails on Windows while a connection is left open

    def test_an_index_with_the_old_layout_is_rebuilt(self):
        self.db.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.db)) as old:
            old.executescript(
                "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
                "CREATE TABLE edge (subject TEXT, predicate TEXT, object TEXT, shard TEXT,"
                " PRIMARY KEY (subject, predicate, object));"
                "CREATE TABLE claim (iri TEXT PRIMARY KEY, shard TEXT);"
                "INSERT INTO meta VALUES ('stamp', '{\"version\": 1, \"chainable\": []}');"
                "INSERT INTO meta VALUES ('complete', '1');"
            )
        self.assertEqual(self.build_index(), 3)
        self.assertEqual(self.open().label(EX + "abraham"), "Abraham")
        self.assertEqual(self.build_index(), 0)

    def test_a_path_with_a_space_a_hash_and_a_percent_opens(self):
        self.db = self.root / "my graph #1 100%" / "index.sqlite"
        self.assertEqual(self.store().label(EX + "abraham"), "Abraham")

    def test_a_garbage_index_file_raises_graph_store_error(self):
        self.db.parent.mkdir(parents=True)
        self.db.write_bytes(b"this is not a database " * 200)
        with self.assertRaises(GraphStoreError):
            self.build_index()
        with self.assertRaises(GraphStoreError):
            GraphStore(self.db)

    def test_a_write_through_the_store_fails(self):
        store = self.store()
        with self.assertRaises(sqlite3.OperationalError):
            store._db.execute("INSERT INTO label VALUES ('x', 'y', 'z')")

    def test_neighbours_follow_only_the_given_properties_and_are_sorted(self):
        store = self.store()
        self.assertEqual(
            store.neighbours(EX + "abraham", [BO + "parentOf"]),
            [
                Edge(EX + "abraham", BO + "parentOf", EX + "isaac"),
                Edge(EX + "abraham", BO + "parentOf", EX + "ishmael"),
            ],
        )
        self.assertEqual(store.neighbours(EX + "abraham", [BO + "seeAlso", BO + "siblingOf"]), [])
        self.assertEqual(
            store.neighbours(EX + "p1", [BO + "crossReference"]), [Edge(EX + "p1", BO + "crossReference", EX + "p3")]
        )
        self.assertEqual(store.neighbours(EX + "abraham", []), [])

    def test_claims_from_lists_the_claims_of_a_subject_for_the_predicates_with_their_backing(self):
        store = self.store()
        found = store.claims_from(EX + "abraham", [BO + "parentOf"])
        self.assertEqual([c.iri for c in found], [EX + "c1", EX + "c2"])
        self.assertEqual(found[0].passages, (EX + "p1",))
        self.assertEqual(found[0].object, EX + "isaac")
        self.assertEqual(len(store.claims_from(EX + "abraham", [BO + "parentOf"], limit=1)), 1)
        self.assertEqual(store.claims_from(EX + "abraham", []), [])
        self.assertEqual(store.claims_from(EX + "abraham", [BO + "occursIn"]), [])

    def test_name_matches_from_either_side_carry_ambiguous(self):
        store = self.store()
        expected = NameMatch(EX + "topicAbraham", EX + "abraham", True, "exact-normalised", 2, EX + "src2")
        self.assertEqual(store.name_matches(EX + "topicAbraham"), [expected])
        self.assertEqual(store.name_matches(EX + "abraham"), [expected])
        self.assertEqual(store.name_matches(EX + "isaac"), [])

    def test_a_claim_with_backing_and_a_name_match_without_a_verse(self):
        store = self.store()
        (claim,) = store.claims_for(EX + "abraham", BO + "parentOf", EX + "isaac")
        self.assertEqual(
            claim,
            Claim(
                EX + "c1",
                "Claim",
                BO + "parentOf",
                EX + "abraham",
                EX + "isaac",
                (EX + "p1",),
                "d",
                "direct",
                5,
                0.5,
                EX + "src1",
                None,
                None,
                None,
            ),
        )
        self.assertEqual(store.claim_backing(EX + "c1"), [EX + "p1"])
        (bare,) = store.claims_for(EX + "abraham", BO + "parentOf", EX + "ishmael")
        self.assertEqual(bare.passages, ())
        self.assertEqual(store.claim_backing(EX + "c2"), [])
        (match,) = store.claims_for(EX + "topicAbraham", None, EX + "abraham")
        self.assertEqual(
            (match.kind, match.passages, match.source, match.ambiguous), ("NameMatch", (), EX + "src2", True)
        )
        self.assertIsNone(match.predicate)
        self.assertEqual(store.claim_backing(match.iri), [])

    def test_claim_kind_is_the_local_name_of_the_type(self):
        store = self.store()
        kinds = {
            EX + "c1": "Claim",
            EX + "nm1": "NameMatch",
            EX + "pm1": "PlaceMatch",
            EX + "al1": "AlignmentClaim",
        }
        found = {}
        for subject, predicate, obj in [
            (EX + "abraham", BO + "parentOf", EX + "isaac"),
            (EX + "topicAbraham", None, EX + "abraham"),
            (EX + "geo1", None, EX + "canaan"),
            (EX + "p1", BO + "alignsTo", EX + "p2"),
        ]:
            for claim in store.claims_for(subject, predicate, obj):
                found[claim.iri] = claim
        self.assertEqual({iri: claim.kind for iri, claim in found.items()}, kinds)
        self.assertTrue(found[EX + "pm1"].ambiguous is False and found[EX + "pm1"].candidate_count == 1)
        self.assertIsNone(found[EX + "c1"].ambiguous)
        self.assertEqual(found[EX + "al1"].passages, (EX + "p1", EX + "p2"))

    def test_source_passage_and_label(self):
        store = self.store()
        self.assertEqual(
            store.source(EX + "src1"),
            Source(EX + "src1", "Invented family", "CC0", "Nobody", "http://example.org/family"),
        )
        self.assertIsNone(store.source(EX + "src2").url)
        self.assertIsNone(store.source(EX + "nothing"))
        self.assertEqual(store.passage_range(EX + "p1"), (1001001, 1001003))
        self.assertIsNone(store.passage_range(EX + "nothing"))
        self.assertEqual(store.label(EX + "topicAbraham"), "ABRAHAM")
        self.assertIsNone(store.label(EX + "nothing"))

    def test_passages_in_overlap_and_limit(self):
        store = self.store()
        self.assertEqual(store.passages_in(1001002, 1002001, 10), [EX + "p1", EX + "p2"])
        self.assertEqual(store.passages_in(1001002, 1002001, 1), [EX + "p1"])
        self.assertEqual(store.passages_in(3000000, 3999999, 5), [])

    def test_missing_database_is_refused(self):
        with self.assertRaises(GraphStoreError):
            GraphStore(self.root / "none.sqlite")

    def test_opening_the_store_writes_nothing(self):
        self.build_index()
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        store = self.open()
        store.label(EX + "abraham")
        store.neighbours(EX + "abraham", [BO + "parentOf"])
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        with closing(sqlite3.connect(f"file:{self.db.as_posix()}?mode=ro", uri=True)) as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertTrue({"edge", "claim", "backed", "passage", "label", "source", "shard"} <= tables)


if __name__ == "__main__":
    unittest.main()
