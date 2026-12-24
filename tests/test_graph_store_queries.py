"""The label search and the reverse range lookup of GraphStore (WI-035, TASK-136), over invented shards."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import rdflib

from bible_ontology import graph_store
from bible_ontology.graph_store import GraphStore
from bible_ontology.passage import BO as _BO

BO = str(_BO)
HEAD = (
    f"@prefix bo: <{BO}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
)
ONTOLOGY = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    f"@prefix bo: <{BO}> .\n"
    "bo:parentOf a owl:ObjectProperty ; bo:chainable true .\n"
)
ID = "https://gamug.github.io/bible-ontology/id/"
PRE = (
    HEAD
    + f"@prefix id: <{ID}> .\n"
    + "".join(f"@prefix {k}: <{ID}{k}/> .\n" for k in ("person", "place", "topic", "searchtopic", "group"))
)


def labels_shard() -> str:
    lines = [
        'person:Moises a bo:Person ; bo:labelEn "Moisés" .',
        'person:Moses a bo:Person ; bo:labelEn "Moses" .',
        'place:MosesRock a bo:Place ; bo:labelEn "Moses Rock" .',
        'topic:MountMoses a bo:Topic ; rdfs:label "Mount of Moses" .',
        'searchtopic:Moseses a bo:SearchTopic ; rdfs:label "Moseses" .',
        'topic:Pct a bo:Topic ; rdfs:label "100% sure" .',
        'topic:Und a bo:Topic ; rdfs:label "a_b" .',
        'topic:Axb a bo:Topic ; rdfs:label "axb" .',
        'topic:Back a bo:Topic ; rdfs:label "c\\\\d" .',
        'topic:Cxd a bo:Topic ; rdfs:label "cxd" .',
        'group:Hittites a bo:Group ; rdfs:label "Hittites" .',
        'id:thing a bo:Topic ; rdfs:label "Odd thing" .',
    ]
    lines += [f'topic:Many{n:03d} a bo:Topic ; rdfs:label "Many {n:03d}" .' for n in range(300)]
    lines += [
        'topic:Abz a bo:Topic ; rdfs:label "abz" .',
        'topic:Aab a bo:Topic ; rdfs:label "aab" .',
        'topic:Decomposed a bo:Topic ; rdfs:label "a\u0301b\u0301" .',
        'topic:Tie a bo:Topic ; rdfs:label "Qzz" .',
        'topic:ManyExact a bo:Topic ; rdfs:label "Many" .',
        f'<{ID}person/id/place/Deep> a bo:Person ; rdfs:label "Zebra Deep" .',
    ]
    lines += [f'topic:Item{n:02d} a bo:Topic ; rdfs:label "Item {n:02d}" .' for n in range(60)]
    return PRE + "\n".join(lines) + "\n"


# the same Moses label again in a second shard: it must not be listed twice
LABELS_TWICE = (
    PRE
    + 'person:Moses a bo:Person ; bo:labelEn "Moses" .\n'
    + 'topic:Tie a bo:Topic ; rdfs:label "Qaa" .\n'
    + "".join(f'topic:Many{n:03d} a bo:Topic ; rdfs:label "Many {n:03d}" .\n' for n in range(300))
)

PASSAGES = (
    PRE
    + """
id:p1 a bo:Passage ; bo:fromOrdinal "1001001"^^xsd:integer ; bo:toOrdinal "1001003"^^xsd:integer .
id:p2 a bo:Passage ; bo:fromOrdinal "1002001"^^xsd:integer ; bo:toOrdinal "1002001"^^xsd:integer .
id:p3 a bo:Passage ; bo:fromOrdinal "2001001"^^xsd:integer ; bo:toOrdinal "2001001"^^xsd:integer .
id:big a bo:Passage ; bo:fromOrdinal "3001001"^^xsd:integer ; bo:toOrdinal "3005010"^^xsd:integer .
"""
)
CLAIMS = (
    PRE
    + """
id:c1 a bo:Claim ; bo:claimSubject topic:T1 ; bo:claimPredicate bo:parentOf ; bo:claimObject person:Moses ;
    bo:backedBy id:p1 ; bo:votes "5"^^xsd:integer ; bo:score "0.5"^^xsd:decimal .
id:c2 a bo:Claim ; bo:claimSubject topic:T2 ; bo:claimPredicate bo:seeAlso ; bo:claimObject person:Moses ;
    bo:backedBy id:p2 ; bo:votes "9"^^xsd:integer ; bo:score "0.9"^^xsd:decimal .
id:c3 a bo:Claim ; bo:claimSubject topic:T3 ; bo:claimPredicate bo:parentOf ; bo:claimObject person:Moses ;
    bo:backedBy id:p3 ; bo:votes "1"^^xsd:integer ; bo:score "0.1"^^xsd:decimal .
id:c4 a bo:Claim ; bo:claimSubject topic:T4 ; bo:claimPredicate bo:parentOf ; bo:claimObject person:Moses ;
    bo:backedBy id:big .
id:c5 a bo:Claim ; bo:claimSubject topic:T5 ; bo:claimPredicate bo:parentOf ; bo:claimObject person:Moses ;
    bo:backedBy id:p1 ; bo:backedBy id:p2 ; bo:votes "5"^^xsd:integer ; bo:score "0.5"^^xsd:decimal .
id:nm a bo:NameMatch ; bo:claimSubject topic:T6 ; bo:nameMatchTarget person:Moses ; bo:noVerseInSource true .
"""
)
# the same claim c1 with the same values in a second shard: one row in the answer
CLAIMS_TWICE = (
    PRE
    + """
id:c1 a bo:Claim ; bo:claimSubject topic:T1 ; bo:claimPredicate bo:parentOf ; bo:claimObject person:Moses ;
    bo:backedBy id:p1 ; bo:votes "5"^^xsd:integer ; bo:score "0.5"^^xsd:decimal .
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


class StoreQueriesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        build, ontology = root / "build", root / "ontology"
        ontology.mkdir()
        (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
        write_shard(build, "alpha", "labels-0001.ttl", labels_shard())
        write_shard(build, "alpha", "claims-0001.ttl", CLAIMS)
        write_shard(build, "alpha", "passage-0001.ttl", PASSAGES)
        write_shard(build, "beta", "labels-0001.ttl", LABELS_TWICE)
        write_shard(build, "beta", "claims-0001.ttl", CLAIMS_TWICE)
        self.db = root / "graph" / "index.sqlite"
        graph_store.build_index(build, self.db, ontology, progress=False)
        self.store = GraphStore(self.db)
        self.addCleanup(self.store.close)

    def names(self, text, **kwargs):
        return [m.label for m in self.store.find_labels(text, **kwargs)]

    # find_labels
    def test_accents_and_case_are_folded(self):
        found = self.store.find_labels("MOISES")
        self.assertEqual([(m.label, m.kind) for m in found], [("Moisés", "person")])
        self.assertEqual(self.names("moisés"), ["Moisés"])

    def test_exact_then_prefix_then_contains_then_shorter(self):
        self.assertEqual(self.names("moses"), ["Moses", "Moseses", "Moses Rock", "Mount of Moses"])

    def test_the_kind_is_the_segment_after_id_and_other_without_one(self):
        kinds = {m.label: m.kind for m in self.store.find_labels("", limit=5)}
        self.assertEqual(kinds, {})
        self.assertEqual({m.kind for m in self.store.find_labels("moses")}, {"person", "place", "searchtopic", "topic"})
        self.assertEqual([m.kind for m in self.store.find_labels("odd thing")], ["other"])
        self.assertEqual([m.kind for m in self.store.find_labels("hittites")], ["group"])

    def test_kinds_filter(self):
        self.assertEqual(self.names("moses", kinds=["place"]), ["Moses Rock"])
        self.assertEqual(self.names("moses", kinds=["place", "searchtopic"]), ["Moseses", "Moses Rock"])
        self.assertEqual(self.names("moses", kinds=[]), self.names("moses"))
        self.assertEqual(self.names("moses", kinds=["pla"]), [])
        self.assertEqual(self.names("hittites", kinds=["%"]), [])

    def test_a_label_in_two_shards_is_listed_once(self):
        self.assertEqual(self.names("moses").count("Moses"), 1)

    def test_like_wildcards_in_the_text_match_literally(self):
        self.assertEqual(self.names("%"), ["100% sure"])
        self.assertEqual(self.names("_"), ["a_b"])
        self.assertEqual(self.names("a_b"), ["a_b"])
        self.assertEqual(self.names("\\"), ["c\\d"])
        self.assertEqual(self.names("100%"), ["100% sure"])

    def test_blank_text_finds_nothing(self):
        for text in ("", "   ", "\t\n"):
            self.assertEqual(self.store.find_labels(text), [])

    def test_text_is_stripped_and_a_quote_is_only_text(self):
        self.assertEqual(self.names("  hittites  "), ["Hittites"])
        self.assertEqual(self.names("'; DROP TABLE label; --"), [])
        self.assertEqual(self.names("hittites"), ["Hittites"])

    def test_limit_is_clamped_between_one_and_fifty(self):
        self.assertEqual(len(self.store.find_labels("item")), 10)
        self.assertEqual(len(self.store.find_labels("item", limit=0)), 1)
        self.assertEqual(len(self.store.find_labels("item", limit=-5)), 1)
        self.assertEqual(len(self.store.find_labels("item", limit=1000)), 50)
        self.assertEqual(len(self.store.find_labels("item", limit=7)), 7)

    def test_the_labels_are_deterministic(self):
        first = self.store.find_labels("item", limit=50)
        self.assertEqual(first, self.store.find_labels("item", limit=50))
        self.assertEqual([m.label for m in first], sorted(m.label for m in first))

    def test_many_matches_keep_the_global_order_without_duplicates(self):
        found = self.store.find_labels("many", limit=50)
        self.assertEqual([m.label for m in found], ["Many"] + [f"Many {n:03d}" for n in range(49)])
        self.assertEqual(len({m.iri for m in found}), 50)
        self.assertEqual(
            self.names("a", limit=50),
            sorted(
                self.names("a", limit=50),
                key=lambda t: (0 if t.lower() == "a" else 1 if t.lower().startswith("a") else 2, len(t), t),
            ),
        )

    def test_the_kind_is_matched_exactly_from_the_iri(self):
        self.assertEqual(self.names("zebra"), ["Zebra Deep"])
        self.assertEqual(self.names("zebra", kinds=["person"]), ["Zebra Deep"])
        self.assertEqual(self.names("zebra", kinds=["place"]), [])  # a deeper segment is not the kind
        self.assertEqual(self.names("zebra", kinds=["id"]), [])
        self.assertEqual(self.names("zebra", kinds=["Person"]), [])  # case-sensitive
        self.assertEqual(self.names("odd thing", kinds=["other"]), ["Odd thing"])

    def test_a_bad_limit_means_the_default(self):
        for bad in (None, "x", [], 1.5e400):
            self.assertEqual(len(self.store.find_labels("item", limit=bad)), 10, bad)
        self.assertEqual(len(self.store.find_labels("item", limit="3")), 3)
        self.assertEqual(len(self.store.claims_to_range(1001001, 3005010, limit=None)), 5)
        self.assertEqual(len(self.store.claims_to_range(1001001, 3005010, limit="x")), 5)

    def test_bad_ordinals_find_nothing(self):
        for bad in (None, "x", [], float("nan")):
            self.assertEqual(self.store.claims_to_range(bad, 3005010), [], bad)
            self.assertEqual(self.store.claims_to_range(1001001, bad), [], bad)
        self.assertEqual(len(self.store.claims_to_range("1001001", "3005010")), 5)

    def test_the_rank_decides_before_the_length_and_the_text(self):
        # exact after folding (a longer raw label) before a shorter prefix, then a prefix before an earlier contains
        self.assertEqual(self.names("ab"), ["a\u0301b\u0301", "abz", "aab"])

    def test_one_label_of_a_node_with_two_is_chosen_by_the_smallest_text(self):
        self.assertEqual(self.names("q"), ["Qaa"])

    def test_kinds_as_a_text_is_one_kind(self):
        self.assertEqual(self.names("moses", kinds="person"), ["Moses"])
        self.assertEqual(self.names("moses", kinds="place"), ["Moses Rock"])
        self.assertEqual(self.names("moses", kinds="pla"), [])

    # claims_to_range
    def iris(self, *args, **kwargs):
        return [c.iri.rsplit("/", 1)[-1] for c in self.store.claims_to_range(*args, **kwargs)]

    def test_overlap_edges(self):
        self.assertEqual(self.iris(1001003, 1001003), ["c1", "c5"])  # the last verse of the passage
        self.assertEqual(self.iris(1001003, 1002000), ["c1", "c5"])  # touching its end only
        self.assertEqual(self.iris(1001004, 1001999), [])  # between two passages
        self.assertEqual(self.iris(1002001, 1002001), ["c2", "c5"])  # a single verse
        self.assertEqual(self.iris(3003005, 3003005), ["c4"])  # a range inside a larger passage
        self.assertEqual(self.iris(3000000, 3999999), ["c4"])  # a range around a passage
        self.assertEqual(self.iris(1001001, 1001001), ["c1", "c5"])

    def test_best_score_then_votes_then_iri_first_and_without_score_last(self):
        self.assertEqual(self.iris(1001001, 3005010), ["c2", "c1", "c5", "c3", "c4"])

    def test_the_claim_carries_what_a_reverse_topic_lookup_needs(self):
        (claim,) = self.store.claims_to_range(2001001, 2001001)
        self.assertEqual(claim.subject, ID + "topic/T3")
        self.assertEqual((claim.predicate, claim.object), (BO + "parentOf", ID + "person/Moses"))
        self.assertEqual((claim.kind, claim.votes, claim.score), ("Claim", 1, 0.1))
        self.assertEqual(claim.passages, (ID + "p3",))

    def test_a_claim_with_two_passages_lists_both_once(self):
        (claim,) = [c for c in self.store.claims_to_range(1001001, 1002001) if c.iri.endswith("c5")]
        self.assertEqual(claim.passages, (ID + "p1", ID + "p2"))

    def test_a_claim_in_two_shards_is_listed_once(self):
        self.assertEqual(self.iris(1001001, 1001001).count("c1"), 1)

    def test_a_name_match_without_a_verse_is_not_listed(self):
        self.assertNotIn("nm", self.iris(1000000, 3999999))

    def test_predicate_filter(self):
        self.assertEqual(self.iris(1001001, 3005010, predicates=[BO + "seeAlso"]), ["c2"])
        self.assertEqual(self.iris(1001001, 3005010, predicates=[BO + "seeAlso", BO + "parentOf"]).count("c2"), 1)
        self.assertEqual(self.iris(1001001, 3005010, predicates=[BO + "nothing"]), [])
        self.assertEqual(self.iris(1001001, 3005010, predicates=[]), self.iris(1001001, 3005010))

    def test_an_ordinal_beyond_a_64_bit_integer_is_clamped_not_an_error(self):
        huge = 10**30
        self.assertEqual(self.iris(1001001, huge), ["c2", "c1", "c5", "c3", "c4"])
        self.assertEqual(self.iris(-huge, 1001001), ["c1", "c5"])
        self.assertEqual(self.iris(-huge, huge), ["c2", "c1", "c5", "c3", "c4"])
        self.assertEqual(self.iris(huge, huge), [])
        self.assertEqual(self.iris(-huge, -huge), [])

    def test_from_after_to_is_empty(self):
        self.assertEqual(self.store.claims_to_range(1002001, 1001001), [])

    def test_limit_is_clamped_and_cuts_the_best_first(self):
        self.assertEqual(self.iris(1001001, 3005010, limit=2), ["c2", "c1"])
        self.assertEqual(self.iris(1001001, 3005010, limit=0), ["c2"])
        self.assertEqual(self.iris(1001001, 3005010, limit=-3), ["c2"])
        self.assertEqual(len(self.iris(1001001, 3005010, limit=1000)), 5)

    def test_the_claims_are_deterministic(self):
        self.assertEqual(self.store.claims_to_range(1001001, 3005010), self.store.claims_to_range(1001001, 3005010))

    # read-only
    def test_the_queries_write_nothing(self):
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.store.find_labels("moses")
        self.store.claims_to_range(1001001, 3005010)
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        with self.assertRaises(sqlite3.OperationalError):
            self.store._db.execute("DELETE FROM label")
        with closing(sqlite3.connect(f"file:{self.db.as_posix()}?mode=ro", uri=True)) as db:
            self.assertGreater(db.execute("SELECT count(*) FROM label").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
