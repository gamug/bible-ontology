"""TASK-172: the index keeps the coordinates and the description links, never the description text (adr-037)."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
import rdflib

from bible_ontology import graph_store, thinking_gather
from bible_ontology.graph_store import GraphStore, Location
from bible_ontology.passage import BO as _BO

BO = str(_BO)
ID = "https://gamug.github.io/bible-ontology/id/"
PRE = f"@prefix bo: <{BO}> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix id: <{ID}> .\n"
ONTOLOGY = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n" + f"@prefix bo: <{BO}> .\nbo:parentOf a owl:ObjectProperty .\n"
)
TIPNR = """
id:loc1 a bo:Location ; bo:latitude "31.7"^^xsd:decimal ; bo:longitude "35.2"^^xsd:decimal .
id:desc1 a bo:AiDescription ; bo:describes id:place1 ; bo:descriptionText "SECRET-TEXT-ONE" ; bo:aiModel "invented" .
id:desc2 a bo:AiDescription ; bo:describes id:person1 ; bo:descriptionText "SECRET-TEXT-TWO" .
"""
GEO = """
id:geo1 a bo:Location ; bo:latitude "31.71"^^xsd:decimal ; bo:longitude "35.21"^^xsd:decimal ;
    bo:confidence "0.9"^^xsd:decimal ; bo:tipnrTag "Jerusalem@Jos.15.8" ; bo:source id:src1 .
id:onlylat a bo:Location ; bo:latitude "1.0"^^xsd:decimal .
id:onlylon a bo:Location ; bo:longitude "2.0"^^xsd:decimal .
id:geo2 a bo:Location ; bo:latitude "-1.5"^^xsd:decimal ; bo:longitude "20"^^xsd:decimal .
"""


def shard(build: Path, source: str, name: str, text: str) -> None:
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
def world(tmp_path: Path):
    build = tmp_path / "build"
    shard(build, "tipnr", "all-0001.ttl", TIPNR)
    shard(build, "geocoding", "location-0001.ttl", GEO)
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    return build, ontology, tmp_path / "index.sqlite"


def make(world) -> int:
    build, ontology, db = world
    return graph_store.build_index(build, db, ontology, progress=False)


def test_the_locations_are_indexed_with_their_coordinates_confidence_and_tag(world):
    make(world)
    store = GraphStore(world[2])
    try:
        assert store.location(ID + "loc1") == Location(ID + "loc1", 31.7, 35.2, None, None)
        assert store.location(ID + "geo1") == Location(ID + "geo1", 31.71, 35.21, 0.9, "Jerusalem@Jos.15.8")
        assert store.location(ID + "geo2") == Location(ID + "geo2", -1.5, 20.0, None, None)
        assert store.location(ID + "nothing") is None
    finally:
        store.close()


def test_a_description_gives_the_node_it_describes_and_a_non_description_gives_none(world):
    make(world)
    store = GraphStore(world[2])
    try:
        assert store.described_node(ID + "desc1") == ID + "place1"
        assert store.described_node(ID + "desc2") == ID + "person1"
        assert store.described_node(ID + "loc1") is None
    finally:
        store.close()


def test_the_description_text_is_in_no_table(world):
    make(world)
    with closing(sqlite3.connect(world[2])) as db:
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            for row in db.execute(f'SELECT * FROM "{table}"'):
                assert "SECRET-TEXT" not in repr(row), table
    assert b"SECRET-TEXT" not in world[2].read_bytes()


def test_the_counts_are_numbers_only(world):
    make(world)
    store = GraphStore(world[2])
    try:
        assert store.counts() == {"locations": 3, "descriptions": 2}
    finally:
        store.close()


def test_an_index_of_the_previous_version_is_rebuilt(world, monkeypatch):
    monkeypatch.setattr(graph_store, "VERSION", graph_store.VERSION - 1)
    assert make(world) == 2
    monkeypatch.undo()
    assert make(world) == 2  # the version changed: every shard is parsed again
    assert make(world) == 0
    store = GraphStore(world[2])
    try:
        assert store.location(ID + "loc1") is not None
    finally:
        store.close()


def test_a_stopped_rebuild_resumes_and_keeps_the_new_rows(world, monkeypatch):
    original = graph_store.parse_shard
    seen = []

    def stop_after_one(path, chainable):
        if seen:
            raise KeyboardInterrupt
        seen.append(path)
        return original(path, chainable)

    monkeypatch.setattr(graph_store, "parse_shard", stop_after_one)
    with pytest.raises(KeyboardInterrupt):
        make(world)
    monkeypatch.setattr(graph_store, "parse_shard", original)
    assert make(world) == 1
    store = GraphStore(world[2])
    try:
        assert store.counts() == {"locations": 3, "descriptions": 2}
    finally:
        store.close()


def test_the_main_report_gives_counts_and_no_description_text(world, capsys):
    build, ontology, db = world
    code = graph_store.main(["--build", str(build), "--ontology", str(ontology), "--out", str(db)])
    out = capsys.readouterr().out
    assert code == 0
    assert "3 locations" in out and "2 description links" in out
    assert "SECRET" not in out


# --- the allowance of route store queries (design 5.1: 26 per question, outside GATHER_MAX_CALLS)


def test_the_route_allowance_refuses_the_27th_query_with_a_note():
    assert thinking_gather.ROUTE_STORE_QUERIES == 26
    allowance = thinking_gather.RouteAllowance()
    notes: list[str] = []
    allowed = [allowance.spend(notes.append) for _ in range(27)]
    assert allowed == [True] * 26 + [False]
    assert allowance.used == 26
    assert any("route" in note and "26" in note for note in notes)
    assert allowance.spend(notes.append) is False
    assert allowance.used == 26
    assert len(notes) == 1  # the note is not repeated


def test_the_two_new_queries_count_against_the_allowance(world):
    make(world)
    store = GraphStore(world[2])
    try:
        allowance = thinking_gather.RouteAllowance()
        notes: list[str] = []
        results = []
        for number in range(27):
            query = store.location if number % 2 else store.described_node
            results.append(allowance.call(notes.append, query, ID + "loc1"))
        assert allowance.used == 26
        assert results[-1] is thinking_gather.REFUSED
        assert results[0] is None  # a real answer (no description there), not a refusal
        assert any("route" in note for note in notes)
    finally:
        store.close()


def test_the_version_is_pinned_and_a_version_2_index_is_stale(world):
    assert graph_store.VERSION == 3
    _, ontology, db = world
    chainable = sorted(graph_store.read_chainable(ontology))
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as old:
        old.executescript(
            "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            "CREATE TABLE shard (path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, rdflib TEXT NOT NULL);"
            "INSERT INTO meta VALUES ('complete', '1');"
        )
        old.execute("INSERT INTO meta VALUES ('stamp', ?)", (json.dumps({"version": 2, "chainable": chainable}),))
        old.commit()
    assert make(world) == 2
    store = GraphStore(db)
    try:
        assert store.counts() == {"locations": 3, "descriptions": 2}
    finally:
        store.close()


def test_a_location_with_only_one_coordinate_is_not_indexed(world):
    make(world)
    store = GraphStore(world[2])
    try:
        assert store.location(ID + "onlylat") is None
        assert store.location(ID + "onlylon") is None
    finally:
        store.close()


def test_a_location_in_two_shards_is_counted_once(world):
    build, _, db = world
    shard(
        build,
        "other",
        "location-0001.ttl",
        'id:geo1 a bo:Location ; bo:latitude "31.71"^^xsd:decimal ; bo:longitude "35.21"^^xsd:decimal .\n',
    )
    assert make(world) == 3
    store = GraphStore(db)
    try:
        assert store.counts()["locations"] == 3
    finally:
        store.close()


def test_a_changed_shard_loses_its_old_location_and_description_rows(world):
    make(world)
    build, _, db = world
    shard(
        build,
        "tipnr",
        "all-0001.ttl",
        TIPNR.replace("id:loc1 a bo:Location", "id:loc9 a bo:Location").replace("desc2", "desc9"),
    )
    assert make(world) == 1
    store = GraphStore(db)
    try:
        assert store.location(ID + "loc1") is None and store.location(ID + "loc9") is not None
        assert store.described_node(ID + "desc2") is None and store.described_node(ID + "desc9") is not None
    finally:
        store.close()


def test_the_progress_bar_path_runs_without_error(world, capsys):
    from bible_ontology import progress

    progress.enable(True)
    try:
        build, ontology, db = world
        assert graph_store.build_index(build, db, ontology, progress=True) == 2
    finally:
        progress.enable(False)
    assert "SECRET" not in capsys.readouterr().err


def _described(tmp_path: Path, name: str, first: str, second: str, split: bool) -> GraphStore:
    build = tmp_path / name / "build"
    line = 'id:d1 a bo:AiDescription ; bo:describes id:{} ; bo:descriptionText "SECRET-TEXT" .\n'
    if split:
        shard(build, "a", "d-0001.ttl", line.format(first))
        shard(build, "b", "d-0001.ttl", line.format(second))
    else:
        shard(build, "a", "d-0001.ttl", line.format(first) + line.format(second).replace("id:d1", "id:d1"))
    ontology = tmp_path / name / "ontology"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    db = tmp_path / name / "index.sqlite"
    graph_store.build_index(build, db, ontology, progress=False)
    return GraphStore(db)


@pytest.mark.parametrize("split", [False, True])
def test_described_node_does_not_depend_on_insertion_order(tmp_path, split):
    picks = []
    for name, first, second in (("one", "zeta", "alpha"), ("two", "alpha", "zeta")):
        store = _described(tmp_path, name, first, second, split)
        try:
            picks.append(store.described_node(ID + "d1"))
        finally:
            store.close()
    assert picks == [ID + "alpha", ID + "alpha"]


def test_the_cli_report_has_only_counts(world, capsys):
    build, ontology, db = world
    assert graph_store.main(["--build", str(build), "--ontology", str(ontology), "--out", str(db)]) == 0
    out = capsys.readouterr().out
    assert out.strip() == f"graph_store: {db}: 2 shards parsed, 3 locations, 2 description links"
    assert "desc1" not in out and "SECRET" not in out
