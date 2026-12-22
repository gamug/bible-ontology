"""TASK-072: the bridge graph, one claim per candidate and the ends it points at (FR-012, adr-012, adr-023)."""

import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from nave_text import document as nave_document
from nave_text import lines
from rdflib import OWL, RDF, SKOS, Graph, Literal
from tipnr_text import document as tipnr_document
from tipnr_text import form, person, place

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.name_match import add_matches, find_matches
from bible_ontology.nave import parse as parse_nave
from bible_ontology.nave_import import add_topics, topic_node
from bible_ontology.passage import BO
from bible_ontology.pins import load_pins
from bible_ontology.shards import write_shards
from bible_ontology.textguard import unapproved_text
from bible_ontology.tipnr import parse as parse_tipnr
from bible_ontology.tipnr_import import add_names, entity_node

SOURCE = load_pins()["name-match"]
RECORDS = [
    ["PERSON(s)", person("Aaron@Exo.4.14=H0175"), form(unique="Aaron@Exo.4.14")],
    ["PERSON(s)", person("Abdon@Jdg.12.13=H9101"), form(unique="Abdon@Jdg.12.13")],
    ["PLACE", place("Abdon@Jos.21.30=H9102")],
    ["PLACE+PERSON", place("Etam@1Ch.4.3-=H9103")],
    ["PERSON(s)", person("Unrelated@Gen.1.1=H9104"), form(unique="Unrelated@Gen.1.1")],
]
ENTRIES = (
    ("AARON", "-A priest"),
    ("ABDON", "-A judge"),
    ("ETAM", lines("-A rock", "-Also called ZED")),
    ("ZEAL", "-A topic with no name"),
)


def build(entries=ENTRIES, records=RECORDS):
    nave, tipnr = parse_nave(nave_document(*entries)), parse_tipnr(tipnr_document(*records))
    kinds = defaultdict(Graph)
    matches, _ = find_matches(nave, tipnr)
    add_matches(matches, SOURCE, kinds)
    return nave, tipnr, matches, kinds


def everything(kinds) -> Graph:
    graph = Graph()
    for part in kinds.values():
        graph += part
    return graph


class BridgeTest(unittest.TestCase):
    def test_each_candidate_has_one_claim_from_the_topic_to_its_name(self):
        _, tipnr, _, kinds = build()
        graph = kinds["match"]
        found = {
            (graph.value(c, BO.claimSubject), graph.value(c, BO.nameMatchTarget)): c
            for c in graph.subjects(RDF.type, BO.NameMatch)
        }
        by_tag = {r.tag: entity_node(r) for r in tipnr.records}
        self.assertEqual(
            set(found),
            {
                (topic_node("AARON", 0), by_tag["Aaron@Exo.4.14"]),
                (topic_node("ABDON", 0), by_tag["Abdon@Jdg.12.13"]),
                (topic_node("ABDON", 0), by_tag["Abdon@Jos.21.30"]),
                (topic_node("ETAM", 0), by_tag["Etam@1Ch.4.3-"]),
            },
        )

    def test_the_claim_says_how_many_candidates_there_are_and_whether_it_is_ambiguous(self):
        _, _, _, kinds = build()
        graph = kinds["match"]
        for claim in graph.subjects(RDF.type, BO.NameMatch):
            heading = str(graph.value(claim, BO.claimSubject)).rsplit("/", 1)[1]
            count = 2 if heading == "ABDON" else 1
            self.assertEqual(graph.value(claim, BO.candidateCount), Literal(count), heading)
            self.assertEqual(graph.value(claim, BO.ambiguous), Literal(count > 1), heading)
            self.assertEqual(graph.value(claim, BO.method), Literal("exact-normalised"))
        self.assertEqual(
            {str(s).rsplit("/", 1)[1] for s in graph.objects(None, BO.claimSubject)}, {"AARON", "ABDON", "ETAM"}
        )

    def test_an_alias_match_says_alias(self):
        entries = (("ETAM", "-Also called OREB"),)
        records = [["PLACE", place("Oreb@Gen.1.1=H9002")]]
        _, _, _, kinds = build(entries, records)
        (claim,) = kinds["match"].subjects(RDF.type, BO.NameMatch)
        self.assertEqual(kinds["match"].value(claim, BO.method), Literal("alias"))

    def test_nothing_links_the_two_ends_but_the_claim_and_nothing_is_identity(self):
        _, _, _, kinds = build()
        graph = everything(kinds)
        for identity in (OWL.sameAs, SKOS.exactMatch, SKOS.closeMatch):
            self.assertEqual(list(graph.triples((None, identity, None))), [])
        topic = topic_node("AARON", 0)
        self.assertEqual(
            {p for p, _ in graph.predicate_objects(topic)} - {RDF.type, BO.sourceTag, BO.labelEn, BO.depth}, set()
        )

    def test_the_ends_repeat_what_their_own_sources_write_and_only_for_matched_names(self):
        nave, tipnr, _, kinds = build()
        topics, names = defaultdict(Graph), defaultdict(Graph)
        add_topics(nave, SOURCE, topics)
        add_names(tipnr, SOURCE, names)
        written = set(topics["topic"]) | set(names["entity"])
        ends = set(kinds["endpoint"])
        self.assertTrue(ends <= written, ends - written)
        subjects = set(kinds["endpoint"].subjects())
        self.assertIn(topic_node("AARON", 0), subjects)
        self.assertNotIn(topic_node("ZEAL", 0), subjects)
        self.assertNotIn(entity_node(tipnr.records[-1]), subjects)
        place_person = entity_node(tipnr.records[3])
        self.assertEqual(set(kinds["endpoint"].objects(place_person, RDF.type)), {BO.Place, BO.Person})
        self.assertEqual(kinds["endpoint"].value(topic_node("AARON", 0), BO.depth), Literal(1))

    def test_the_bridge_passes_the_shapes_alone_and_the_text_guard(self):
        _, _, _, kinds = build()
        kinds["source"] = Graph()
        add_source(kinds["source"], SOURCE)
        warnings = check(kinds)
        self.assertEqual(warnings, 0)
        self.assertEqual(unapproved_text(everything(kinds)), [])

    def test_the_same_input_gives_the_same_files(self):
        out = []
        for _ in range(2):
            kinds = build()[3]
            with tempfile.TemporaryDirectory() as folder:
                paths = write_shards(Path(folder), "name-match", kinds)
                out.append({p.name: p.read_bytes() for p in paths})
        self.assertEqual(out[0], out[1])
        self.assertEqual(set(out[0]), {"match-0001.ttl", "endpoint-0001.ttl"})

    def test_no_match_writes_no_graph(self):
        _, _, matches, kinds = build((("ZEAL", "-A"),), RECORDS)
        self.assertEqual(matches, [])
        self.assertEqual(sum(len(g) for g in kinds.values()), 0)


if __name__ == "__main__":
    unittest.main()
