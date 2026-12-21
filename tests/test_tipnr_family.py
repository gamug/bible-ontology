"""TASK-050: family arcs with their markers, and the tribe or nation relation (FR-007, adr-010, adr-017)."""

import unittest
import zlib
from collections import defaultdict

from rdflib import RDF, Graph, Literal, URIRef
from tipnr_text import document, form, person, place, row, zorin

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text
from bible_ontology.tipnr import parse
from bible_ontology.tipnr_import import add_family, add_names, add_occurrences, add_tribes

SOURCE = Source("tipnr", "TIPNR", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())
A, B, C = "Ada@Gen.1.1-Gen", "Bel@Gen.1.2-Gen", "Cor@Gen.1.3-Gen"


def member(tag, **kwargs):
    """A person record with one form that has a verse, so the whole graph can be validated."""
    return ["PERSON(s)", person(f"{tag}=H9{zlib.crc32(tag.encode()) % 900 + 100}", **kwargs), form(unique=tag)]


def node(tag, kind="person"):
    return URIRef(f"{BASE}id/{kind}/" + tag.replace("@", "%40"))


def build(*records):
    parsed = parse(document(*records))
    kinds = defaultdict(Graph)
    problems = add_names(parsed, SOURCE, kinds) + add_occurrences(parsed, SOURCE, kinds)
    problems += add_family(parsed, SOURCE, kinds) + add_tribes(parsed, SOURCE, kinds)
    return parsed, kinds, problems


def claims_of(graph, predicate):
    return {
        (graph.value(c, BO.claimSubject), graph.value(c, BO.claimObject)): graph.value(c, BO.marker)
        for c in graph.subjects(BO.claimPredicate, predicate)
    }


def reasons(problems):
    return sorted(p.reason for p in problems)


class ParentTest(unittest.TestCase):
    def test_a_link_listed_on_both_sides_is_one_parent_arc_with_a_claim_and_no_verse(self):
        _, kinds, problems = build(member(A, offspring=B), member(B, parents=A))
        graph = kinds["family"]
        self.assertEqual(list(graph.triples((None, BO.parentOf, None))), [(node(A), BO.parentOf, node(B))])
        (claim,) = graph.subjects(BO.claimPredicate, BO.parentOf)
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))
        self.assertIsNone(graph.value(claim, BO.marker))
        self.assertEqual(problems, [])

    def test_a_link_listed_on_one_side_only_is_still_written(self):
        for records in ((member(A, offspring=B), member(B)), (member(A), member(B, parents=A))):
            with self.subTest(records=records[0][1][:6]):
                _, kinds, problems = build(*records)
                self.assertEqual(set(claims_of(kinds["family"], BO.parentOf)), {(node(A), node(B))})
                self.assertEqual(problems, [])

    def test_the_same_marker_on_both_sides_is_kept_without_a_report(self):
        _, kinds, problems = build(member(A, offspring=f"{B}(?)"), member(B, parents=f"{A}(?)"))
        self.assertEqual(claims_of(kinds["family"], BO.parentOf), {(node(A), node(B)): Literal("?")})
        self.assertEqual(problems, [])

    def test_a_marker_given_by_one_side_is_kept_and_the_difference_is_reported(self):
        _, kinds, problems = build(member(A, offspring=B), member(B, parents=f"{A}(?)"))
        self.assertEqual(claims_of(kinds["family"], BO.parentOf), {(node(A), node(B)): Literal("?")})
        (problem,) = problems
        self.assertIn("marker given by one side only", problem.reason)
        self.assertEqual(problem.text, A)

    def test_two_different_markers_keep_the_first_listed_and_are_reported(self):
        _, kinds, problems = build(member(A, offspring=f"{B}(f)"), member(B, parents=f"{A}(d)"))
        self.assertEqual(claims_of(kinds["family"], BO.parentOf), {(node(A), node(B)): Literal("d")})
        (problem,) = problems
        self.assertIn("markers differ", problem.reason)

    def test_d_and_question_mark_d_are_kept_as_the_claims_marker(self):
        _, kinds, _ = build(member(A, offspring=f"{B}(d?)"), member(B))
        self.assertEqual(claims_of(kinds["family"], BO.parentOf), {(node(A), node(B)): Literal("?")})

    def test_the_marker_a_makes_an_ancestor_arc_and_no_parent_arc(self):
        _, kinds, _ = build(member(A, offspring=B), member(B, parents=f"{A}(a)"))
        graph = kinds["family"]
        self.assertEqual(claims_of(graph, BO.ancestorOf), {(node(A), node(B)): Literal("a")})
        self.assertEqual(list(graph.triples((None, BO.parentOf, None))), [])

    def test_a_group_may_be_either_end_and_keeps_the_descent_marker(self):
        group = [
            "PERSON(s)",
            person("Amorites@Gen.10.16-Amo=H9300", kind="Group"),
            form(unique="Amorites@Gen.10.16-Amo"),
        ]
        _, kinds, problems = build(member(A, offspring="Amorites@Gen.10.16-Amo(d)"), group)
        self.assertEqual(
            claims_of(kinds["family"], BO.parentOf),
            {(node(A), node("Amorites@Gen.10.16-Amo", "group")): Literal("d")},
        )
        self.assertEqual(problems, [])

    def test_a_founder_link_to_a_person_is_a_family_arc_and_to_a_place_alone_is_reported(self):
        oreb = ["PLACE", place("Oreb@Gen.1.1=H9002"), form(unique="Oreb@Gen.1.1")]
        _, kinds, problems = build(member(A, offspring=f"{B}(f), Oreb@Gen.1.1(f)"), member(B), oreb)
        self.assertEqual(claims_of(kinds["family"], BO.parentOf), {(node(A), node(B)): Literal("f")})
        (problem,) = problems
        self.assertIn("place", problem.reason)
        self.assertEqual(problem.text, "Oreb@Gen.1.1")

    def test_a_tag_with_no_record_is_reported_and_has_no_arc(self):
        _, kinds, problems = build(member(A, offspring="Nobody@Gen.9.9"))
        self.assertEqual(list(kinds["family"].triples((None, BO.parentOf, None))), [])
        self.assertEqual(reasons(problems), ["family link not imported: no record has this tag"])

    def test_an_other_name_at_the_far_end_is_reported(self):
        other = [
            "OTHER",
            row("Ziv@1Ki.6.1-=H2099", "m", "", "", "", "", ">", "#s", "Time"),
            form(unique="Ziv@1Ki.6.1-"),
        ]
        _, kinds, problems = build(member(A, offspring="Ziv@1Ki.6.1-"), other)
        self.assertEqual(list(kinds["family"].triples((None, BO.parentOf, None))), [])
        self.assertEqual(len(problems), 1)


class SiblingAndPartnerTest(unittest.TestCase):
    def test_a_sibling_link_is_written_in_each_direction_the_source_lists_it(self):
        _, kinds, problems = build(member(A, siblings=B), member(B, siblings=A))
        self.assertEqual(set(claims_of(kinds["family"], BO.siblingOf)), {(node(A), node(B)), (node(B), node(A))})
        self.assertEqual(problems, [])

    def test_a_link_listed_in_one_direction_is_written_in_that_direction_only(self):
        _, kinds, _ = build(member(A, partners=B), member(B))
        self.assertEqual(set(claims_of(kinds["family"], BO.partnerOf)), {(node(A), node(B))})

    def test_a_question_mark_on_one_direction_is_kept_on_both_and_reported_once(self):
        _, kinds, problems = build(member(A, siblings=f"{B}(?)"), member(B, siblings=A))
        self.assertEqual(
            claims_of(kinds["family"], BO.siblingOf),
            {(node(A), node(B)): Literal("?"), (node(B), node(A)): Literal("?")},
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("marker given by one side only", problems[0].reason)

    def test_any_other_marker_on_a_sibling_or_partner_is_reported_not_written(self):
        _, kinds, problems = build(member(A, siblings=f"{B}(d)"), member(B))
        self.assertEqual(list(kinds["family"].triples((None, BO.siblingOf, None))), [])
        self.assertEqual(len(problems), 1)

    def test_a_marker_that_does_not_fit_is_reported_once_for_a_pair_listed_both_ways(self):
        _, kinds, problems = build(member(A, siblings=f"{B}(d)"), member(B, siblings=f"{A}(d)"))
        self.assertEqual(list(kinds["family"].triples((None, BO.siblingOf, None))), [])
        self.assertEqual(len(problems), 1)

    def test_groups_may_be_siblings(self):
        g1 = ["PERSON(s)", person("Ammon@Gen.19.38=H9301", kind="Group", siblings="Moab@Gen.19.37"), form()]
        g2 = ["PERSON(s)", person("Moab@Gen.19.37=H9302", kind="Group"), form(unique="Moab@Gen.19.37")]
        _, kinds, problems = build(g1, g2)
        self.assertEqual(len(claims_of(kinds["family"], BO.siblingOf)), 1)
        self.assertEqual(problems, [])


class TribeTest(unittest.TestCase):
    def test_a_tribe_value_is_a_group_node_that_persons_belong_to_by_a_claim(self):
        _, kinds, problems = build(member(A, tribe="Tribe of Judah"), member(B, tribe="Tribe of Judah"))
        graph = kinds["tribe"]
        group = URIRef(f"{BASE}id/group/Tribe%20of%20Judah")
        self.assertEqual(list(graph.objects(group, RDF.type)), [BO.Group])
        self.assertEqual(graph.value(group, BO.sourceTag), Literal("Tribe of Judah"))
        self.assertEqual(graph.value(group, BO.labelEn), Literal("Tribe of Judah"))
        self.assertIsNone(graph.value(group, BO.sourceType))
        self.assertEqual(claims_of(graph, BO.memberOfTribe), {(node(A), group): None, (node(B), group): None})
        (claim, *_) = graph.subjects(BO.claimPredicate, BO.memberOfTribe)
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))
        self.assertEqual(problems, [])

    def test_a_question_mark_after_the_value_is_the_claims_marker_and_not_part_of_the_name(self):
        _, kinds, _ = build(member(A, tribe="Tribe of Judah(?)"), member(B, tribe="Tribe of Judah"))
        graph = kinds["tribe"]
        group = URIRef(f"{BASE}id/group/Tribe%20of%20Judah")
        self.assertEqual(len(set(graph.subjects(RDF.type, BO.Group))), 1)
        self.assertEqual(claims_of(graph, BO.memberOfTribe), {(node(A), group): Literal("?"), (node(B), group): None})

    def test_an_era_is_reported_and_makes_no_group(self):
        _, kinds, problems = build(member(A, tribe="Early Patriarch"))
        self.assertEqual(len(kinds["tribe"]), 0)
        (problem,) = problems
        self.assertIn("era", problem.reason)
        self.assertEqual(problem.text, "Early Patriarch")

    def test_the_tribe_of_a_group_is_reported_not_written(self):
        amorites = ["PERSON(s)", person("Amorites@Gen.10.16-Amo=H9300", kind="Group", tribe="Canaan"), form()]
        _, kinds, problems = build(amorites)
        self.assertEqual(len(kinds["tribe"]), 0)
        self.assertEqual(len(problems), 1)

    def test_a_value_with_an_at_sign_is_reported_so_it_can_never_equal_a_record_tag(self):
        _, kinds, problems = build(member(A, tribe="Odd@Gen.1.1"))
        self.assertEqual(len(kinds["tribe"]), 0)
        self.assertEqual(len(problems), 1)

    def test_a_person_without_a_tribe_gets_nothing(self):
        _, kinds, problems = build(member(A))
        self.assertEqual(len(kinds["tribe"]), 0)
        self.assertEqual(problems, [])


class WholeTest(unittest.TestCase):
    def build_all(self):
        group = [
            "PERSON(s)",
            person("Amorites@Gen.10.16-Amo=H9300", kind="Group"),
            form(unique="Amorites@Gen.10.16-Amo"),
        ]
        return build(
            member(A, offspring=f"{B}(?), Amorites@Gen.10.16-Amo(d)", siblings=C, tribe="Tribe of Judah(?)"),
            member(B, parents=A, siblings=C),
            member(C, siblings=f"{A}, {B}", partners=B),
            group,
            zorin(),
        )

    def test_the_whole_graph_passes_the_shapes(self):
        _, kinds, _ = self.build_all()
        source = Graph()
        add_source(source, SOURCE)
        self.assertEqual(check({**kinds, "source": source}), 0)

    def test_the_text_guard_passes_on_every_kind(self):
        _, kinds, _ = self.build_all()
        whole = Graph()
        for part in kinds.values():
            whole += part
        self.assertEqual(unapproved_text(whole), [])

    def test_two_runs_give_the_same_triples(self):
        first, second = self.build_all()[1], self.build_all()[1]
        for name in first:
            self.assertEqual(set(first[name]), set(second[name]))


if __name__ == "__main__":
    unittest.main()
