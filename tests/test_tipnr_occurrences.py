"""TASK-049: one occursIn arc with its claim for each name form and verse (FR-007, adr-007, adr-010)."""

import unittest
from collections import defaultdict

from rdflib import RDF, Graph, Literal, URIRef
from tipnr_text import document, form, person, place, strong, zorin

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text
from bible_ontology.tipnr import parse
from bible_ontology.tipnr_import import add_names, add_occurrences, form_node

SOURCE = Source("tipnr", "TIPNR", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())


def build(text: str):
    parsed = parse(text)
    kinds = defaultdict(Graph)
    problems = add_names(parsed, SOURCE, kinds)
    problems += add_occurrences(parsed, SOURCE, kinds)
    return parsed, kinds, problems


def verse(key: str) -> URIRef:
    return URIRef(f"{BASE}id/passage/{key}")


def with_refs(refs: str):
    return document(["PERSON(s)", person(), form(refs=refs)])


class OccurrenceTest(unittest.TestCase):
    def test_each_verse_is_an_occurs_in_arc_backed_by_that_verse(self):
        parsed, kinds, problems = build(with_refs("Gen.1.1; Exo.3.4"))
        node = form_node(parsed.records[0], parsed.records[0].forms[0])
        graph = kinds["occurrence"]
        self.assertEqual(set(graph.objects(node, BO.occursIn)), {verse("GEN.1.1"), verse("EXO.3.4")})
        for target in (verse("GEN.1.1"), verse("EXO.3.4")):
            (claim,) = graph.subjects(BO.claimObject, target)
            self.assertEqual(graph.value(claim, BO.claimSubject), node)
            self.assertEqual(graph.value(claim, BO.claimPredicate), BO.occursIn)
            self.assertEqual(list(graph.objects(claim, BO.backedBy)), [target])
            self.assertIsNone(graph.value(claim, BO.noVerseInSource))
        self.assertEqual(problems, [])

    def test_a_passage_is_a_verse_with_its_book_and_ordinals(self):
        _, kinds, _ = build(with_refs("Gen.1.1"))
        graph = kinds["passage"]
        node = verse("GEN.1.1")
        self.assertEqual(list(graph.objects(node, RDF.type)), [BO.Passage])
        self.assertEqual(graph.value(node, BO.fromOrdinal), Literal(1001001))
        self.assertEqual(graph.value(node, BO.toOrdinal), Literal(1001001))

    def test_a_verse_named_by_two_forms_is_one_passage_and_two_arcs(self):
        text = document(
            ["PERSON(s)", person(), form(refs="Gen.1.1"), form("Greek", "Z@G", strong("G9001", "b"), "Z", "Gen.1.1")]
        )
        _, kinds, _ = build(text)
        self.assertEqual(len(set(kinds["passage"].subjects(RDF.type, BO.Passage))), 1)
        self.assertEqual(len(list(kinds["occurrence"].subjects(BO.claimPredicate, BO.occursIn))), 2)

    def test_books_are_the_usfm_books_whatever_tipnr_calls_them(self):
        _, kinds, _ = build(with_refs("Jhn.3.16; Sng.2.1; 1Co.13.4"))
        found = {str(o).removeprefix(f"{BASE}id/passage/") for o in kinds["occurrence"].objects(None, BO.occursIn)}
        self.assertEqual(found, {"JHN.3.16", "SNG.2.1", "1CO.13.4"})

    def test_a_book_code_the_ontology_does_not_know_is_reported_and_has_no_arc(self):
        parsed, kinds, problems = build(with_refs("Gen.1.1; Xyz.2.2"))
        (problem,) = problems
        self.assertEqual(problem.text, "Xyz.2.2")
        self.assertIn("passage", problem.reason)
        self.assertEqual(problem.tag, parsed.records[0].tag)
        self.assertEqual(len(list(kinds["occurrence"].subjects(BO.claimPredicate, BO.occursIn))), 1)

    def test_a_psalm_title_at_verse_zero_is_reported_and_not_written(self):
        """Owner decision, 2026-12-21: verse 0 is skipped and reported (adr-007 allows verses 1 to 999)."""
        _, kinds, problems = build(with_refs("Psa.3.0; Psa.3.1"))
        self.assertEqual(
            [(p.text, p.reason) for p in problems],
            [("Psa.3.0", "verse 0 (a psalm title) is outside the passage model")],
        )
        found = set(kinds["occurrence"].objects(None, BO.occursIn))
        self.assertEqual(found, {verse("PSA.3.1")})

    def test_a_chapter_or_verse_outside_one_to_999_is_reported(self):
        for ref in ("Gen.0.1", "Gen.1.0", "Gen.1.1000"):
            with self.subTest(ref=ref):
                _, kinds, problems = build(with_refs(f"Exo.1.1; {ref}"))
                self.assertEqual([p.text for p in problems], [ref])
                self.assertEqual(len(list(kinds["occurrence"].subjects(BO.claimPredicate, BO.occursIn))), 1)

    def test_a_form_that_was_not_imported_gets_no_arc(self):
        septuagint = form("LXX addition", "Edem|Z@Gen.1.1", strong("H9009"), "Edem", "LXX.Gen.46.20")
        _, kinds, problems = build(document(["PERSON(s)", person(), form(), septuagint, form()]))
        self.assertEqual(len(list(kinds["occurrence"].subjects(BO.claimPredicate, BO.occursIn))), 1)
        self.assertEqual(len([p for p in problems if "Septuagint" in p.reason]), 1)

    def test_a_repeated_form_adds_no_verses_of_its_own(self):
        text = document(["PERSON(s)", person(), form(refs="Gen.1.1"), form(refs="Gen.9.9")])
        _, kinds, problems = build(text)
        found = set(kinds["occurrence"].objects(None, BO.occursIn))
        self.assertEqual(found, {verse("GEN.1.1")})
        self.assertEqual(len(problems), 1)

    def test_the_whole_graph_passes_the_shapes_with_only_the_location_warnings(self):
        _, kinds, _ = build(document(zorin(), ["PLACE", place()]))
        source = Graph()
        add_source(source, SOURCE)
        self.assertEqual(check({**kinds, "source": source}), 2)

    def test_the_text_guard_passes_on_every_kind(self):
        _, kinds, _ = build(document(zorin(), ["PLACE", place()]))
        whole = Graph()
        for part in kinds.values():
            whole += part
        self.assertEqual(unapproved_text(whole), [])

    def test_two_runs_give_the_same_triples(self):
        text = document(zorin(), ["PLACE", place()])
        first, second = build(text)[1], build(text)[1]
        for name in first:
            self.assertEqual(set(first[name]), set(second[name]))


if __name__ == "__main__":
    unittest.main()
