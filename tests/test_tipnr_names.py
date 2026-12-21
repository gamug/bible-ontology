"""TASK-048: names, name forms and locations from TIPNR records (FR-007, adr-008, adr-011)."""

import unittest
from collections import defaultdict
from decimal import Decimal

from rdflib import RDF, Graph, Literal, URIRef
from tipnr_text import ALEPH, document, form, person, place, row, strong, zorin

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text
from bible_ontology.tipnr import parse
from bible_ontology.tipnr_import import add_names, entity_node, form_node, location_node

SOURCE = Source("tipnr", "TIPNR", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())


def build(text: str):
    parsed = parse(text)
    kinds = defaultdict(Graph)
    problems = add_names(parsed, SOURCE, kinds)
    return parsed, kinds, problems


def one(*record_lines) -> tuple:
    parsed, kinds, problems = build(document(*record_lines))
    return parsed.records[0], kinds, problems


def merged(kinds) -> Graph:
    graph = Graph()
    for part in kinds.values():
        graph += part
    return graph


class EntityTest(unittest.TestCase):
    def test_a_person_becomes_a_person_node_with_tag_label_and_type(self):
        record, kinds, problems = one(zorin())
        node = entity_node(record)
        graph = kinds["entity"]
        self.assertEqual(node, URIRef(f"{BASE}id/person/Zorin%40Gen.1.1-Exo"))
        self.assertEqual(list(graph.objects(node, RDF.type)), [BO.Person])
        self.assertEqual(graph.value(node, BO.sourceTag), Literal("Zorin@Gen.1.1-Exo"))
        self.assertEqual(graph.value(node, BO.labelEn), Literal("Zorin"))
        self.assertEqual(graph.value(node, BO.sourceType), Literal("Male"))
        self.assertIsNone(graph.value(node, BO.excluded))
        self.assertEqual(problems, [])

    def test_underscores_in_a_label_become_spaces_and_odd_tag_characters_are_encoded(self):
        record, kinds, _ = one(["PERSON(s)", person("Mary_Magdalene's#1@Mat.27.56-Jhn=H9007"), form()])
        node = entity_node(record)
        self.assertEqual(kinds["entity"].value(node, BO.labelEn), Literal("Mary Magdalene's#1"))
        self.assertEqual(str(node), f"{BASE}id/person/Mary_Magdalene%27s%231%40Mat.27.56-Jhn")

    def test_a_person_of_type_group_is_a_group_and_not_a_person(self):
        record, kinds, _ = one(["PERSON(s)", person("Amorites@Gen.10.16-Amo=H9008", kind="Group"), form()])
        node = entity_node(record)
        self.assertEqual(list(kinds["entity"].objects(node, RDF.type)), [BO.Group])
        self.assertTrue(str(node).startswith(f"{BASE}id/group/"))
        self.assertEqual(kinds["entity"].value(node, BO.sourceType), Literal("Group"))

    def test_a_place_is_a_place_and_a_place_and_person_is_both(self):
        link = "https://x/@1.5,2.5,14z"
        mixed = row("Etam@1Ch.4.3-=H5862H", "Etam", "", "", link, "", ">", "#s", "Place")
        parsed, kinds, _ = build(document(["PLACE", place()], ["PLACE+PERSON", mixed]))
        oreb, etam = parsed.records
        self.assertEqual(list(kinds["entity"].objects(entity_node(oreb), RDF.type)), [BO.Place])
        self.assertEqual(set(kinds["entity"].objects(entity_node(etam), RDF.type)), {BO.Place, BO.Person})
        self.assertEqual(entity_node(etam), URIRef(f"{BASE}id/place/Etam%401Ch.4.3-"))

    def test_other_names_carry_the_excluded_flag_and_an_excluded_group_stays_an_other_name(self):
        def other(tag, kind):
            return row(tag, "d", "", "", "", "", ">", "#s", kind)

        parsed, kinds, _ = build(
            document(
                ["OTHER", other("Ziv@1Ki.6.1-=H2099", "Time")],
                ["OTHER", other("Moabites@Num.1.1=H2100", "Group")],
                ["EXCLUDED OTHER", other("Latin@Luk.23.38-Jhn=G4515", "Language")],
                ["EXCLUDED OTHER", other("Cuth@2Ki.17.24=H2101", "Group")],
            )
        )
        ziv, moabites, latin, cuth = (entity_node(r) for r in parsed.records)
        graph = kinds["entity"]
        self.assertEqual(list(graph.objects(ziv, RDF.type)), [BO.OtherName])
        self.assertEqual(graph.value(ziv, BO.excluded), Literal(False))
        self.assertEqual(list(graph.objects(moabites, RDF.type)), [BO.Group])
        self.assertIsNone(graph.value(moabites, BO.excluded))
        self.assertEqual(graph.value(latin, BO.excluded), Literal(True))
        self.assertEqual(list(graph.objects(cuth, RDF.type)), [BO.OtherName])
        self.assertEqual(graph.value(cuth, BO.excluded), Literal(True))
        self.assertEqual(graph.value(cuth, BO.sourceType), Literal("Group"))


class FormTest(unittest.TestCase):
    def test_each_form_is_a_node_linked_from_its_entity_by_a_claim_with_no_verse(self):
        record, kinds, _ = one(zorin())
        (named,) = record.forms
        node = form_node(record, named)
        graph = kinds["form"]
        self.assertEqual(list(graph.objects(node, RDF.type)), [BO.NameForm])
        self.assertEqual(graph.value(node, BO.originalText), Literal(ALEPH))
        self.assertEqual(graph.value(node, BO.translatedName), Literal("Zorin"))
        self.assertEqual(graph.value(node, BO.dStrong), Literal("H9001"))
        self.assertIn((entity_node(record), BO.hasForm, node), graph)
        (claim,) = graph.subjects(BO.claimObject, node)
        self.assertEqual(graph.value(claim, BO.claimSubject), entity_node(record))
        self.assertEqual(graph.value(claim, BO.claimPredicate), BO.hasForm)
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))

    def test_a_missing_original_or_translation_writes_nothing(self):
        record, kinds, _ = one(["PERSON(s)", person(), form("Mentioned", "Zorin@Gen.1.1-Exo", "H0802J=.", "[ ]")])
        node = form_node(record, record.forms[0])
        graph = kinds["form"]
        self.assertIsNone(graph.value(node, BO.originalText))
        self.assertIsNone(graph.value(node, BO.translatedName))
        self.assertEqual(graph.value(node, BO.dStrong), Literal("H0802J"))

    def test_the_form_node_does_not_depend_on_the_order_of_the_forms(self):
        a = form("Named", "Zorin@Gen.1.1-Exo", strong("H9001", "a"), "Zorin", "Gen.1.1")
        b = form("Greek", "Zorin@Gen.1.1-Exo", strong("G9001", "b"), "Zorin", "Mat.1.1")
        first = parse(document(["PERSON(s)", person(), a, b])).records[0]
        second = parse(document(["PERSON(s)", person(), b, a])).records[0]

        def nodes(record):
            return {f.original: form_node(record, f) for f in record.forms}

        self.assertEqual(nodes(first), nodes(second))
        self.assertEqual(len(set(nodes(first).values())), 2)

    def test_two_forms_that_differ_only_in_original_text_are_two_nodes(self):
        a = form("Name combined", "Z@Gen.1.1", strong("G0129H", "x+G1\u00abG1=y"), "Field of/ Blood", "Mat.27.8")
        b = form("Name combined", "Z@Gen.1.1", strong("G0129H", "x+G2\u00abG2=z"), "Field of/ Blood", "Act.1.19")
        _, kinds, problems = one(["PERSON(s)", person(), a, b])
        self.assertEqual(len(set(kinds["form"].subjects(RDF.type, BO.NameForm))), 2)
        self.assertEqual(problems, [])

    def test_two_forms_that_differ_only_in_translation_are_two_nodes(self):
        a = form("Named", "Z@Gen.1.1", translated="Zorin", refs="Gen.1.1")
        b = form("Named", "Z@Gen.1.1", translated="Zorin =KJV", refs="Gen.1.2")
        _, kinds, problems = one(["PERSON(s)", person(), a, b])
        self.assertEqual(len(set(kinds["form"].subjects(RDF.type, BO.NameForm))), 2)
        self.assertEqual(problems, [])

    def test_a_form_seen_twice_is_kept_once_and_reported(self):
        _, kinds, problems = one(["PERSON(s)", person(), form(), form()])
        self.assertEqual(len(set(kinds["form"].subjects(RDF.type, BO.NameForm))), 1)
        (problem,) = problems
        self.assertIn("twice", problem.reason)

    def test_a_form_found_only_in_the_septuagint_is_not_imported_and_is_reported(self):
        record, kinds, problems = one(
            [
                "PERSON(s)",
                person(),
                form(),
                form("LXX addition", "Edem|Z@Gen.1.1", strong("H9009"), "Edem", "LXX.Gen.46.20"),
            ]
        )
        self.assertEqual(len(record.forms), 2)
        self.assertEqual(len(set(kinds["form"].subjects(RDF.type, BO.NameForm))), 1)
        (problem,) = [p for p in problems if "no verse" in p.reason]
        self.assertEqual(problem.tag, record.tag)
        self.assertEqual(problem.line, record.forms[1].line)


class LocationTest(unittest.TestCase):
    def test_a_place_with_coordinates_has_a_location_with_a_claim_and_the_source(self):
        record, kinds, _ = one(["PLACE", place(link="https://www.google.com/maps/@33.545097,36.224661,14z")])
        node = location_node(record)
        graph = kinds["location"]
        self.assertEqual(node, URIRef(f"{BASE}id/location/Oreb%40Gen.1.1"))
        self.assertEqual(list(graph.objects(node, RDF.type)), [BO.Location])
        self.assertEqual(graph.value(node, BO.latitude), Literal(Decimal("33.545097")))
        self.assertEqual(graph.value(node, BO.longitude), Literal(Decimal("36.224661")))
        self.assertEqual(graph.value(node, BO.source), URIRef(f"{BASE}id/source/tipnr"))
        self.assertIsNone(graph.value(node, BO.confidence))
        self.assertIn((entity_node(record), BO.hasLocation, node), graph)
        (claim,) = graph.subjects(BO.claimObject, node)
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))

    def test_a_place_without_a_coordinate_gets_no_location(self):
        _, kinds, _ = one(["PLACE", place(link="https://www.google.com/maps/@,14z")])
        self.assertEqual(len(kinds["location"]), 0)
        self.assertGreater(len(kinds["entity"]), 0)

    def test_a_person_never_gets_a_location(self):
        _, kinds, _ = one(zorin())
        self.assertEqual(len(kinds["location"]), 0)


class WholeTest(unittest.TestCase):
    def test_entities_and_locations_pass_the_shapes_with_the_expected_warnings_only(self):
        _, kinds, _ = build(document(zorin(), ["PLACE", place()]))
        source = Graph()
        add_source(source, SOURCE)
        # forms need their occurrences (TASK-049), so check what does not depend on them
        part = {"entity": kinds["entity"], "location": kinds["location"], "source": source}
        warnings = check(part)
        self.assertEqual(warnings, 2)  # the place's location has no confidence and no Wikidata identifier

    def test_the_text_guard_passes_on_every_kind(self):
        _, kinds, _ = build(document(zorin(), ["PLACE", place()]))
        self.assertEqual(unapproved_text(merged(kinds)), [])

    def test_two_runs_give_the_same_triples(self):
        text = document(zorin(), ["PLACE", place()])
        first, second = merged(build(text)[1]), merged(build(text)[1])
        self.assertEqual(set(first), set(second))


if __name__ == "__main__":
    unittest.main()
