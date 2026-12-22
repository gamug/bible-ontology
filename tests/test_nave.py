"""TASK-052: read the Nave's CSV into lines, and report what cannot be read (FR-008, FR-014, adr-021)."""

import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from nave_text import document, lines

from bible_ontology.nave import PATCH_FILE, NaveError, Patch, Ref, parse, read_patch


def one(entry: str, heading: str = "ZORIN"):
    parsed = parse(document((heading, entry)))
    return parsed, parsed.lines


class StructureTest(unittest.TestCase):
    def test_a_heading_and_its_lines_get_a_depth_and_a_parent(self):
        parsed, found = one(
            lines(
                "-OF KINDS GEN 1:1",
                "     -Small GEN 2:2",
                "          -Tiny GEN 3:3",
                "     -Other GEN 4:4",
                "-LAST GEN 5:5",
            )
        )
        self.assertEqual(parsed.problems, ())
        self.assertEqual(
            [(x.index, x.depth, x.parent, x.text) for x in found],
            [
                (0, 0, None, "ZORIN"),
                (1, 1, 0, "OF KINDS"),
                (2, 2, 1, "Small"),
                (3, 3, 2, "Tiny"),
                (4, 2, 1, "Other"),
                (5, 1, 0, "LAST"),
            ],
        )
        self.assertTrue(all(x.heading == "ZORIN" for x in found))

    def test_a_line_that_starts_with_no_dash_is_reported(self):
        parsed, found = one(lines("-Fine GEN 1:1", "stray words"))
        self.assertEqual([x.index for x in found], [0, 1])
        (problem,) = parsed.problems
        self.assertEqual(
            (problem.tag, problem.reason, problem.text), ("ZORIN", "line not read: no dash", "stray words")
        )

    def test_a_row_number_is_kept_for_the_report(self):
        parsed = parse(document(("AARON", "-A GEN 1:1"), ("BEL", "x")))
        self.assertEqual(parsed.problems[0].line, 2)

    def test_a_file_with_other_columns_is_refused(self):
        with self.assertRaises(NaveError):
            parse("a,b\n1,2\n")


class ReferenceTest(unittest.TestCase):
    def refs(self, text: str):
        parsed, found = one(f"-Label {text}")
        self.assertEqual(parsed.problems, (), text)
        return found[1].refs, found[1].text

    def test_verses_lists_and_ranges(self):
        refs, text = self.refs("GEN 1:2,4-6; EXO 3:4")
        self.assertEqual(text, "Label")
        self.assertEqual(refs, (Ref("GEN", 1, 2, 2), Ref("GEN", 1, 4, 6), Ref("EXO", 3, 4, 4)))

    def test_a_whole_chapter_and_a_bare_chapter_after_it(self):
        refs, _ = self.refs("NUM 17; 18")
        self.assertEqual(refs, (Ref("NUM", 17, None, None), Ref("NUM", 18, None, None)))

    def test_a_chapter_and_verse_without_a_book_keeps_the_book(self):
        refs, _ = self.refs("1SA 22:20-23; with 22:6-19")
        self.assertEqual(refs, (Ref("1SA", 22, 20, 23), Ref("1SA", 22, 6, 19)))

    def test_a_space_after_a_comma_and_a_trailing_comma_are_allowed(self):
        refs, _ = self.refs("PSA 119:2, 4,")
        self.assertEqual(refs, (Ref("PSA", 119, 2, 2), Ref("PSA", 119, 4, 4)))

    def test_a_label_may_hold_digits_and_words(self):
        _, found = one("-The 12 tribes of Israel GEN 49:28")
        self.assertEqual((found[1].text, found[1].refs), ("The 12 tribes of Israel", (Ref("GEN", 49, 28, 28),)))

    def test_song_and_jude_have_their_own_codes(self):
        refs, _ = self.refs("So 4:8; Jude 1:7")
        self.assertEqual(refs, (Ref("So", 4, 8, 8), Ref("Jude", 1, 7, 7)))

    def test_a_line_with_no_reference_has_none(self):
        _, found = one("-Just words")
        self.assertEqual((found[1].text, found[1].refs), ("Just words", ()))

    def test_a_reference_that_cannot_be_read_is_reported(self):
        parsed, found = one("-Label GEN 1:2; GEN 3:x")
        (problem,) = parsed.problems
        self.assertEqual((problem.tag, problem.reason), ("ZORIN", "reference not read"))
        self.assertIn("GEN 3:x", problem.text)
        self.assertEqual(found[1].refs, (Ref("GEN", 1, 2, 2),))


class SeeTest(unittest.TestCase):
    def test_a_pointer_line_keeps_its_target(self):
        _, found = one(lines("-See ENEMY", "-See also GOD, LOVE OF"))
        self.assertEqual([(x.text, x.see, x.refs) for x in found[1:]], [("", "ENEMY", ()), ("", "GOD, LOVE OF", ())])


class ArtefactTest(unittest.TestCase):
    def fixed(self, entry: str, heading: str = "ZORIN"):
        parsed, found = one(entry, heading)
        self.assertEqual(parsed.problems, ())
        return parsed.fixes, found

    def test_a_bracketed_number_is_stripped_and_reported(self):
        fixes, found = self.fixed("-See also [260]ANGER OF GOD")
        self.assertEqual(found[1].see, "ANGER OF GOD")
        self.assertEqual([(f.tag, f.reason) for f in fixes], [("ZORIN", "fixed: bracketed number removed")])

    def test_a_zero_for_the_letter_o_is_read_as_o(self):
        fixes, found = self.fixed("-0F MAN GEN 1:1")
        self.assertEqual(found[1].text, "OF MAN")
        self.assertEqual([f.reason for f in fixes], ["fixed: zero read as the letter O"])

    def test_a_heading_is_cleaned_too(self):
        fixes, found = self.fixed("-A GEN 1:1", "[2601]GOD, LOVE OF")
        self.assertEqual(found[0].text, "GOD, LOVE OF")
        self.assertEqual(len(fixes), 1)

    def test_known_misspelt_book_codes_are_corrected(self):
        fixes, found = self.fixed("-A 1JHN 2:3; Isa 4:5")
        self.assertEqual(found[1].refs, (Ref("1JN", 2, 3, 3), Ref("ISA", 4, 5, 5)))
        self.assertEqual(
            [f.reason for f in fixes], ["fixed: book code 1JHN read as 1JN", "fixed: book code Isa read as ISA"]
        )

    def test_a_clean_line_has_no_fix(self):
        fixes, _ = self.fixed("-A GEN 1:1")
        self.assertEqual(fixes, ())


if __name__ == "__main__":
    unittest.main()


class PatchTest(unittest.TestCase):
    PATCH = Patch(
        heading="ZORIN",
        entry="-Patched GEN 1:1\n     -Deeper EXO 2:2",
        unread=("Odd: GEN 1:1, 2",),
        source_url="https://example.org/zorin",
        fetched="2026-12-21",
    )

    def test_a_patch_replaces_the_entry_of_its_heading_and_the_replacement_is_reported(self):
        parsed = parse(document(("ZORIN", "-Cut off GEN 1"), ("BEL", "-Kept GEN 3:3")), patches=[self.PATCH])
        self.assertEqual(
            [(x.heading, x.text) for x in parsed.lines],
            [
                ("ZORIN", "ZORIN"),
                ("ZORIN", "Patched"),
                ("ZORIN", "Deeper"),
                ("BEL", "BEL"),
                ("BEL", "Kept"),
            ],
        )
        self.assertEqual(
            [(f.line, f.tag, f.reason, f.text) for f in parsed.fixes],
            [(1, "ZORIN", "fixed: entry replaced by a patch", "https://example.org/zorin, fetched 2026-12-21")],
        )

    def test_what_the_patch_could_not_read_is_reported(self):
        parsed = parse(document(("ZORIN", "-x")), patches=[self.PATCH])
        self.assertEqual(
            [(p.line, p.tag, p.reason, p.text) for p in parsed.problems],
            [(1, "ZORIN", "reference not read: the patch's source does not say what it means", "Odd: GEN 1:1, 2")],
        )

    def test_a_patch_for_a_heading_the_file_lacks_is_refused(self):
        with self.assertRaises(NaveError):
            parse(document(("BEL", "-x")), patches=[self.PATCH])

    def test_a_patch_file_is_read_and_a_damaged_one_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "patch.json"
            path.write_text(json.dumps({**asdict(self.PATCH), "unread": list(self.PATCH.unread)}), encoding="utf-8")
            self.assertEqual(read_patch(path), self.PATCH)
            path.write_text(json.dumps({"heading": "ZORIN"}), encoding="utf-8")
            with self.assertRaises(NaveError):
                read_patch(path)


class CommittedPatchTest(unittest.TestCase):
    def test_the_committed_patch_reads_without_a_problem_except_its_three_unread_references(self):
        patch = read_patch(PATCH_FILE)
        self.assertEqual(patch.heading, "JESUS, THE CHRIST")
        self.assertEqual(len(patch.unread), 3)
        parsed = parse(document((patch.heading, "-cut off 1CO 1")), patches=[patch])
        self.assertEqual(len(parsed.problems), 3)
        self.assertGreater(len(parsed.lines), 290)
        self.assertGreater(sum(len(x.refs) for x in parsed.lines), 1000)
