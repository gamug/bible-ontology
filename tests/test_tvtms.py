"""TASK-077: read the TVTMS rows into alignments between an English passage and another numbering (adr-024)."""

import unittest

from tvtms_text import FOUR, document, row, section

from bible_ontology.tvtms import TvtmsError, parse


def arcs(parsed):
    return sorted((a.english.key, a.numbering, a.other.key) for a in parsed.alignments)


def reasons(parsed):
    return sorted((i.reason, i.text) for i in parsed.items if i.line is not None)


def counts(parsed):
    return {i.reason: i.text for i in parsed.items if i.line is None}


class TvtmsRowsTest(unittest.TestCase):
    def test_a_cell_that_differs_from_the_english_one_becomes_an_alignment(self):
        parsed = parse(
            document(
                section(
                    "Gen.31:55--32:32",
                    FOUR,
                    row("OneToOne", "Gen.31:55", "Gen.32:1", "Gen.31:55", "Gen.31:55"),
                    row("OneToOne", "Gen.32:1-32", "Gen.32:2-33", "Gen.32:1-32", "Gen.32:1-32"),
                )
            )
        )
        self.assertEqual(
            arcs(parsed),
            [
                ("GEN.31.55", "hebrew", "GEN.32.1"),
                ("GEN.32.1-GEN.32.32", "hebrew", "GEN.32.2-GEN.32.33"),
            ],
        )
        self.assertEqual(counts(parsed)["cells equal to the English cell, so no arc"], "4")

    def test_the_line_of_an_alignment_is_its_line_in_the_file(self):
        text = document(section("Gen.1:1", FOUR, row("OneToOne", "Gen.1:1", "Gen.1:2", "Gen.1:1", "Gen.1:1")))
        (alignment,) = parse(text).alignments
        self.assertEqual(text.split("\n")[alignment.line - 1].split("\t")[0], "OneToOne")

    def test_the_traditions_are_read_by_the_name_of_the_column_whatever_its_place(self):
        parsed = parse(
            document(
                section(
                    "Jos.1:1",
                    ("Greek*", "English KJV", "Latin"),
                    row("OneToOne", "Jos.1:4", "Jos.1:1", "Jos.1:2"),
                )
            )
        )
        self.assertEqual(arcs(parsed), [("JOS.1.1", "greek", "JOS.1.4"), ("JOS.1.1", "latin", "JOS.1.2")])

    def test_other_columns_are_reported_and_not_read(self):
        parsed = parse(
            document(
                section(
                    "Gen.5:31--6:1",
                    (*FOUR, "GreekUndivided", "Slavonic"),
                    row("OneToOne", "Gen.5:31", "Gen.5:31", "Gen.5:31", "Gen.5:31", "Gen.9:9", "Gen.9:9"),
                )
            )
        )
        self.assertEqual(arcs(parsed), [])
        self.assertEqual(
            reasons(parsed),
            [
                ("column not read: it is not English, Hebrew, Latin or Greek", "GreekUndivided"),
                ("column not read: it is not English, Hebrew, Latin or Greek", "Slavonic"),
            ],
        )

    def test_a_psalm_section_names_its_columns_on_the_bibles_line(self):
        psalm = [
            row("$Psa.3:1-3:8"),
            row("English KJV", " & Psa.3:8=Last & Psa.3:TextBeforeV1=Exist"),
            row("Hebrew + Greek + Latin", " & Psa.3:9=Last"),
            row("BIBLES", "English KJV", "Hebrew", "Latin", "Greek", "EngTitleMerged"),
            row("OneToOne", "Psa.3:Title", "Psa.3:1", "Psa.3:1", "Psa.3:1", "Absent [=Psa.3:1]"),
            row("OneToOne", "Psa.3:1", "Psa.3:2", "Psa.3:2", "Psa.3:2", "Psa.3:1"),
            "",
        ]
        parsed = parse(document(psalm))
        self.assertEqual(
            arcs(parsed),
            [("PSA.3.1", "greek", "PSA.3.2"), ("PSA.3.1", "hebrew", "PSA.3.2"), ("PSA.3.1", "latin", "PSA.3.2")],
        )
        self.assertIn(("row not read: the English cell is not a plain reference", "Psa.3:Title"), reasons(parsed))
        self.assertIn(("column not read: it is not English, Hebrew, Latin or Greek", "EngTitleMerged"), reasons(parsed))

    def test_a_section_without_columns_or_a_bibles_line_writes_nothing(self):
        parsed = parse(document([row("$Psa.3:1-3:8"), row("OneToOne", "Psa.3:1", "Psa.3:2"), ""]))
        self.assertEqual(arcs(parsed), [])

    def test_only_the_condensed_part_is_read(self):
        text = document(
            section("Gen.1:1", FOUR, row("OneToOne", "Gen.1:1", "Gen.1:2", "Gen.1:1", "Gen.1:1")),
            after=(row("OneToOne", "Exo.1:1", "Exo.1:2"),),
        )
        text = text.replace(
            "#DataStart(Condensed)", "$Exo.9:9\tEnglish KJV\tHebrew\nOneToOne\tExo.9:9\tExo.9:8\n#DataStart(Condensed)"
        )
        self.assertEqual(arcs(parse(text)), [("GEN.1.1", "hebrew", "GEN.1.2")])

    def test_a_book_outside_the_canon_is_reported_once_per_section(self):
        parsed = parse(
            document(
                section(
                    "Sir.20:15-17",
                    FOUR,
                    row("OneToOne", "Sir.20:16", "Sir.20:17", "Sir.20:16", "Sir.20:16"),
                    row("OneToOne", "Sir.20:17", "Sir.20:18", "Sir.20:17", "Sir.20:17"),
                )
            )
        )
        self.assertEqual(arcs(parsed), [])
        self.assertEqual(reasons(parsed), [("section not read: its book is outside the 66-book canon", "Sir.20:15-17")])

    def test_a_cell_that_is_not_a_plain_reference_is_reported_with_its_reason(self):
        cells = {
            "Absent": "the cell is Absent",
            "Absent [=Psa.3:1]": "the cell is Absent",
            "NoVerse": "the cell is NoVerse",
            "1Ki.2:9 [=1Ki.2:35.14]": "the cell has a verse in brackets",
            "Gen.5:31.1": "the cell is a subverse",
            "Gen.5:31!b": "the cell is a subverse",
            "Exo.37:1, 2.1": "the cell is a list",
            "Psa.3:Title": "the cell is not a plain reference",
            "EngTitleMerged": "the cell is not a plain reference",
            "Gen.2:0": "the cell is not a plain reference",
            "Gen.2:9-3": "the cell is not a plain reference",
            "Sir.3:1": "the cell is in a book outside the 66-book canon",
        }
        for cell, reason in cells.items():
            with self.subTest(cell):
                parsed = parse(
                    document(section("Gen.2:1", FOUR, row("OneToOne", "Gen.2:1", cell, "Gen.2:1", "Gen.2:1")))
                )
                self.assertEqual(arcs(parsed), [])
                self.assertEqual(reasons(parsed), [(f"cell not written: {reason}", f"hebrew: {cell}")])

    def test_an_english_cell_that_is_not_a_plain_reference_is_reported_once_for_the_row(self):
        parsed = parse(
            document(section("Est.1:1", FOUR, row("LongVerse", "Est.1:1.1-17", "NoVerse", "Est.1:2", "Est.1:3")))
        )
        self.assertEqual(arcs(parsed), [])
        self.assertEqual(reasons(parsed), [("row not read: the English cell is a subverse", "Est.1:1.1-17")])

    def test_rows_marked_with_a_hash_and_test_lines_are_not_read(self):
        parsed = parse(
            document(
                section(
                    "Gen.2:1",
                    FOUR,
                    row("#OneToOne", "Gen.2:1", "Gen.2:2", "Gen.2:1", "Gen.2:1"),
                    row("OneToOne", "Gen.2:3", "Gen.2:4", "Gen.2:3", "Gen.2:3"),
                )
            )
        )
        self.assertEqual(arcs(parsed), [("GEN.2.3", "hebrew", "GEN.2.4")])
        self.assertEqual(counts(parsed)["rows marked # not read"], "1")

    def test_the_same_alignment_in_two_rows_is_kept_once(self):
        rows = [row("OneToOne", "Gen.2:1", "Gen.2:2", "Gen.2:1", "Gen.2:1")] * 2
        parsed = parse(document(section("Gen.2:1", FOUR, *rows), section("Gen.2:1", FOUR, *rows)))
        self.assertEqual(arcs(parsed), [("GEN.2.1", "hebrew", "GEN.2.2")])

    def test_a_file_without_its_condensed_markers_is_refused(self):
        for text in (
            "no markers\n",
            "#DataStart(Condensed)\nonly a start\n",
            "#DataEnd(Condensed)\n#DataStart(Condensed)\n",
        ):
            with self.subTest(text), self.assertRaises(TvtmsError):
                parse(text)

    def test_a_row_that_has_fewer_cells_than_its_header_is_read_as_far_as_it_goes(self):
        parsed = parse(document(section("Gen.2:1", FOUR, row("OneToOne", "Gen.2:1", "Gen.2:2"))))
        self.assertEqual(arcs(parsed), [("GEN.2.1", "hebrew", "GEN.2.2")])


if __name__ == "__main__":
    unittest.main()
