"""TASK-071: the candidates of each Nave's heading among the TIPNR names (FR-012, adr-012, adr-023)."""

import unittest

from nave_text import document as nave_document
from nave_text import lines
from tipnr_text import document as tipnr_document
from tipnr_text import form, person, place, row

from bible_ontology.name_match import find_matches, normalise
from bible_ontology.nave import parse as parse_nave
from bible_ontology.tipnr import parse as parse_tipnr


def names(*specs: tuple[str, str]):
    """TIPNR records from (section, tag) pairs, tags written without the strong number."""
    records = []
    for section, tag in specs:
        full = f"{tag}=H9001"
        if section == "PERSON(s)":
            records.append([section, person(full), form(unique=tag)])
        elif section.startswith("PLACE"):
            records.append([section, place(full)])
        else:
            records.append([section, row(full, "d", "", "", "", "", ">", "#s", "Group")])
    return parse_tipnr(tipnr_document(*records))


def topics(*entries: tuple[str, str]):
    return parse_nave(nave_document(*entries))


def tags(match):
    return sorted((c.record.tag, c.method) for c in match.candidates)


def reasons(items):
    return sorted((i.reason, i.tag, i.text) for i in items if i.tag is not None)


def summary(items):
    return {i.reason: i.text for i in items if i.tag is None}


class NormaliseTest(unittest.TestCase):
    def test_case_diacritics_article_underscores_and_spaces_are_ignored(self):
        for name, expected in {
            "AARON": "aaron",
            "Aaron": "aaron",
            "\u00c9li": "eli",
            "The Jordan": "jordan",
            "A Zorin": "zorin",
            "Mary_Magdalene": "mary magdalene",
            "  Abel   Beth ": "abel beth",
        }.items():
            with self.subTest(name):
                self.assertEqual(normalise(name), expected)

    def test_only_a_whole_leading_article_is_removed(self):
        for name in ("Theophilus", "Anna", "Ahab The", "An"):
            with self.subTest(name):
                self.assertEqual(normalise(name), name.casefold())


class CandidateTest(unittest.TestCase):
    def test_one_name_is_one_candidate_found_by_the_normalised_name(self):
        matches, items = find_matches(topics(("AARON", "-A priest")), names(("PERSON(s)", "Aaron@Exo.4.14")))
        (match,) = matches
        self.assertEqual(match.heading, "AARON")
        self.assertEqual(tags(match), [("Aaron@Exo.4.14", "exact-normalised")])
        self.assertEqual(summary(items)["headings with one candidate"], "1")

    def test_a_person_a_place_a_group_and_an_other_name_can_all_match(self):
        tipnr = names(("PERSON(s)", "Sidon@Gen.10.15"), ("PLACE", "Sidon@Gen.10.19"), ("OTHER", "Sidon@Gen.10.20"))
        (match,), _ = find_matches(topics(("SIDON", "-A")), tipnr)
        self.assertEqual(len(match.candidates), 3)

    def test_several_names_make_several_candidates_and_the_heading_is_listed(self):
        tipnr = names(("PERSON(s)", "Abdon@Jdg.12.13"), ("PLACE", "Abdon@Jos.21.30"))
        (match,), items = find_matches(topics(("ABDON", "-A")), tipnr)
        self.assertEqual(len(match.candidates), 2)
        self.assertEqual(
            reasons(items), [("ambiguous: several TIPNR names match", "ABDON", "Abdon@Jdg.12.13; Abdon@Jos.21.30")]
        )
        self.assertEqual(summary(items)["headings with several candidates"], "1")

    def test_a_heading_with_no_name_gets_no_match_and_a_line_in_the_report(self):
        matches, items = find_matches(topics(("ABOMINATION", "-A")), names(("PERSON(s)", "Aaron@Exo.4.14")))
        self.assertEqual(matches, [])
        self.assertEqual(reasons(items), [("not matched: no TIPNR name matches", "ABOMINATION", "")])
        self.assertEqual(summary(items)["headings with no candidate"], "1")

    def test_the_report_line_of_a_heading_is_the_row_of_the_file(self):
        _, items = find_matches(topics(("ABEL", "-A"), ("ZED", "-A")), names())
        self.assertEqual({i.tag: i.line for i in items if i.tag}, {"ABEL": 1, "ZED": 2})

    def test_an_excluded_name_is_never_a_candidate_and_is_counted(self):
        tipnr = names(("EXCLUDED OTHER", "Latin@Luk.23.38"), ("PERSON(s)", "Aaron@Exo.4.14"))
        matches, items = find_matches(topics(("LATIN", "-A")), tipnr)
        self.assertEqual(matches, [])
        self.assertEqual(summary(items)["TIPNR names left out: excluded"], "1")

    def test_only_a_heading_is_matched_and_never_the_text_of_a_line(self):
        matches, _ = find_matches(topics(("PRIESTS", "-Aaron")), names(("PERSON(s)", "Aaron@Exo.4.14")))
        self.assertEqual(matches, [])

    def test_a_heading_repeated_in_a_later_row_is_matched_once(self):
        matches, _ = find_matches(topics(("AARON", "-A"), ("AARON", "-B")), names(("PERSON(s)", "Aaron@Exo.4.14")))
        self.assertEqual(len(matches), 1)

    def test_matches_come_in_the_order_of_the_file_and_candidates_in_the_order_of_their_tags(self):
        tipnr = names(("PERSON(s)", "Zed@Gen.1.2"), ("PERSON(s)", "Zed@Gen.1.1"), ("PERSON(s)", "Amos@Amo.1.1"))
        matches, _ = find_matches(topics(("ZED", "-A"), ("AMOS", "-A")), tipnr)
        self.assertEqual([m.heading for m in matches], ["ZED", "AMOS"])
        self.assertEqual([c.record.tag for c in matches[0].candidates], ["Zed@Gen.1.1", "Zed@Gen.1.2"])


class AliasTest(unittest.TestCase):
    def test_an_alias_finds_a_name_the_heading_does_not(self):
        nave = topics(("ABRAHAM", lines("-Also called ABRAM", "-Son of Terah")))
        (match,), _ = find_matches(nave, names(("PERSON(s)", "Abram@Gen.11.26")))
        self.assertEqual(tags(match), [("Abram@Gen.11.26", "alias")])

    def test_a_name_found_by_the_heading_and_an_alias_is_one_candidate_found_by_the_heading(self):
        nave = topics(("ABRAHAM", "-Also called ABRAHAM"))
        (match,), _ = find_matches(nave, names(("PERSON(s)", "Abraham@Gen.17.5")))
        self.assertEqual(tags(match), [("Abraham@Gen.17.5", "exact-normalised")])

    def test_the_name_and_the_alias_may_find_two_names_and_the_heading_is_ambiguous(self):
        nave = topics(("ABRAHAM", "-Also called ABRAM"))
        tipnr = names(("PERSON(s)", "Abraham@Gen.17.5"), ("PERSON(s)", "Abram@Gen.11.26"))
        (match,), items = find_matches(nave, tipnr)
        self.assertEqual(tags(match), [("Abraham@Gen.17.5", "exact-normalised"), ("Abram@Gen.11.26", "alias")])
        self.assertEqual(summary(items)["headings with several candidates"], "1")

    def test_a_list_of_aliases_is_split_on_commas_and_and_or(self):
        nave = topics(("ABIJAM", "-Also called ABIJAH, ABIA and ABIAH or ABIJA"))
        tipnr = names(*(("PERSON(s)", f"{n}@Gen.1.{i}") for i, n in enumerate(("Abijah", "Abia", "Abiah", "Abija"))))
        (match,), _ = find_matches(nave, tipnr)
        self.assertEqual(len(match.candidates), 4)

    def test_a_piece_that_is_not_written_in_capitals_is_reported_and_not_used(self):
        nave = topics(("AHIHUD", "-Also called AHIJAH, son of Bela"))
        (match,), items = find_matches(nave, names(("PERSON(s)", "Ahijah@Gen.1.1"), ("PERSON(s)", "Bela@Gen.1.2")))
        self.assertEqual(tags(match), [("Ahijah@Gen.1.1", "alias")])
        self.assertEqual(reasons(items), [("alias not used: it is not written in capitals", "AHIHUD", "son of Bela")])

    def test_an_alias_under_a_numbered_sense_or_a_line_is_reported_and_not_used(self):
        nave = topics(
            ("ABIA", lines("-1. Also called ABIJAH, chief of priests", "-2. Son of Samuel", "     -Also called ZED"))
        )
        tipnr = names(("PERSON(s)", "Abijah@Gen.1.1"), ("PERSON(s)", "Zed@Gen.1.2"))
        matches, items = find_matches(nave, tipnr)
        self.assertEqual(matches, [])
        self.assertEqual(
            sorted(i.reason for i in items if i.tag == "ABIA" and i.reason.startswith("alias")),
            ["alias not used: it belongs to a numbered sense or a line, not to the heading"] * 2,
        )

    def test_an_alias_of_a_repeated_heading_is_read_from_its_first_row_only(self):
        nave = topics(("ABRAHAM", "-A"), ("ABRAHAM", "-Also called ABRAM"))
        matches, _ = find_matches(nave, names(("PERSON(s)", "Abram@Gen.11.26")))
        self.assertEqual(matches, [])


if __name__ == "__main__":
    unittest.main()
