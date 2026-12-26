"""TASK-175: the location route of the plan phase (design sections 3.5 and 5.1) over an invented index."""

import hashlib
import json
from pathlib import Path

import pytest
import rdflib
from test_navigator_tools import HITS, ID, ONTOLOGY, PRE, FakeRetriever
from test_thinking_gather import claim, csv_text

from bible_ontology import graph_store, thinking_gather
from bible_ontology.bible_text import load_bible
from bible_ontology.grag_agent import BO_NS as BO
from bible_ontology.graph_store import GraphStore
from bible_ontology.thinking_gather import GatherResult, Pivots, gather, gather_session
from bible_ontology.thinking_plan import Plan, PlanPart

HEAD = f"@prefix loc: <{ID}location/> .\n@prefix gp: <{ID}geocoded-place/> .\n"


def pl(tag: str) -> str:
    """A TIPNR place IRI whose tail is the encoded tag (the importer's `entity_node`)."""
    return f"<{ID}place/{tag.replace('@', '%40')}>"


def lo(name: str) -> str:
    return f"<{ID}location/{name.replace('@', '%40')}>"


def place_lines() -> list[str]:
    lines = []
    for name in ("Tipa", "Geoa", "Matcha", "Nonea", "Aia", "Both"):
        lines.append(f'{pl(name + "@Gen.1.1")} a bo:Place ; bo:labelEn "{name}" .')
    lines += [
        'source:tipnr a bo:Source ; bo:sourceName "TIPNR" .',
        'source:geo a bo:Source ; bo:sourceName "OpenBible geocoding" .',
        'source:match a bo:Source ; bo:sourceName "Place match" .',
        # TIPNR location of Tipa and of Both
        claim("hl1", pl("Tipa@Gen.1.1"), "hasLocation", lo("Tipa@Gen.1.1"), " ; bo:source source:tipnr"),
        claim("hl2", pl("Both@Gen.1.1"), "hasLocation", lo("Both@Gen.1.1"), " ; bo:source source:tipnr"),
    ]
    return lines


def tipnr_ttl() -> str:
    return (
        PRE
        + HEAD
        + "\n".join(
            [
                (
                    f'{lo("Tipa@Gen.1.1")} a bo:Location ; bo:latitude "31.5"^^xsd:decimal ; '
                    'bo:longitude "35.5"^^xsd:decimal ; bo:source source:tipnr .'
                ),
                (
                    f'{lo("Both@Gen.1.1")} a bo:Location ; bo:latitude "10.5"^^xsd:decimal ; '
                    'bo:longitude "20.5"^^xsd:decimal ; bo:source source:tipnr .'
                ),
            ]
        )
        + "\n"
    )


def geo_ttl() -> str:
    def one(name: str, lat: str, lon: str, conf: str, tag: str) -> str:
        return (
            f'loc:{name} a bo:Location ; bo:latitude "{lat}"^^xsd:decimal ; bo:longitude "{lon}"^^xsd:decimal ; '
            f'bo:confidence "{conf}"^^xsd:decimal ; bo:tipnrTag "{tag}" ; bo:source source:geo .'
        )

    lines = [
        one("openbible-g1-0-0", "1.1", "2.1", "900", "Geoa@Gen.1.1"),
        one("openbible-g1-1-0", "1.2", "2.2", "500", "Geoa@Gen.1.1"),
        one("openbible-g1-2-0", "1.3", "2.3", "-100", "Geoa@Gen.1.1"),
        one("openbible-g2-0-0", "3.1", "4.1", "700", "Both@Gen.1.1"),
        # order tests: the IRI order opposes the confidence order; a tie falls back to the IRI
        one("openbible-o1-0-0", "7.1", "7.2", "100", "Ordr@Gen.1.1"),
        one("openbible-o2-0-0", "7.3", "7.4", "500", "Ordr@Gen.1.1"),
        one("openbible-o3-0-0", "7.5", "7.6", "900", "Ordr@Gen.1.1"),
        one("openbible-t2-0-0", "9.3", "9.4", "700", "Tie@Gen.1.1"),
        one("openbible-t1-0-0", "9.1", "9.2", "700", "Tie@Gen.1.1"),
        # the geocoded place 77 has no tag the TIPNR place shares: only a place match reaches it
        (
            'loc:openbible-77-0-0 a bo:Location ; bo:latitude "5.5"^^xsd:decimal ; bo:longitude "6.5"^^xsd:decimal ; '
            'bo:confidence "400"^^xsd:decimal ; bo:source source:geo .'
        ),
        # the geocoded place 88 is named only by an AI suggestion
        (
            'loc:openbible-88-0-0 a bo:Location ; bo:latitude "8.8"^^xsd:decimal ; bo:longitude "9.8"^^xsd:decimal ; '
            'bo:confidence "300"^^xsd:decimal ; bo:source source:geo .'
        ),
    ]
    return PRE + HEAD + "\n".join(lines) + "\n"


def geo_source_ttl() -> str:
    return PRE + 'source:geo a bo:Source ; bo:sourceName "OpenBible geocoding" .\n'


def match_ttl(name: str, geocoded: str, target: str, method: str) -> str:
    return (
        PRE + HEAD + f'id:{name} a bo:PlaceMatch ; bo:claimSubject gp:{geocoded} ; bo:geocodedPlaceId "{geocoded}" ; '
        f'bo:placeMatchTarget {pl(target)} ; bo:source source:match ; bo:method "{method}" ; '
        "bo:ambiguous false ; bo:candidateCount 1 .\n"
    )


def shard(build: Path, source: str, name: str, text: str) -> None:
    folder = build / source
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8", newline="\n")
    sidecar = build / f"{source}.triples.json"
    data = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else {}
    digest = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    data[name] = {"rdflib": rdflib.__version__, "sha256": digest, "triples": 1}
    sidecar.write_text(json.dumps(data), encoding="utf-8")
    (build / f"{source}.done").write_text("done", encoding="utf-8")


def make_store(tmp_path: Path, *, matches: bool = True, ai: bool = True) -> GraphStore:
    build = tmp_path / "build"
    shard(build, "alpha", "all-0001.ttl", PRE + HEAD + "\n".join(place_lines()) + "\n")
    shard(build, "tipnr", "location-0001.ttl", tipnr_ttl())
    shard(build, "geocoding", "location-0001.ttl", geo_ttl())
    shard(build, "geocoding", "source-0001.ttl", geo_source_ttl())
    if matches:
        shard(build, "place-match", "match-0001.ttl", match_ttl("m1", "77", "Matcha@Gen.1.1", "name-match"))
    if ai:
        shard(build, "place-match-ai", "match-0001.ttl", match_ttl("m2", "88", "Aia@Gen.1.1", "name-match"))
    ontology = tmp_path / "ontology"
    ontology.mkdir(exist_ok=True)
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    db = tmp_path / "index.sqlite"
    graph_store.build_index(build, db, ontology, progress=False)
    return GraphStore(db)


@pytest.fixture
def store(tmp_path: Path):
    opened = make_store(tmp_path)
    yield opened
    opened.close()


@pytest.fixture
def bare(tmp_path: Path):
    """An index with no `place-match` shard (the real index today); `place-match-ai` is still there."""
    opened = make_store(tmp_path, matches=False)
    yield opened
    opened.close()


@pytest.fixture
def bible(tmp_path: Path):
    path = tmp_path / "bible.csv"
    path.write_text(csv_text(), encoding="utf-8")
    return load_bible(path)


def pivots() -> Pivots:
    return Pivots(references=(), numbers=(), quotes=(), names=(), windows=(), words=())


def literal(pid="L1", kind="place", *, names=()) -> PlanPart:
    return PlanPart(pid, "literal", "the literal text", kind, "", names, (), ())


def theme(pid="T1", *, phrases=()) -> PlanPart:
    return PlanPart(pid, "underlying", "the theme text", "moral", "the reason", (), (), phrases)


def go(store, bible, *parts: PlanPart, status="ok") -> GatherResult:
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake)
    return gather(pivots(), session, fake, understanding=Plan(tuple(parts), status))


class Spy:
    """The store queries of the location route, by method name, with the arguments."""

    NAMES = ("claims_from", "location", "locations_by_tag", "place_match_locations")

    def __init__(self, store, monkeypatch) -> None:
        self.rows: list[tuple[str, tuple]] = []
        self.returned: list = []
        for name in self.NAMES:
            original = getattr(store, name)

            def wrapped(*a, _o=original, _n=name, **k):
                out = _o(*a, **k)
                self.rows.append((_n, a))
                self.returned.append(out)
                return out

            monkeypatch.setattr(store, name, wrapped)

    def of(self, name: str) -> list[tuple]:
        return [a for n, a in self.rows if n == name]

    def route_queries(self) -> list[str]:
        """The route queries: a `hasLocation` read, a location read, the tag join and the place match query."""
        return [
            n
            for n, a in self.rows
            if n in ("location", "locations_by_tag", "place_match_locations")
            or (n == "claims_from" and a[1] == [BO + "hasLocation"])
        ]


def location_facts(result: GatherResult, part: str = "L1") -> list:
    return [f for f in result.facts if f.model and f"suggested by the model for {part}: location" in f.routes]


def only(result: GatherResult, part: str = "L1"):
    (fact,) = location_facts(result, part)
    return fact


# --- the three cases and none


def test_a_tipnr_location_gives_its_coordinates_and_the_source(store, bible):
    fact = only(go(store, bible, literal(names=("Tipa",))))
    assert fact.label == "Tipa" and fact.kind == "place"
    assert fact.links == ("coordinates 31.5, 35.5",)
    assert fact.source == "TIPNR"


def test_geocoded_locations_of_the_same_tag_are_other_identifications_with_their_confidence(store, bible):
    fact = only(go(store, bible, literal(names=("Geoa",))))
    assert fact.links == (
        "other identification: coordinates 1.1, 2.1 (confidence 900)",
        "other identification: coordinates 1.2, 2.2 (confidence 500)",
        "other identification: coordinates 1.3, 2.3 (confidence -100)",
    )
    assert fact.source == "OpenBible geocoding"


def test_a_place_match_gives_the_coordinates_marked_as_matched_by_the_same_name_only(store, bible):
    fact = only(go(store, bible, literal(names=("Matcha",))))
    assert fact.links == ("matched by the same name only: coordinates 5.5, 6.5 (confidence 400)",)
    assert fact.source == "OpenBible geocoding; Place match"


def test_a_place_with_no_location_no_tag_partner_and_no_match_gets_no_fact(store, bible):
    result = go(store, bible, literal(names=("Nonea",)))
    assert not location_facts(result)
    assert not any(c.model and "location" in " ".join(c.routes) for c in [*result.verses, *result.facts])


# --- the order of the cases


def test_the_tipnr_location_comes_first_and_the_geocoded_one_of_its_tag_is_not_read(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    fact = only(go(store, bible, literal(names=("Both",))))
    assert fact.links == ("coordinates 10.5, 20.5",)
    assert not spy.of("locations_by_tag") and not spy.of("place_match_locations")


def test_the_geocoded_locations_come_before_a_place_match(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    only(go(store, bible, literal(names=("Geoa",))))
    assert len(spy.of("locations_by_tag")) == 1 and not spy.of("place_match_locations")


def test_a_place_match_is_read_only_when_neither_other_case_gave_coordinates(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    only(go(store, bible, literal(names=("Matcha",))))
    assert spy.route_queries() == ["claims_from", "locations_by_tag", "place_match_locations"]


def test_the_tag_join_is_the_exact_tag_of_the_place(store):
    found = store.locations_by_tag("Geoa@Gen.1.1", 2)
    assert [loc.iri.rsplit("/", 1)[-1] for loc in found] == ["openbible-g1-0-0", "openbible-g1-1-0"]
    assert store.locations_by_tag("Geoa@Gen.1", 5) == [] and store.locations_by_tag("", 5) == []


# --- the place matches: the local source only, and the skip


def test_with_no_place_match_claim_the_step_is_skipped_and_the_trace_says_so(bare, bible, monkeypatch):
    spy = Spy(bare, monkeypatch)
    result = go(bare, bible, literal(names=("Matcha",)))
    assert not location_facts(result)
    assert len(spy.of("place_match_locations")) == 1  # the one counted query of the step: it found 0 claims
    assert "routes L1 place-match: skipped, 0 claims" in result.notes
    assert "routes L1 location: 3 queries, 0 facts" in result.notes  # and it is one of the 3 of the part


def test_a_place_that_has_coordinates_never_reaches_the_place_match_step(bare, bible):
    result = go(bare, bible, literal(names=("Tipa",)))
    assert location_facts(result) and not any("place-match" in n for n in result.notes)


def test_the_place_match_ai_source_is_never_read(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(names=("Aia",)))
    assert not location_facts(result)
    assert "openbible-88" not in repr(spy.returned)
    # the AI shard holds a claim with the same method `name-match`: only its folder keeps it out
    found = store.place_match_locations(f"{ID}place/Aia%40Gen.1.1")
    assert found.claims == 0 and found.locations == []
    assert store.place_match_locations(f"{ID}place/Matcha%40Gen.1.1").claims == 1


def test_with_only_the_ai_source_in_the_index_the_step_is_skipped(bare, bible):
    assert bare.place_match_locations(f"{ID}place/Aia%40Gen.1.1").claims == 0
    result = go(bare, bible, literal(names=("Aia",)))
    assert not location_facts(result) and "routes L1 place-match: skipped, 0 claims" in result.notes


# --- the facts and the caps


def test_the_fact_carries_the_route_text_and_the_source(store, bible):
    fact = only(go(store, bible, literal(names=("Geoa",))))
    assert "suggested by the model for L1: location" in fact.routes
    assert fact.source


def test_a_part_makes_at_most_three_location_queries_and_two_facts(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(names=("Matcha", "Nonea", "Geoa")))
    assert len(spy.route_queries()) <= 3 == thinking_gather.ROUTE_LOCATION_QUERIES
    assert len(location_facts(result)) <= 2 == thinking_gather.ROUTE_FACTS
    # the cap of 3 queries binds first: a TIPNR location costs 2, so a second one is not read
    result = go(store, bible, literal(names=("Tipa", "Both", "Geoa")))
    assert [f.label for f in location_facts(result)] == ["Tipa"]


def test_a_geocoded_list_is_cut_to_three_locations(store):
    assert len(store.locations_by_tag("Geoa@Gen.1.1", 99)) <= 10
    assert len(store.locations_by_tag("Geoa@Gen.1.1")) == 3


def test_the_twenty_seventh_route_query_is_refused_with_a_note(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "ROUTE_STORE_QUERIES", 2)
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal("L1", names=("Matcha",)), literal("L2", names=("Geoa",)))
    assert len(spy.route_queries()) <= 2
    assert "routes: budget of 2 store queries reached" in result.notes


def test_the_allowance_is_shared_by_the_parts_and_the_routes(store, bible):
    result = go(
        store, bible, literal("L1", names=("Tipa",)), literal("L2", names=("Geoa",)), theme("T1", phrases=("v",))
    )
    assert [f.label for f in result.facts if f.model and "location" in " ".join(f.routes)] == ["Tipa", "Geoa"]
    assert len([f for f in result.facts if f.model]) <= thinking_gather.GATHER_PLAN_FACTS == 12


def test_the_route_fact_ranks_first_in_a_place_part_and_fills_only_its_share(store, bible):
    result = go(store, bible, literal("L1", names=("Tipa", "Geoa")), literal("L2", names=("Matcha",)))
    for part, expect in (("L1", 2), ("L2", 1)):
        mine = [f for f in result.facts if f.model and any(f"for {part}:" in r for r in f.routes)]
        assert len(mine) >= expect
        assert any(r.endswith(": location") for r in mine[0].routes)
    assert thinking_gather.GATHER_LITERAL_VERSES == 20


def test_the_fallback_plan_runs_no_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="", names=("Tipa",)), status="fallback")
    assert not spy.route_queries() and not location_facts(result)


def test_a_kind_that_is_not_a_place_runs_no_location_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="person", names=("Tipa",)))
    assert not spy.route_queries()


def test_a_theme_part_runs_no_location_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, theme("T1", phrases=("v",)))
    assert not spy.route_queries()


def test_the_tbox_term_has_location_turns_the_route_on_for_a_part_of_another_kind():
    assert thinking_gather.TBOX_ROUTES["hasLocation"] == ("location",)


def test_the_trace_holds_counts_and_ids_only(store, bible):
    result = go(store, bible, literal(names=("Matcha",)))
    notes = [n for n in result.notes if n.startswith("routes L1 location")]
    assert notes == ["routes L1 location: 3 queries, 1 fact"]
    shown = json.dumps([result.notes, result.trace, result.counts])
    for secret in ("5.5", "6.5", "same name", "OpenBible"):
        assert secret not in json.dumps(result.notes) and secret not in shown


def test_a_failing_store_gives_a_note_and_no_crash(store, bible, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(store, "locations_by_tag", broken)
    result = go(store, bible, literal(names=("Geoa",)))
    assert result.model_phase and any("failed" in n and "RuntimeError" in n for n in result.notes)


def test_two_runs_give_the_same_evidence(store, bible):
    first = go(store, bible, literal(names=("Tipa", "Geoa")))
    assert first == go(store, bible, literal(names=("Tipa", "Geoa")))


# --- one counted call is one SQL statement; the sources of a matched fact


def many_matches_ttl() -> str:
    lines = [PRE + HEAD]
    for n in range(1, 7):
        lines.append(match_ttl(f"mm{n}", f"5{n}", "Matcha@Gen.1.1", "name-match").replace(PRE + HEAD, ""))
        lines.append(
            f'loc:openbible-5{n}-0-0 a bo:Location ; bo:latitude "{n}.5"^^xsd:decimal ; '
            f'bo:longitude "{n}.6"^^xsd:decimal ; bo:confidence "{n}00"^^xsd:decimal .\n'
        )
    return "".join(lines)


def test_the_place_match_query_is_one_sql_statement_whatever_the_number_of_subjects(tmp_path):
    build = tmp_path / "build"
    shard(build, "alpha", "all-0001.ttl", PRE + HEAD + "\n".join(place_lines()) + "\n")
    shard(build, "place-match", "match-0001.ttl", many_matches_ttl())
    shard(build, "geocoding", "location-0001.ttl", geo_ttl())
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    graph_store.build_index(build, tmp_path / "index.sqlite", ontology, progress=False)
    opened = GraphStore(tmp_path / "index.sqlite")
    try:
        statements: list[str] = []
        opened._db.set_trace_callback(statements.append)
        found = opened.place_match_locations(f"{ID}place/Matcha%40Gen.1.1", 3)
        opened._db.set_trace_callback(None)
    finally:
        opened.close()
    assert len(statements) == 1
    assert found.claims == 5  # six subjects: the cap of 5 geocoded places
    assert [w.confidence for w in found.locations] == [500.0, 400.0, 300.0]  # most confident first, limited to 3


def test_a_matched_fact_cites_the_geocoding_source_and_the_place_match_source(store, bible):
    fact = only(go(store, bible, literal(names=("Matcha",))))
    assert fact.source == "OpenBible geocoding; Place match"


def test_a_geocoded_fact_cites_the_geocoding_source_alone(store, bible):
    assert only(go(store, bible, literal(names=("Geoa",)))).source == "OpenBible geocoding"


def test_the_tag_join_orders_by_confidence_not_by_iri(store):
    found = store.locations_by_tag("Ordr@Gen.1.1")
    assert [w.iri.rsplit("-", 3)[1] for w in found] == ["o3", "o2", "o1"]  # the largest IRI has the top confidence
    assert [w.confidence for w in found] == [900.0, 500.0, 100.0]


def test_the_tag_join_breaks_a_confidence_tie_by_iri(store):
    found = store.locations_by_tag("Tie@Gen.1.1")
    assert [w.iri.rsplit("-", 3)[1] for w in found] == ["t1", "t2"]
