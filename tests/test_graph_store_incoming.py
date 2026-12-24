"""TASK-137 round 1: GraphStore.claims_to_object, the claims whose object is a passage in a range (invented shards)."""

import hashlib
import json
from pathlib import Path

import pytest
import rdflib

from bible_ontology import graph_store
from bible_ontology.graph_store import GraphStore
from bible_ontology.passage import BO as _BO

BO = str(_BO)
ID = "https://gamug.github.io/bible-ontology/id/"
PRE = (
    f"@prefix bo: <{BO}> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix id: <{ID}> .\n"
    f"@prefix p: <{ID}passage/> .\n"
)
ONTOLOGY = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    f"@prefix bo: <{BO}> .\n"
    "bo:crossReference a owl:ObjectProperty ; bo:chainable true .\n"
)
PASSAGES = """
p:a a bo:Passage ; bo:fromOrdinal "1001001"^^xsd:integer ; bo:toOrdinal "1001001"^^xsd:integer .
p:b a bo:Passage ; bo:fromOrdinal "1002001"^^xsd:integer ; bo:toOrdinal "1002003"^^xsd:integer .
p:c a bo:Passage ; bo:fromOrdinal "1003001"^^xsd:integer ; bo:toOrdinal "1003001"^^xsd:integer .
p:chapter a bo:Passage ; bo:fromOrdinal "1002001"^^xsd:integer ; bo:toOrdinal "1002999"^^xsd:integer .
p:far a bo:Passage ; bo:fromOrdinal "2001001"^^xsd:integer ; bo:toOrdinal "2001001"^^xsd:integer .
"""
CLAIMS = """
id:i1 a bo:Claim ; bo:claimSubject p:c ; bo:claimPredicate bo:crossReference ; bo:claimObject p:a ;
    bo:backedBy p:c ; bo:votes 12 .
id:i2 a bo:Claim ; bo:claimSubject p:far ; bo:claimPredicate bo:crossReference ; bo:claimObject p:a ;
    bo:backedBy p:far ; bo:votes 30 .
id:i3 a bo:Claim ; bo:claimSubject p:a ; bo:claimPredicate bo:crossReference ; bo:claimObject p:b ;
    bo:backedBy p:a ; bo:votes 20 .
id:i4 a bo:Claim ; bo:claimSubject p:a ; bo:claimPredicate bo:crossReference ; bo:claimObject p:chapter ;
    bo:backedBy p:a ; bo:votes 5 .
id:i5 a bo:Claim ; bo:claimSubject p:a ; bo:claimPredicate bo:occursIn ; bo:claimObject p:c ;
    bo:backedBy p:a .
id:i6 a bo:Claim ; bo:claimSubject p:a ; bo:claimPredicate bo:crossReference ; bo:claimObject p:far ;
    bo:backedBy p:a ; bo:votes 8 .
id:nov a bo:Claim ; bo:claimSubject p:a ; bo:claimPredicate bo:crossReference ; bo:claimObject p:c ;
    bo:backedBy p:a .
"""
CROSS = BO + "crossReference"


def write_shard(build: Path, source: str, name: str, text: str) -> None:
    folder = build / source
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(PRE + text, encoding="utf-8", newline="\n")
    sidecar = build / f"{source}.triples.json"
    data = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else {}
    digest = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    data[name] = {"rdflib": rdflib.__version__, "sha256": digest, "triples": 1}
    sidecar.write_text(json.dumps(data), encoding="utf-8")
    (build / f"{source}.done").write_text("done", encoding="utf-8")


@pytest.fixture
def store(tmp_path: Path):
    build, ontology = tmp_path / "build", tmp_path / "ontology"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    write_shard(build, "alpha", "passage-0001.ttl", PASSAGES)
    write_shard(build, "alpha", "claims-0001.ttl", CLAIMS)
    write_shard(build, "beta", "claims-0001.ttl", CLAIMS.split("id:i3")[0])  # i1 and i2 again in a second shard
    db = tmp_path / "graph" / "index.sqlite"
    graph_store.build_index(build, db, ontology, progress=False)
    opened = GraphStore(db)
    yield opened
    opened.close()


def iris(claims) -> list[str]:
    return [c.iri.rsplit("/", 1)[-1] for c in claims]


def test_claims_pointing_at_a_passage_that_overlaps_the_range_best_first(store):
    found = store.claims_to_object(1001001, 1001001)
    assert iris(found) == ["i2", "i1"]  # votes 30, then 12
    assert iris(store.claims_to_object(1000000, 3999999)) == ["i2", "i3", "i1", "i6", "i4", "i5", "nov"]
    assert found[0].subject.endswith("/passage/far") and found[0].votes == 30
    assert found[0].object.endswith("/passage/a")


def test_a_range_overlapping_a_passage_finds_its_claims_and_a_wide_range_finds_all(store):
    assert iris(store.claims_to_object(1002002, 1002002)) == ["i3", "i4"]  # b and chapter both hold the verse
    assert set(iris(store.claims_to_object(1000000, 3999999))) == {"i1", "i2", "i3", "i4", "i5", "i6", "nov"}


def test_predicates_filter(store):
    assert iris(store.claims_to_object(1003001, 1003001, [BO + "occursIn"])) == ["i5"]
    assert iris(store.claims_to_object(1003001, 1003001, [CROSS])) == ["nov"]
    assert store.claims_to_object(1001001, 1001001, ["%"]) == []
    assert iris(store.claims_to_object(1003001, 1003001, [])) == ["i5", "nov"]


def test_inside_keeps_only_objects_wholly_within_the_range(store):
    assert iris(store.claims_to_object(1002002, 1002002, inside=True)) == []
    assert iris(store.claims_to_object(1002001, 1002003, inside=True)) == ["i3"]
    assert iris(store.claims_to_object(1002001, 1002999, inside=True)) == ["i3", "i4"]


def test_the_claim_has_its_backing_and_a_claim_in_two_shards_is_listed_once(store):
    found = store.claims_to_object(1001001, 1001001)
    assert [len([c for c in found if c.iri == x.iri]) for x in found] == [1, 1]
    assert found[0].passages == (ID + "passage/far",)


def test_limit_is_clamped_and_a_bad_limit_means_twenty(store):
    assert len(store.claims_to_object(1000000, 3999999, limit=0)) == 1
    assert len(store.claims_to_object(1000000, 3999999, limit=-9)) == 1
    assert len(store.claims_to_object(1000000, 3999999, limit=2)) == 2
    assert len(store.claims_to_object(1000000, 3999999, limit=10_000)) == 7  # clamped to 50, only 7 exist
    assert len(store.claims_to_object(1000000, 3999999, limit="many")) == 7  # a bad limit is the default 20
    assert len(store.claims_to_object(1000000, 3999999, limit=None)) == 7


def test_bad_ordinals_find_nothing_and_huge_ones_are_clamped(store):
    assert store.claims_to_object(1001001, 1000000) == []  # inverted
    assert store.claims_to_object("x", 5) == []
    assert store.claims_to_object(None, None) == []
    assert iris(store.claims_to_object(-(10**30), 10**30, [BO + "occursIn"])) == ["i5"]


def test_text_in_predicates_is_only_a_bound_value(store):
    assert store.claims_to_object(1001001, 1001001, ["x'; DROP TABLE claim; --"]) == []
    assert len(store.claims_to_object(1001001, 1001001)) == 2


def test_the_query_uses_the_claim_object_index_and_writes_nothing(store):
    plan = " ".join(
        row[3]
        for row in store._db.execute(
            "EXPLAIN QUERY PLAN SELECT c.iri FROM claim c WHERE c.object IN "
            "(SELECT iri FROM passage WHERE from_ordinal <= ? AND to_ordinal >= ?)",
            (1, 2),
        )
    )
    assert "claim_object" in plan
    with pytest.raises(Exception, match="readonly"):
        store._db.execute("DELETE FROM claim")
